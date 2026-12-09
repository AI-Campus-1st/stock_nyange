'''업종 대장주 비교 API (F-33, SCR-06, docs/tech_spec.md 6-5)

- 기준일: 종목→업종 대응표(stock_sectors)의 최신 기준일 (sector_trend 단계가 대장주 마트와 같은 날 적재)
- 업종: 같은 (시장, 업종명)의 종목을 기준일 시가총액 순으로 정렬해 순위(rank)와 업종 종목 수(sector_size) 계산
  - 대장주 마트(mart_sector_leaders)는 상위 3개만 저장해 대상 종목이 상위권이면 다음 순위를 채울 수 없어 대응표로 계산
  - 대장주(leaders): 자신을 뺀 상위 3종목. 업종 종목이 4개 미만이면 있는 만큼(few_peers)
- 수익률: 기준일까지 20·120거래일 시가총액 변화율(%, 소수 첫째 자리). 시작일이나 기준일 시세가 없으면 null
  - 대장주 평균: 대장주 시가총액 합의 변화율(시가총액 가중). 시작일 시세가 없는 종목은 빼고 사용 종목 수(leaders_used) 기록
  - 결과(label): 종목 − 대장주 평균이 ±3%p 이내면 similar, 크면 stronger, 작으면 weaker
- 재무비율: 최근 사업보고서(연결 우선, 없으면 별도)의 부채비율·영업이익률·매출 성장률(%)
  - 금융업은 화면이 재무비율 대신 안내 문구 표시. 기업 기준 정보(corp_master) 적재 전이라 업종명이 '금융'인지로 판단
- 차트: 기간 시작일을 0%로 둔 누적 수익률. 시세 없는 날은 null
- 로그인 사용자 중 수료 사용자만 (403 COURSE_NOT_COMPLETED)
- 관심 종목 업종 요약(GET /api/me/watchlist/sector-trends): 관심 종목 목록에 업종 트렌드(mart_sector_trend, 시장 대비)와
  위 규칙의 내 종목 vs 대장주 비교를 붙여 응답 (프로필 탭 관심 종목, SCR-08-E07)
- 오류: 6자리 숫자가 아니거나 시세·고유번호 어디에도 없는 종목 404 STOCK_NOT_FOUND, 업종 대응표에 없는 종목 404 SECTOR_NOT_FOUND
'''

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.learn import get_graduated_user_id
from app.models import MartSectorTrend, RawCorpCode, RawFinancial, RawPrice, StockSector
from app.watchlist import WATCHLIST_LIMIT, WatchItem, get_watchlist_entries, watch_items

PERIODS = {'1m': 20, '6m': 120}  # 거래일 수
SIMILAR_THRESHOLD = 3  # %p. 맞춤 문제(F-40) "대장주 대비 흐름" 정답 기준과 같은 값
LEADER_COUNT = 3
FINANCIAL_SECTOR = '금융'  # KRICS 중분류 금융 업종
PRICE_SOURCE = 'krx'
ANNUAL_REPORT = '11011'  # 사업보고서

# 재무비율 계정: 표준 계정 ID 우선, 없으면 계정명으로 찾음
LIABILITIES = (['ifrs-full_Liabilities'], ['부채총계'], ['BS'])
EQUITY = (['ifrs-full_Equity'], ['자본총계'], ['BS'])
REVENUE = (['ifrs-full_Revenue'], ['매출액', '수익(매출액)', '영업수익'], ['IS', 'CIS'])
OPERATING_INCOME = (['dart_OperatingIncomeLoss', 'ifrs-full_ProfitLossFromOperatingActivities'], ['영업이익', '영업이익(손실)'],
                    ['IS', 'CIS'])

router = APIRouter(prefix='/api')


class PeerStock(BaseModel):
    code: str
    name: str
    market: str
    sector: str


class PeerLeader(BaseModel):
    code: str
    name: str


class PeriodComparison(BaseModel):
    stock_return: float | None
    leader_return: float | None
    leaders_used: int
    diff: float | None
    label: str | None  # similar / stronger / weaker. 계산할 수 없으면 null


class PeerRow(BaseModel):
    code: str
    name: str
    role: str  # stock / leader
    return_1m: float | None
    return_6m: float | None
    is_financial: bool
    financial_year: int | None
    debt_ratio: float | None
    op_margin: float | None
    revenue_growth: float | None


class ChartSeries(BaseModel):
    code: str
    values: list[float | None]


class PeriodChart(BaseModel):
    dates: list[date]
    series: list[ChartSeries]


class Peers(BaseModel):
    stock: PeerStock
    base_date: date
    sector_size: int
    rank: int
    few_peers: bool
    leaders: list[PeerLeader]
    comparison: dict[str, PeriodComparison]
    rows: list[PeerRow]
    chart: dict[str, PeriodChart]


def round1(x: float) -> float:
    return round(x, 1)


def change(caps: list, days: int) -> float | None:
    '''기간 변화율(%): 기준일 값 / 기간 시작일 값 - 1. 거래일이 모자라거나 시세가 없으면 None'''
    if len(caps) <= days:
        return None
    start, end = caps[-1 - days], caps[-1]
    if not start or end is None:
        return None
    return round1((end / start - 1) * 100)


def weighted_change(cap_lists: list[list], days: int) -> tuple[float | None, int]:
    '''대장주 평균: 시가총액 합의 변화율과 계산에 쓴 종목 수'''
    usable = [c for c in cap_lists if len(c) > days and c[-1 - days] and c[-1] is not None]
    if not usable:
        return None, 0
    start = sum(c[-1 - days] for c in usable)
    end = sum(c[-1] for c in usable)
    return round1((end / start - 1) * 100), len(usable)


def label_of(diff: float | None) -> str | None:
    if diff is None:
        return None
    if abs(diff) <= SIMILAR_THRESHOLD:
        return 'similar'
    return 'stronger' if diff > 0 else 'weaker'


def chart_of(dates: list[date], caps: dict[str, list], codes: list[str], days: int) -> PeriodChart:
    '''기간 시작일 0% 기준 누적 수익률. 거래일이 모자라면 있는 첫날부터'''
    start = max(len(dates) - 1 - days, 0)
    series = []
    for code in codes:
        part = caps[code][start:]
        base = part[0] if part else None
        values = [None if not base or v is None else round1((v / base - 1) * 100) for v in part]
        series.append(ChartSeries(code=code, values=values))
    return PeriodChart(dates=dates[start:], series=series)


def financial_ratios(db: Session, code: str) -> dict:
    '''최근 사업보고서 재무비율(%). 재무제표가 없으면 모두 None'''
    empty = {'financial_year': None, 'debt_ratio': None, 'op_margin': None, 'revenue_growth': None}
    corp = select(RawCorpCode.corp_code).where(RawCorpCode.stock_code == code)
    year = db.scalar(select(func.max(RawFinancial.bsns_year))
                     .where(RawFinancial.corp_code.in_(corp), RawFinancial.reprt_code == ANNUAL_REPORT))
    if year is None:
        return empty
    rows = db.scalars(select(RawFinancial)
                      .where(RawFinancial.corp_code.in_(corp), RawFinancial.reprt_code == ANNUAL_REPORT,
                             RawFinancial.bsns_year == year)
                      .order_by(RawFinancial.sj_div, RawFinancial.row_no)).all()
    fs_div = 'CFS' if any(r.fs_div == 'CFS' for r in rows) else 'OFS'
    rows = [r for r in rows if r.fs_div == fs_div]

    def find(account):
        ids, names, statements = account
        return next((r for r in rows if (r.account_id in ids or r.account_nm in names) and r.sj_div in statements
                     and r.thstrm_amount is not None), None)

    liabilities, equity = find(LIABILITIES), find(EQUITY)
    revenue, operating = find(REVENUE), find(OPERATING_INCOME)

    def ratio(a: Decimal | None, b: Decimal | None) -> float | None:
        return None if a is None or not b else round1(float(a / b) * 100)

    return {
        'financial_year': year,
        'debt_ratio': ratio(liabilities and liabilities.thstrm_amount, equity and equity.thstrm_amount),
        'op_margin': ratio(operating and operating.thstrm_amount, revenue and revenue.thstrm_amount),
        'revenue_growth': (None if revenue is None or not revenue.frmtrm_amount
                           else round1((float(revenue.thstrm_amount / revenue.frmtrm_amount) - 1) * 100)),
    }


def stock_exists(db: Session, code: str) -> bool:
    '''업종 대응표 밖이어도 상장 기록(시세·DART 고유번호)이 있으면 있는 종목'''
    return (db.scalar(select(RawPrice.stock_code).where(RawPrice.stock_code == code).limit(1)) is not None
            or db.scalar(select(RawCorpCode.corp_code).where(RawCorpCode.stock_code == code).limit(1)) is not None)


def ordered_sector(db: Session, base_date: date, sector_names: list[str]) -> dict[tuple[str, str], list[StockSector]]:
    '''(시장, 업종) → 종목 목록. 시가총액 순 (시가총액이 없으면 맨 뒤, 같으면 종목코드 순)'''
    rows = db.scalars(select(StockSector)
                      .where(StockSector.base_date == base_date, StockSector.sector_name.in_(sector_names))
                      .order_by(StockSector.market_cap.desc().nulls_last(), StockSector.stock_code)).all()
    groups: dict[tuple[str, str], list[StockSector]] = {}
    for r in rows:
        groups.setdefault((r.market, r.sector_name), []).append(r)
    return groups


def leaders_of(sector: list[StockSector], code: str) -> list[StockSector]:
    '''자신을 뺀 시가총액 상위 3종목 (자신이 상위권이면 다음 순위로 채움)'''
    return [s for s in sector if s.stock_code != code][:LEADER_COUNT]


def market_caps(db: Session, codes: list[str], base_date: date) -> tuple[list[date], dict[str, list]]:
    '''기준일까지 최근 거래일(6개월 변화율에 121일 필요)과 종목별 일별 시가총액. 시세 없는 날은 None'''
    dates = sorted(db.scalars(select(RawPrice.trade_date).distinct()
                              .where(RawPrice.source == PRICE_SOURCE, RawPrice.trade_date <= base_date)
                              .order_by(RawPrice.trade_date.desc()).limit(max(PERIODS.values()) + 1)).all())
    found = db.execute(select(RawPrice.stock_code, RawPrice.trade_date, RawPrice.market_cap)
                       .where(RawPrice.source == PRICE_SOURCE, RawPrice.stock_code.in_(codes),
                              RawPrice.trade_date.in_(dates))).all()
    by_day = {(c, d): float(v) for c, d, v in found if v is not None}
    return dates, {c: [by_day.get((c, d)) for d in dates] for c in codes}


def compare(caps: dict[str, list], code: str, leaders: list[StockSector]) -> dict[str, PeriodComparison]:
    '''기간별 종목 수익률과 대장주 평균(시가총액 가중) 비교'''
    comparison = {}
    for period, days in PERIODS.items():
        own = change(caps[code], days)
        avg, used = weighted_change([caps[s.stock_code] for s in leaders], days)
        diff = None if own is None or avg is None else round1(own - avg)
        comparison[period] = PeriodComparison(stock_return=own, leader_return=avg, leaders_used=used, diff=diff,
                                              label=label_of(diff))
    return comparison


def peers(db: Session, code: str) -> Peers:
    if not (len(code) == 6 and code.isdigit()):
        raise AppError(404, 'STOCK_NOT_FOUND', '일치하는 종목이 없어요')
    base_date = db.scalar(select(func.max(StockSector.base_date)))
    stock = base_date and db.get(StockSector, (base_date, code))
    if stock is None:
        if stock_exists(db, code):
            raise AppError(404, 'SECTOR_NOT_FOUND', '업종 정보가 없는 종목이에요')
        raise AppError(404, 'STOCK_NOT_FOUND', '일치하는 종목이 없어요')

    sector = ordered_sector(db, base_date, [stock.sector_name])[(stock.market, stock.sector_name)]
    rank = next(i for i, s in enumerate(sector, 1) if s.stock_code == code)
    leaders = leaders_of(sector, code)
    members = [stock, *leaders]
    codes = [s.stock_code for s in members]
    dates, caps = market_caps(db, codes, base_date)

    is_financial = stock.sector_name == FINANCIAL_SECTOR
    rows = [PeerRow(code=s.stock_code, name=s.stock_name, role='stock' if s is stock else 'leader',
                    return_1m=change(caps[s.stock_code], PERIODS['1m']), return_6m=change(caps[s.stock_code], PERIODS['6m']),
                    is_financial=is_financial, **financial_ratios(db, s.stock_code))
            for s in members]

    return Peers(
        stock=PeerStock(code=code, name=stock.stock_name, market=stock.market, sector=stock.sector_name),
        base_date=base_date,
        sector_size=len(sector),
        rank=rank,
        few_peers=len(sector) < LEADER_COUNT + 1,
        leaders=[PeerLeader(code=s.stock_code, name=s.stock_name) for s in leaders],
        comparison=compare(caps, code, leaders),
        rows=rows,
        chart={period: chart_of(dates, caps, codes, days) for period, days in PERIODS.items()},
    )


@router.get('/stocks/{code}/peers', response_model=Peers)
def get_peers(code: str, _: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return peers(db, code)


# ---------- 관심 종목 업종 요약 (GET /api/me/watchlist/sector-trends) ----------

class SectorTrendPeriod(BaseModel):
    leader_return: float | None  # 업종 대장주 3개 시가총액 합 변화율(%)
    market_return: float | None  # 같은 시장 전체 변화율(%)
    excess_return: float | None  # 차이(%p)
    trend: str | None  # 시장보다 강함 / 시장과 비슷 / 시장보다 약함 / 데이터 부족


class SectorTrendItem(WatchItem):
    sector_trend: dict[str, SectorTrendPeriod] | None  # 1m / 3m / 6m. 업종 트렌드가 없으면 null
    comparison: dict[str, PeriodComparison] | None  # 1m / 6m 내 종목 vs 대장주. 최신 업종표에 없는 종목이면 null


class SectorTrends(BaseModel):
    base_date: date | None
    items: list[SectorTrendItem]
    limit: int


def pct(x: float | None) -> float | None:
    '''마트의 비율 값(0.128)을 %(12.8)로'''
    return None if x is None else round1(x * 100)


def sector_trend_of(row: MartSectorTrend | None) -> dict[str, SectorTrendPeriod] | None:
    if row is None:
        return None
    return {p: SectorTrendPeriod(leader_return=pct(getattr(row, f'leader_return_{p}')),
                                 market_return=pct(getattr(row, f'market_return_{p}')),
                                 excess_return=pct(getattr(row, f'excess_return_{p}')),
                                 trend=getattr(row, f'trend_{p}'))
            for p in ('1m', '3m', '6m')}


def sector_trends(db: Session, user_id: int) -> SectorTrends:
    '''관심 종목 목록(GET /api/me/watchlist와 같은 항목)에 업종 트렌드와 내 종목 vs 대장주 비교를 붙임
    - 종목마다 따로 조회하지 않고 업종표·시세·트렌드를 한 번씩 모아 조회 (최대 30종목)
    '''
    items = watch_items(db, get_watchlist_entries(db, user_id))
    base_date = db.scalar(select(func.max(StockSector.base_date)))
    if not items or base_date is None:
        return SectorTrends(base_date=base_date, items=[SectorTrendItem(**i.model_dump(), sector_trend=None, comparison=None)
                                                        for i in items], limit=WATCHLIST_LIMIT)

    names = sorted({i.sector for i in items})
    groups = ordered_sector(db, base_date, names)
    current = {s.stock_code: s for sector in groups.values() for s in sector}
    leaders = {i.code: leaders_of(groups[(i.market, i.sector)], i.code) for i in items if i.code in current}
    codes = sorted(set(leaders) | {s.stock_code for ls in leaders.values() for s in ls})
    _, caps = market_caps(db, codes, base_date)
    trends = {(t.market, t.sector_name): t for t in db.scalars(
        select(MartSectorTrend).where(MartSectorTrend.base_date == base_date, MartSectorTrend.sector_name.in_(names)))}

    return SectorTrends(base_date=base_date, limit=WATCHLIST_LIMIT, items=[
        SectorTrendItem(**i.model_dump(),
                        sector_trend=sector_trend_of(trends.get((i.market, i.sector))),
                        comparison=compare(caps, i.code, leaders[i.code]) if i.code in leaders else None)
        for i in items])


@router.get('/me/watchlist/sector-trends', response_model=SectorTrends)
def get_sector_trends(user_id: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return sector_trends(db, user_id)
