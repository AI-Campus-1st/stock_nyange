'''업종 관심 시작과 개인화 업종 (F-58, docs/tech_spec.md 6-13)

- 업종 목록 (GET /api/sectors): stock_sectors 최신 기준일의 KRICS 중분류, 업종명순. 로그인 불필요
- 선택 업종 (GET·PUT /api/me/sector): 가입 직후 1개 선택(POP-12), 프로필 화면에서 변경. 목록에 없으면 404 SECTOR_NOT_FOUND
  - 선택 전이면 계정 API가 sector_required = true를 응답 (app/accounts.py)
- 개인화 업종(personal_sector): 최근 30일(한국 시간, 오늘 포함) 신호 수가 가장 많은 업종
  - 같으면 마지막 신호가 최근인 업종, 신호가 없으면 선택 업종
  - 파이프라인 news_brief.PERSONAL_SECTOR_SQL과 같은 규칙 (그날 만들 업종 카드를 정할 때 사용)
- 신호 적립 (add_signals): 챗봇 답변 출처 종목(source 'chat'), 커뮤니티 글 종목(source 'community')의 업종
  - 같은 (출처, 참조 키, 업종)은 한 번만. 종목이 업종표에 없으면 적립하지 않음
  - 신호 적립 실패가 답변·글 등록을 막지 않도록 호출한 쪽에서 예외를 삼킴
'''

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user_id, now_utc
from app.db import get_db
from app.errors import AppError
from app.learn import KST, today_kst
from app.models import StockSector, UserSectorPref, UserSectorSignal

SIGNAL_DAYS = 30

router = APIRouter(prefix='/api')


class SectorIn(BaseModel):
    sector_name: str = Field(min_length=1, max_length=100)


class MySector(BaseModel):
    sector_name: str | None  # 선택 업종. 선택 전 null
    personal_sector: str | None  # 지금 개인화 업종 (신호가 없으면 선택 업종)


def latest_sector_names(db: Session) -> list[str]:
    '''최신 기준일 업종명 목록 (업종명순)

    - 정렬은 DB가 아닌 Python에서 함: DB 문자열 정렬 규칙(collation)에 따라 한글이 가나다순으로 나오지 않을 수 있음
      (Python은 유니코드 순서라 완성형 한글이 가나다순)
    '''
    latest = db.scalar(select(func.max(StockSector.base_date)))
    if latest is None:
        return []
    return sorted(set(db.scalars(select(StockSector.sector_name).where(StockSector.base_date == latest))))


def sectors_of_stocks(db: Session, stock_codes: set[str]) -> set[str]:
    '''종목코드들의 업종 (최신 기준일). 업종표에 없는 종목은 빠짐'''
    latest = db.scalar(select(func.max(StockSector.base_date)))
    if latest is None or not stock_codes:
        return set()
    return set(db.scalars(select(StockSector.sector_name)
                          .where(StockSector.base_date == latest, StockSector.stock_code.in_(stock_codes))))


def chosen_sector(db: Session, user_id: int) -> str | None:
    pref = db.get(UserSectorPref, user_id)
    return pref.sector_name if pref else None


def signal_start(today: date) -> datetime:
    '''최근 30일(오늘 포함)의 시작 시각: 29일 전 한국 시간 0시'''
    return datetime.combine(today - timedelta(days=SIGNAL_DAYS - 1), time(0), tzinfo=KST).astimezone(timezone.utc)


def personal_sector(db: Session, user_id: int, today: date) -> str | None:
    '''개인화 업종 (모듈 설명의 규칙)'''
    count = func.count().label('n')
    last = func.max(UserSectorSignal.created_at).label('last_at')
    row = db.execute(select(UserSectorSignal.sector_name, count, last)
                     .where(UserSectorSignal.user_id == user_id, UserSectorSignal.created_at >= signal_start(today))
                     .group_by(UserSectorSignal.sector_name)
                     .order_by(count.desc(), last.desc()).limit(1)).first()
    return row[0] if row else chosen_sector(db, user_id)


def add_signals(db: Session, user_id: int, source: str, ref_key: str, sectors: set[str]) -> int:
    '''업종 신호 적립 → 새로 적립한 수. 같은 (출처, 참조 키, 업종)은 건너뜀. 커밋까지 처리'''
    added = 0
    for sector in sorted(sectors):
        exists = db.scalar(select(UserSectorSignal.signal_id).where(
            UserSectorSignal.user_id == user_id, UserSectorSignal.source == source,
            UserSectorSignal.ref_key == ref_key, UserSectorSignal.sector_name == sector))
        if exists is None:
            db.add(UserSectorSignal(user_id=user_id, sector_name=sector, source=source, ref_key=ref_key))
            added += 1
    try:
        db.commit()
    except IntegrityError:  # 같은 신호가 동시에 들어온 경우
        db.rollback()
        return 0
    return added


def my_sector(db: Session, user_id: int, today: date) -> MySector:
    return MySector(sector_name=chosen_sector(db, user_id), personal_sector=personal_sector(db, user_id, today))


def choose_sector(db: Session, user_id: int, sector_name: str, today: date) -> MySector:
    name = sector_name.strip()
    if name not in latest_sector_names(db):
        raise AppError(404, 'SECTOR_NOT_FOUND', '목록에 없는 업종이에요')
    pref = db.get(UserSectorPref, user_id)
    if pref is None:
        db.add(UserSectorPref(user_id=user_id, sector_name=name))
    else:
        pref.sector_name, pref.updated_at = name, now_utc()
    try:
        db.commit()
    except IntegrityError:  # 첫 선택이 동시에 들어와 먼저 저장된 경우. 그 값을 이번 값으로 바꿈
        db.rollback()
        pref = db.get(UserSectorPref, user_id)
        pref.sector_name, pref.updated_at = name, now_utc()
        db.commit()
    return my_sector(db, user_id, today)


@router.get('/sectors', response_model=list[str])
def get_sectors(db: Session = Depends(get_db)):
    return latest_sector_names(db)


@router.get('/me/sector', response_model=MySector)
def get_my_sector(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return my_sector(db, user_id, today_kst())


@router.put('/me/sector', response_model=MySector)
def put_my_sector(body: SectorIn, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return choose_sector(db, user_id, body.sector_name, today_kst())
