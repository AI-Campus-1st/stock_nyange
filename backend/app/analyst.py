'''애널리스트 의견 API (심화 F-54)

업계 분석 (커뮤니티 탭 [애널리스트 의견], SCR-10-E08·E10)

- 표시 기간: 발표일이 조회일로부터 최근 1개월(달력 기준) 안인 업종 의견만 (docs/tech_spec.md 6-11)
  - 경계일 포함 (발표일 >= 조회일 - 1개월). 1개월 전 같은 날짜가 없으면 그 달의 마지막 날
- 업종마다 증권사별 최신 의견 1개. 의견 수 요약도 이 기준
- 정렬: 대표 의견(업종에서 발표일이 가장 늦은 의견)이 비중확대인 업종 먼저, 같은 쪽끼리는 발표일 최신순
- 요약본: 매일 배치가 저장한 LLM 요약본 중 최신 1개 (모든 사용자에게 같은 저장본, 조회 때 LLM 호출 없음)
  - 표시 기간(1개월) 안에 만든 요약본만. 오늘 생성이 실패했으면 직전 요약본을 생성일과 함께 응답
  - 한 줄 요약(headline, SCR-10-E11)은 같은 요약본 행의 값. 없으면 null
- 조회일은 한국 시간 기준 날짜
- 커뮤니티가 열린 회원만 (커뮤니티 탭 이용 조건: 수료 또는 2주 연속 배지. 비로그인 401, 그 밖 403 COMMUNITY_LOCKED)

관심 종목 의견 (POP-10)
- 최근 1주일(7일, 경계일 포함) 안의 증권사별 최신 의견. 없으면 기간과 관계없이 그 종목의 가장 최신 의견 1건(latest_only)
- 의견 원문을 5단계(매우부정~매우긍정)로 바꿔 응답하고 단계별 증권사 수 계산 (docs/data_spec.md 3-6)
- 관심 종목만 (아니면 404). 관심 종목 등록은 수료 사용자만 가능하므로 수료 확인을 겸함
'''

import calendar
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.errors import AppError
from app.learn import get_community_user_id
from app.models import MartAnalystSummary, RawAnalystOpinion, UserWatchlist

SECTOR_OPINIONS = ['비중확대', '중립', '비중축소']
KST = timezone(timedelta(hours=9))  # 조회일은 한국 날짜 기준 (서버 시간대와 무관)
DISPLAY_MONTHS = 1  # 관심 산업이 빨리 바뀌어 최근 1개월만
STOCK_DISPLAY_DAYS = 7
LEVELS = ['매우부정', '부정', '중립', '긍정', '매우긍정']
# 종목 의견 원문(소문자) → 5단계. 수집기 STOCK_OPINIONS의 원문 표현과 같은 목록 (테스트로 확인)
STOCK_LEVELS = {
    'strong buy': '매우긍정',
    **dict.fromkeys(['buy', '매수', 'trading buy', 'outperform'], '긍정'),
    **dict.fromkeys(['hold', '보유', '중립', 'marketperform'], '중립'),
    **dict.fromkeys(['underperform', 'reduce'], '부정'),
    **dict.fromkeys(['sell', '매도'], '매우부정'),
}

router = APIRouter(prefix='/api')


class BrokerOpinion(BaseModel):
    broker: str
    opinion: str
    published_at: date


class SectorOpinions(BaseModel):
    sector: str
    opinions: list[BrokerOpinion]  # 증권사별 최신 의견, 발표일 최신순
    counts: dict[str, int]  # 비중확대·중립·비중축소별 증권사 수


class SectorSummary(BaseModel):
    text: str  # 전체 흐름 1문장 + 업종별 문장 (줄바꿈 구분)
    headline: str | None  # 한 줄 요약 1문장. 없으면 None
    generated_on: date  # 요약일


class SectorOpinionList(BaseModel):
    as_of: date  # 기준일 (조회일)
    summary: SectorSummary | None  # LLM 요약본. 없으면 None
    sectors: list[SectorOpinions]


class StockLevelOpinion(BaseModel):
    broker: str
    level: str  # 매우부정 / 부정 / 중립 / 긍정 / 매우긍정
    published_at: date


class StockOpinionList(BaseModel):
    as_of: date
    stock_code: str
    opinions: list[StockLevelOpinion]  # 증권사별 최신 의견, 발표일 최신순
    counts: dict[str, int]  # 5단계별 증권사 수 (막대그래프)
    latest_only: bool  # 1주일 안의 의견이 없어 가장 최신 의견 1건만 보냈는지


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
    summary = db.scalars(select(MartAnalystSummary)
                         .where(MartAnalystSummary.summary_date >= start, MartAnalystSummary.summary_date <= today)
                         .order_by(MartAnalystSummary.summary_date.desc()).limit(1)).first()
    return SectorOpinionList(
        as_of=today, sectors=sectors,
        summary=SectorSummary(text=summary.summary, headline=summary.headline, generated_on=summary.summary_date)
        if summary else None)


def stock_opinions(db: Session, stock_code: str, today: date) -> StockOpinionList:
    rows = list(db.scalars(select(RawAnalystOpinion)
                           .where(RawAnalystOpinion.target_type == 'stock', RawAnalystOpinion.stock_code == stock_code,
                                  RawAnalystOpinion.published_at <= today)
                           .order_by(RawAnalystOpinion.published_at.desc(), RawAnalystOpinion.post_id.desc())))
    start = today - timedelta(days=STOCK_DISPLAY_DAYS)
    latest: dict[str, RawAnalystOpinion] = {}
    for row in rows:
        if row.published_at >= start:
            latest.setdefault(row.broker, row)
    latest_only = not latest and bool(rows)
    picked = rows[:1] if latest_only else list(latest.values())
    opinions = [StockLevelOpinion(broker=r.broker, level=STOCK_LEVELS[r.opinion_raw.lower()], published_at=r.published_at)
                for r in picked]
    counts = {level: sum(o.level == level for o in opinions) for level in LEVELS}
    return StockOpinionList(as_of=today, stock_code=stock_code, opinions=opinions, counts=counts, latest_only=latest_only)


@router.get('/analyst/sectors', response_model=SectorOpinionList)
def get_sector_opinions(_: int = Depends(get_community_user_id), db: Session = Depends(get_db)):
    return sector_opinions(db, datetime.now(KST).date())


@router.get('/analyst/stocks/{code}', response_model=StockOpinionList)
def get_stock_opinions(code: str, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    if db.get(UserWatchlist, (user_id, code)) is None:
        raise AppError(404, 'NOT_IN_WATCHLIST', '관심 종목에 있는 종목만 볼 수 있어요')
    return stock_opinions(db, code, datetime.now(KST).date())
