'''업종 관심도 API (심화 F-55, 커뮤니티 탭 [관심도] 하위 탭)

- 업종: 종목→업종 대응표(stock_sectors) 최신 기준일의 KRICS 중분류 24개 (시장 구분 없이 업종명 단위로 합침)
- 지표 3개
  1. 시가총액 변화율: 시세(raw_prices, krx) 최신 거래일과 1개월·3개월 전 거래일(그 날짜 이전 가장 가까운 거래일)의
     업종 시가총액 비교. 두 날짜 모두 시가총액이 있는 종목만 합산 (신규 상장 종목이 변화율을 부풀리지 않도록)
  2. 최근 뉴스 수: 수집 뉴스(raw_news) 최신 날짜부터 1개월 안의 기사 중 기사 기관명(orgs)에 그 업종 종목명이 나온 기사 수
     - 한 기사에 같은 업종 종목이 여러 개 나와도 그 업종은 1건
     - 수집 단계에서 중복·예외로 표시한 기사(excluded 값 있음)는 제외
     - 수집 검색어가 '코스피'라 코스닥 업종은 적게 잡힘
  3. 애널리스트 글 수: 발표일이 조회일로부터 최근 1개월 안인 리포트 수 (애널리스트 의견 탭과 같은 기간)
     - 종목 리포트: 종목코드의 업종
     - 업종 리포트: 증권사 업종명 → KRICS 중분류 대응표(ANALYST_SECTOR_MAP). 여러 업종에 대응하면 각 업종에 1건씩
- 정렬: 업종 시가총액 큰 순
- 로그인 사용자만 (커뮤니티 탭 접근 조건, 애널리스트 의견 API와 같음)
- 화면은 이 API로 표·그래프를 그림 (화면 구현은 후속)
'''

from collections import Counter, defaultdict
from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.analyst import KST, months_before
from app.auth import get_current_user_id
from app.db import get_db
from app.models import RawAnalystOpinion, RawPrice, StockSector

PRICE_SOURCE = 'krx'
DISPLAY_MONTHS = 1
CAP_MONTHS = (1, 3)
# 증권사 업종명 → KRICS 중분류. 업종마다 대표 종목들이 stock_sectors에서 속한 중분류로 정함 (2026-12-09, KRICS 기준일 2026-12-02)
# 해외 산업(글로벌 AI 등)은 국내 업종에 대응하지 않아 넣지 않음
# shortcut: 목록에 없는 새 업종명 리포트는 세지 않음, 수집 업종명이 늘면 이 표에 추가
ANALYST_SECTOR_MAP = {
    '방산': ['자본재'],                              # 한화에어로스페이스, 한국항공우주, 현대로템
    '반도체': ['반도체 및 디스플레이'],              # 삼성전자, SK하이닉스, DB하이텍, 한미반도체
    '항공업': ['모빌리티 서비스'],                   # 대한항공, 제주항공, 진에어
    '화장품': ['필수소비재'],                        # 아모레퍼시픽, LG생활건강, 코스맥스, 에이피알
    '기초소재': ['소재', '기초 화학'],               # POSCO홀딩스, 고려아연, 현대제철 / LG화학, 롯데케미칼
    '전기전자': ['IT 하드웨어'],                     # 삼성전기, LG이노텍 (LG전자는 자유소비재, LG디스플레이는 반도체 및 디스플레이)
    '통신장비': ['IT 하드웨어'],                     # 케이엠더블유, 쏠리드, RFHIC, 에이스테크
    '의료기기/디지털헬스': ['헬스케어 제품 및 서비스'],  # 클래시스, 덴티움, 루닛, 뷰노, 레이
    '자동차/모빌리티': ['자동차 및 부품'],           # 현대차, 기아, 현대모비스, HL만도
    '한국 태양광': ['에너지'],                       # 한화솔루션, HD현대에너지솔루션
    'AI인프라': ['배터리 및 전기 장비'],             # HD현대일렉트릭, LS ELECTRIC, 효성중공업, 산일전기
}

router = APIRouter(prefix='/api')


class SectorInterest(BaseModel):
    sector: str
    stock_count: int
    market_cap: int                    # 최신 거래일 업종 시가총액 합계(원)
    cap_change: dict[str, float | None]  # '1m'·'3m' → 변화율(0.128 = 12.8%), 비교할 시세가 없으면 None
    news_count: int
    analyst_count: int


class InterestOut(BaseModel):
    price_date: date | None            # 시가총액 기준 거래일
    news_from: date | None
    news_to: date | None               # 수집 뉴스 최신 날짜
    analyst_from: date
    analyst_to: date
    sectors: list[SectorInterest]


def latest_sectors(db: Session) -> dict[str, tuple[str, str]]:
    '''종목코드 → (종목명, 업종) (최신 기준일)'''
    base = db.scalar(select(func.max(StockSector.base_date)))
    rows = db.execute(select(StockSector.stock_code, StockSector.stock_name, StockSector.sector_name)
                      .where(StockSector.base_date == base)).all()
    return {code: (name, sector) for code, name, sector in rows}


def market_caps(db: Session) -> tuple[date | None, dict[date, dict[str, int]]]:
    '''최신 거래일과, 최신·1개월·3개월 전 거래일별 종목 시가총액'''
    latest = db.scalar(select(func.max(RawPrice.trade_date)).where(RawPrice.source == PRICE_SOURCE))
    if latest is None:
        return None, {}
    days = {latest} | {d for m in CAP_MONTHS if (d := db.scalar(
        select(func.max(RawPrice.trade_date)).where(RawPrice.source == PRICE_SOURCE,
                                                    RawPrice.trade_date <= months_before(latest, m))))}
    rows = db.execute(select(RawPrice.trade_date, RawPrice.stock_code, RawPrice.market_cap)
                      .where(RawPrice.source == PRICE_SOURCE, RawPrice.trade_date.in_(days),
                             RawPrice.market_cap.is_not(None))).all()
    caps: dict[date, dict[str, int]] = defaultdict(dict)
    for day, code, cap in rows:
        caps[day][code] = int(cap)
    return latest, caps


def cap_change(codes: list[str], now: dict[str, int], before: dict[str, int] | None) -> float | None:
    '''두 날짜 모두 시가총액이 있는 종목만 합친 변화율'''
    both = [c for c in codes if c in now and before and c in before]
    old = sum(before[c] for c in both) if both else 0
    return sum(now[c] for c in both) / old - 1 if old else None


def news_orgs(db: Session) -> tuple[date | None, date | None, list[list[str]]]:
    '''수집 뉴스 최신 날짜부터 1개월 안의 기사별 기관명 목록 (raw_news는 백엔드 모델이 없어 SQL로 조회)'''
    latest = db.execute(text('SELECT max(news_date) FROM raw_news')).scalar()
    if latest is None:
        return None, None, []
    start = months_before(latest, DISPLAY_MONTHS)
    rows = db.execute(text('SELECT orgs FROM raw_news WHERE news_date >= :s AND excluded IS NULL'), {'s': start}).scalars()
    return start, latest, [list(r or []) for r in rows]


def analyst_counts(db: Session, stocks: dict[str, tuple[str, str]], start: date, today: date) -> Counter:
    rows = db.execute(select(RawAnalystOpinion.target_type, RawAnalystOpinion.stock_code, RawAnalystOpinion.sector)
                      .where(RawAnalystOpinion.published_at >= start, RawAnalystOpinion.published_at <= today)).all()
    counts = Counter()
    for kind, code, sector in rows:
        if kind == 'stock':
            counts.update([stocks[code][1]] if code in stocks else [])
        else:
            counts.update(ANALYST_SECTOR_MAP.get(sector, []))
    return counts


def news_counts(stocks: dict[str, tuple[str, str]], articles: list[list[str]]) -> Counter:
    # shortcut: 기관명과 종목명이 정확히 같을 때만 셈('하이닉스'는 SK하이닉스로 안 잡힘), 별칭 표가 필요하면 추가
    sector_of = {name: sector for name, sector in stocks.values()}
    return Counter(s for orgs in articles for s in {sector_of[o] for o in orgs if o in sector_of})


def sector_interest(db: Session, today: date) -> InterestOut:
    stocks = latest_sectors(db)
    price_date, caps = market_caps(db)
    news_from, news_to, articles = news_orgs(db)
    analyst_from = months_before(today, DISPLAY_MONTHS)
    analysts, news = analyst_counts(db, stocks, analyst_from, today), news_counts(stocks, articles)

    codes_by_sector = defaultdict(list)
    for code, (_, sector) in stocks.items():
        codes_by_sector[sector].append(code)
    now = caps.get(price_date, {})
    olds = {f'{m}m': caps.get(max((d for d in caps if d <= months_before(price_date, m)), default=None))
            for m in CAP_MONTHS} if price_date else {}
    sectors = [SectorInterest(sector=sector, stock_count=len(codes), market_cap=sum(now.get(c, 0) for c in codes),
                              cap_change={k: cap_change(codes, now, old) for k, old in olds.items()},
                              news_count=news[sector], analyst_count=analysts[sector])
               for sector, codes in codes_by_sector.items()]
    sectors.sort(key=lambda s: (-s.market_cap, s.sector))
    return InterestOut(price_date=price_date, news_from=news_from, news_to=news_to, analyst_from=analyst_from,
                       analyst_to=today, sectors=sectors)


@router.get('/community/interest', response_model=InterestOut)
def get_interest(_: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return sector_interest(db, datetime.now(KST).date())
