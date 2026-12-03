'''데이터 기준 시점 API (SCR-00-E05, F-22·F-23)

- 기준일: KRX 일별 시세(raw_prices, source krx)의 마지막 거래일
- 갱신 지연: 시세 수집 단계(collect_prices)의 마지막 성공이 STALE_HOURS보다 오래됐거나 기록이 없으면 지연
  - 매일 08:30 KST 실행 기준으로 하루 한 번 실패하면 다음 실행 전까지 지연 표시
- 로그인 없이 조회 가능 (체험 모드 화면에도 표시)
'''

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import PipelineRun, RawPrice

PRICE_SOURCE = 'krx'
PRICE_STEP = 'collect_prices'
STALE_HOURS = 36

router = APIRouter(prefix='/api')


class DataStatus(BaseModel):
    base_date: date | None
    last_success_at: datetime | None
    stale: bool


def as_utc(value: datetime | None) -> datetime | None:
    '''SQLite는 시간대 없이 돌려주므로 UTC로 맞춤'''
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def data_status(db: Session, now: datetime | None = None) -> DataStatus:
    now = now or datetime.now(timezone.utc)
    base_date = db.scalar(select(func.max(RawPrice.trade_date)).where(RawPrice.source == PRICE_SOURCE))
    last_success = as_utc(db.scalar(select(func.max(PipelineRun.finished_at))
                                    .where(PipelineRun.step == PRICE_STEP, PipelineRun.status == 'success')))
    stale = last_success is None or now - last_success > timedelta(hours=STALE_HOURS)
    return DataStatus(base_date=base_date, last_success_at=last_success, stale=stale)


@router.get('/data-status', response_model=DataStatus)
def get_data_status(db: Session = Depends(get_db)):
    return data_status(db)
