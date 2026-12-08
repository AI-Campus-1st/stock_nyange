'''수료 보상과 모의 계좌 (F-39, docs/tech_spec.md 6-6)

- 외부 증권사·은행 연동 없음. 가상 보유 기록(`user_mock_holdings`)을 수집한 종가(`raw_prices`)로 평가
- 지급 종목: `reward_stock_options`의 사용 중(active) 종목 (파이프라인 reward_options가 업종별 시가총액 1위로 갱신)
- 지급: 가상 지급 금액 1,000,000원 ÷ 지급일 종가 = 소수 6자리 수량 (6자리 아래 버림). 1인 1회, 변경 불가
  - 지급일 종가: 지급일 이전 가장 최근 거래일 종가 (주말·휴장일 지급 대비)
- 평가: 수량 × 최신 종가 (원 단위 반올림), 수익률 = (평가금액 - 지급 금액) ÷ 지급 금액 × 100
- 가격: KRX 일별 시세(source krx, 데이터 기준 시점 API와 같은 출처)
  - shortcut: 수정주가가 아니라 지급 후 액면분할·병합이 있으면 수익률이 틀어짐. 해당 종목이 생기면 수량 보정 기록 추가
- 수료 사용자만 (수료 전 403 COURSE_NOT_COMPLETED)
'''

from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.data_status import PRICE_SOURCE
from app.db import get_db
from app.errors import AppError
from app.learn import get_graduated_user_id, today_kst
from app.models import RawPrice, RewardStockOption, StockSector, UserMockHolding

GRANT_AMOUNT = 1_000_000  # 가상 지급 금액 (원)
SHARE_UNIT = Decimal('0.000001')

router = APIRouter(prefix='/api')


class RewardOption(BaseModel):
    stock_code: str
    stock_name: str | None  # 업종 대응표에 없으면 None
    market: str | None
    sector: str | None
    selection_rule: str


class RewardOptionList(BaseModel):
    grant_amount: int
    options: list[RewardOption]  # 업종명순 (추천 순서 없음)


class ClaimIn(BaseModel):
    stock_code: str


class PricePoint(BaseModel):
    date: date
    close: float


class MockAccount(BaseModel):
    stock_code: str
    stock_name: str | None
    granted_on: date
    grant_amount: int
    grant_price: float
    shares: float
    base_date: date  # 평가 기준일 (최신 종가의 거래일)
    close: float
    value: int  # 평가금액 (원)
    return_rate: float  # 수익률 (%, 소수 2자리)
    prices: list[PricePoint]  # 지급일 이후 종가 추이 (첫 점은 지급일 종가)


def stock_info(db: Session, codes: list[str]) -> dict[str, StockSector]:
    '''최신 기준일 업종 대응표에서 종목명·시장·업종'''
    latest = select(func.max(StockSector.base_date)).scalar_subquery()
    rows = db.scalars(select(StockSector).where(StockSector.base_date == latest, StockSector.stock_code.in_(codes)))
    return {r.stock_code: r for r in rows}


def latest_close(db: Session, stock_code: str, on: date) -> tuple[date, Decimal] | None:
    row = db.execute(select(RawPrice.trade_date, RawPrice.close)
                     .where(RawPrice.stock_code == stock_code, RawPrice.source == PRICE_SOURCE, RawPrice.trade_date <= on)
                     .order_by(RawPrice.trade_date.desc()).limit(1)).first()
    return (row[0], Decimal(row[1])) if row else None


def reward_options(db: Session) -> RewardOptionList:
    options = db.scalars(select(RewardStockOption).where(RewardStockOption.active.is_(True))).all()
    info = stock_info(db, [o.stock_code for o in options])
    items = [RewardOption(stock_code=o.stock_code, selection_rule=o.selection_rule,
                          stock_name=getattr(info.get(o.stock_code), 'stock_name', None),
                          market=getattr(info.get(o.stock_code), 'market', None),
                          sector=getattr(info.get(o.stock_code), 'sector_name', None)) for o in options]
    items.sort(key=lambda o: (o.sector or '', o.stock_name or '', o.stock_code))
    return RewardOptionList(grant_amount=GRANT_AMOUNT, options=items)


def mock_account(db: Session, user_id: int, today: date) -> MockAccount:
    holding = db.get(UserMockHolding, user_id)
    if holding is None:
        raise AppError(404, 'REWARD_NOT_CLAIMED', '아직 지급 종목을 고르지 않았어요')
    grant_amount, grant_price, shares = Decimal(holding.grant_amount), Decimal(holding.grant_price), Decimal(holding.shares)
    base_date, close = latest_close(db, holding.stock_code, today) or (holding.granted_on, grant_price)
    value = (shares * close).quantize(Decimal(1), ROUND_HALF_UP)
    rate = ((value - grant_amount) / grant_amount * 100).quantize(Decimal('0.01'), ROUND_HALF_UP)
    rows = db.execute(select(RawPrice.trade_date, RawPrice.close)
                      .where(RawPrice.stock_code == holding.stock_code, RawPrice.source == PRICE_SOURCE,
                             RawPrice.trade_date > holding.granted_on, RawPrice.trade_date <= today)
                      .order_by(RawPrice.trade_date)).all()
    prices = [PricePoint(date=holding.granted_on, close=float(grant_price))] + \
             [PricePoint(date=d, close=float(c)) for d, c in rows]
    info = stock_info(db, [holding.stock_code]).get(holding.stock_code)
    return MockAccount(stock_code=holding.stock_code, stock_name=info.stock_name if info else None,
                       granted_on=holding.granted_on, grant_amount=int(grant_amount), grant_price=float(grant_price),
                       shares=float(shares), base_date=base_date, close=float(close), value=int(value),
                       return_rate=float(rate), prices=prices)


def claim(db: Session, user_id: int, stock_code: str, today: date) -> MockAccount:
    if db.get(UserMockHolding, user_id) is not None:
        raise AppError(409, 'REWARD_ALREADY_CLAIMED', '이미 보상 종목을 받았어요')
    option = db.get(RewardStockOption, stock_code)
    if option is None or not option.active:
        raise AppError(404, 'STOCK_NOT_FOUND', '지급 종목 목록에 없는 종목이에요')
    price = latest_close(db, stock_code, today)
    if price is None:
        raise AppError(503, 'PRICE_NOT_AVAILABLE', '종가를 아직 불러오지 못했어요. 잠시 후 다시 시도해 주세요')
    close = price[1]
    shares = (Decimal(GRANT_AMOUNT) / close).quantize(SHARE_UNIT, ROUND_DOWN)
    try:
        db.add(UserMockHolding(user_id=user_id, stock_code=stock_code, granted_on=today,
                               grant_amount=GRANT_AMOUNT, grant_price=close, shares=shares))
        db.commit()
    except IntegrityError:
        db.rollback()  # 동시에 들어온 두 번째 지급 요청
        raise AppError(409, 'REWARD_ALREADY_CLAIMED', '이미 보상 종목을 받았어요')
    return mock_account(db, user_id, today)


@router.get('/rewards/options', response_model=RewardOptionList)
def get_reward_options(_: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return reward_options(db)


@router.post('/rewards/claim', response_model=MockAccount)
def post_reward_claim(body: ClaimIn, user_id: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return claim(db, user_id, body.stock_code, today_kst())


@router.get('/me/mock-account', response_model=MockAccount)
def get_mock_account(user_id: int = Depends(get_graduated_user_id), db: Session = Depends(get_db)):
    return mock_account(db, user_id, today_kst())
