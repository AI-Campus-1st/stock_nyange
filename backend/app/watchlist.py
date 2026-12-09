'''종목 검색과 관심 종목 API (F-02, SCR-06, docs/tech_spec.md 6-4)

종목 범위
- 종목→업종 대응표(stock_sectors) 최신 기준일의 종목 (KRICS 업종표에 있는 보통주)
  - 기업 기준 정보(corp_master) 적재 전이라 대응표 사용. 등록한 종목은 모두 업종이 있어 대장주 비교 가능
  - 우선주·스팩 등 업종표에 없는 종목은 검색·등록 불가

종목 검색 (`GET /api/stocks/search?q=`)
- 종목명 부분 일치(영문 대소문자 무시) 또는 종목코드 앞자리 일치, 시가총액 큰 순 최대 10개
- 로그인 없이 조회 가능. 등록 여부는 화면이 관심 종목 목록과 비교해 표시

관심 종목 (`/api/me/watchlist`)
- 수료 사용자만 (403 COURSE_NOT_COMPLETED). 최대 30종목, 같은 종목 중복 불가, 수량·금액은 받지 않음
- 데이터 부족(data_status = insufficient): 기준일까지 최근 121거래일 중 시세가 빠진 날이 있는 종목 (신규 상장 등)
  - 6개월(120거래일) 수익률을 계산할 수 없어 맞춤 문제·대장주 비교에서 제외
- 추가 오류: 업종표에 없는 종목 404 STOCK_NOT_FOUND, 이미 등록 409 ALREADY_IN_WATCHLIST, 30종목 초과 409 WATCHLIST_FULL
  - 같은 종목 추가가 동시에 두 번 오면(버튼 두 번 누름) 두 번째는 저장 때 기본 키 중복으로 막혀 409 ALREADY_IN_WATCHLIST
- 삭제는 등록하지 않은 종목이어도 204 (결과가 같으므로)
'''

from datetime import date

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.learn import get_graduated_user_id, today_kst
from app.models import RawPrice, StockSector, UserWatchlist

WATCHLIST_LIMIT = 30
SEARCH_LIMIT = 10
FULL_DAYS = 121  # 6개월(120거래일) 변화율에 필요한 거래일 수
PRICE_SOURCE = 'krx'

router = APIRouter(prefix='/api')


class StockItem(BaseModel):
    code: str
    name: str
    market: str
    sector: str


class StockSearch(BaseModel):
    items: list[StockItem]


class WatchItem(StockItem):
    added_on: date
    data_status: str  # ok / insufficient


class Watchlist(BaseModel):
    items: list[WatchItem]
    limit: int


class WatchAdd(BaseModel):
    stock_code: str


def latest_base_date(db: Session) -> date | None:
    return db.scalar(select(func.max(StockSector.base_date)))


def stock_item(s: StockSector) -> StockItem:
    return StockItem(code=s.stock_code, name=s.stock_name, market=s.market, sector=s.sector_name)


def search_stocks(db: Session, q: str) -> list[StockItem]:
    q = q.strip()
    base_date = latest_base_date(db)
    if not q or base_date is None:
        return []
    rows = db.scalars(select(StockSector)
                      .where(StockSector.base_date == base_date,
                             or_(func.lower(StockSector.stock_name).contains(q.lower(), autoescape=True),
                                 StockSector.stock_code.startswith(q, autoescape=True)))
                      .order_by(StockSector.market_cap.desc().nulls_last(), StockSector.stock_code)
                      .limit(SEARCH_LIMIT)).all()
    return [stock_item(s) for s in rows]


def insufficient_codes(db: Session, codes: list[str], base_date: date) -> set[str]:
    '''기준일까지 최근 121거래일 중 시세가 하루라도 없는 종목'''
    if not codes:
        return set()
    dates = db.scalars(select(RawPrice.trade_date).distinct()
                       .where(RawPrice.source == PRICE_SOURCE, RawPrice.trade_date <= base_date)
                       .order_by(RawPrice.trade_date.desc()).limit(FULL_DAYS)).all()
    if len(dates) < FULL_DAYS:  # 시세 자체가 모자라면 모두 부족
        return set(codes)
    counts = dict(db.execute(select(RawPrice.stock_code, func.count())
                             .where(RawPrice.source == PRICE_SOURCE, RawPrice.stock_code.in_(codes),
                                    RawPrice.trade_date >= min(dates), RawPrice.trade_date <= base_date)
                             .group_by(RawPrice.stock_code)).all())
    return {c for c in codes if counts.get(c, 0) < FULL_DAYS}


def watch_items(db: Session, entries: list[UserWatchlist]) -> list[WatchItem]:
    '''관심 종목 행에 최신 업종표의 종목명·시장·업종과 데이터 상태를 붙임
    - 최신 업종표에서 빠진 종목(상장폐지 등)은 그 종목이 있던 가장 최근 업종표 사용
    '''
    base_date = latest_base_date(db)
    codes = [e.stock_code for e in entries]
    latest = (select(StockSector.stock_code, func.max(StockSector.base_date).label('base_date'))
              .where(StockSector.stock_code.in_(codes)).group_by(StockSector.stock_code).subquery())
    sectors = {s.stock_code: s for s in db.scalars(
        select(StockSector).join(latest, (StockSector.stock_code == latest.c.stock_code)
                                 & (StockSector.base_date == latest.c.base_date)))}
    lacking = insufficient_codes(db, codes, base_date) if base_date else set(codes)
    items = []
    for e in entries:
        s = sectors.get(e.stock_code)
        if s is None:  # 업종표에 한 번도 없던 종목 (등록 검사로 생기지 않음)
            continue
        items.append(WatchItem(**stock_item(s).model_dump(), added_on=e.added_on,
                               data_status='insufficient' if e.stock_code in lacking else 'ok'))
    return items


def get_watchlist_entries(db: Session, user_id: int) -> list[UserWatchlist]:
    return db.scalars(select(UserWatchlist).where(UserWatchlist.user_id == user_id)
                      .order_by(UserWatchlist.added_on, UserWatchlist.stock_code)).all()


def add_watch(db: Session, user_id: int, code: str, today: date) -> WatchItem:
    base_date = latest_base_date(db)
    if base_date is None or db.get(StockSector, (base_date, code)) is None:
        raise AppError(404, 'STOCK_NOT_FOUND', '일치하는 종목이 없어요. 종목명이나 6자리 코드를 확인해 주세요')
    if db.get(UserWatchlist, (user_id, code)) is not None:
        raise AppError(409, 'ALREADY_IN_WATCHLIST', '이미 등록한 종목이에요')
    count = db.scalar(select(func.count()).select_from(UserWatchlist).where(UserWatchlist.user_id == user_id))
    if count >= WATCHLIST_LIMIT:
        raise AppError(409, 'WATCHLIST_FULL', '최대 30종목까지 등록할 수 있어요')
    entry = UserWatchlist(user_id=user_id, stock_code=code, added_on=today)
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # 동시에 들어온 같은 종목 추가 요청이 먼저 저장한 경우
        raise AppError(409, 'ALREADY_IN_WATCHLIST', '이미 등록한 종목이에요')
    return watch_items(db, [entry])[0]


@router.get('/stocks/search', response_model=StockSearch)
def get_stock_search(q: str = '', db: Session = Depends(get_db)):
    return StockSearch(items=search_stocks(db, q))


@router.get('/me/watchlist', response_model=Watchlist)
def get_watchlist(user_id: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return Watchlist(items=watch_items(db, get_watchlist_entries(db, user_id)), limit=WATCHLIST_LIMIT)


@router.post('/me/watchlist', response_model=WatchItem, status_code=201)
def post_watchlist(body: WatchAdd, user_id: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return add_watch(db, user_id, body.stock_code.strip(), today_kst())


@router.delete('/me/watchlist/{code}', status_code=204)
def delete_watchlist(code: str, user_id: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    entry = db.get(UserWatchlist, (user_id, code))
    if entry is not None:
        db.delete(entry)
        db.commit()
    return Response(status_code=204)
