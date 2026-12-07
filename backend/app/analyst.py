'''애널리스트 업계 분석 API (커뮤니티 탭 [애널리스트 의견], SCR-10-E08, 심화 F-54)

- 표시 기간: 발표일이 조회일로부터 최근 1개월(달력 기준) 안인 업종 의견만 (docs/tech_spec.md 6-11)
  - 경계일 포함 (발표일 >= 조회일 - 1개월). 1개월 전 같은 날짜가 없으면 그 달의 마지막 날
- 업종마다 증권사별 최신 의견 1개. 의견 수 요약도 이 기준
- 정렬: 대표 의견(업종에서 발표일이 가장 늦은 의견)이 비중확대인 업종 먼저, 같은 쪽끼리는 발표일 최신순
- 종목 의견(POP-10)은 보류라 응답하지 않음
- 조회일은 한국 시간 기준 날짜
- 로그인 사용자만 (커뮤니티 탭 접근 조건)
'''

import calendar
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.models import RawAnalystOpinion

SECTOR_OPINIONS = ['비중확대', '중립', '비중축소']
KST = timezone(timedelta(hours=9))  # 조회일은 한국 날짜 기준 (서버 시간대와 무관)
DISPLAY_MONTHS = 1  # 관심 산업이 빨리 바뀌어 최근 1개월만

router = APIRouter(prefix='/api')


class BrokerOpinion(BaseModel):
    broker: str
    opinion: str
    published_at: date


class SectorOpinions(BaseModel):
    sector: str
    opinions: list[BrokerOpinion]  # 증권사별 최신 의견, 발표일 최신순
    counts: dict[str, int]  # 비중확대·중립·비중축소별 증권사 수


class SectorOpinionList(BaseModel):
    as_of: date  # 기준일 (조회일)
    sectors: list[SectorOpinions]


def months_before(day: date, months: int) -> date:
    '''달력 기준 months개월 전 같은 날. 그 날짜가 없으면 그 달의 마지막 날 (2026-08-31 → 2026-02-28)'''
    total = day.year * 12 + day.month - 1 - months
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def sector_opinions(db: Session, today: date) -> SectorOpinionList:
    start = months_before(today, DISPLAY_MONTHS)
    rows = db.scalars(select(RawAnalystOpinion)
                      .where(RawAnalystOpinion.target_type == 'sector',
                             RawAnalystOpinion.published_at >= start,
                             RawAnalystOpinion.published_at <= today)
                      .order_by(RawAnalystOpinion.published_at.desc(), RawAnalystOpinion.post_id.desc()))
    latest: dict[str, dict[str, RawAnalystOpinion]] = {}
    for row in rows:  # 최신순이라 (업종, 증권사)마다 처음 나온 행이 최신 의견
        latest.setdefault(row.sector, {}).setdefault(row.broker, row)

    sectors = []
    for sector, by_broker in latest.items():
        opinions = [BrokerOpinion(broker=r.broker, opinion=r.opinion, published_at=r.published_at)
                    for r in by_broker.values()]
        counts = {name: sum(o.opinion == name for o in opinions) for name in SECTOR_OPINIONS}
        sectors.append(SectorOpinions(sector=sector, opinions=opinions, counts=counts))
    # opinions는 최신순이므로 첫 의견이 대표 의견
    sectors.sort(key=lambda s: (s.opinions[0].opinion != '비중확대', -s.opinions[0].published_at.toordinal()))
    return SectorOpinionList(as_of=today, sectors=sectors)


@router.get('/analyst/sectors', response_model=SectorOpinionList)
def get_sector_opinions(_: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return sector_opinions(db, datetime.now(KST).date())
