'''데이터 기준 시점 API 테스트'''

from datetime import date, datetime, timedelta, timezone

from app.data_status import data_status
from app.models import PipelineRun, RawPrice


def add_price(db, day, source='krx'):
    db.add(RawPrice(stock_code='005930', trade_date=day, source=source, close=55000))


def test_empty_db_is_stale(client):
    body = client.get('/api/data-status').json()
    assert body == {'base_date': None, 'last_success_at': None, 'stale': True}


def test_base_date_uses_latest_krx_price(client, db_session):
    with db_session() as db:
        add_price(db, date(2026, 12, 1))
        add_price(db, date(2026, 12, 2))
        add_price(db, date(2026, 12, 3), source='fsc')  # 다른 출처는 기준일에 쓰지 않음
        db.add(PipelineRun(schedule='daily', step='collect_prices', status='success',
                           finished_at=datetime.now(timezone.utc)))
        db.commit()
    body = client.get('/api/data-status').json()
    assert body['base_date'] == '2026-12-02'
    assert body['stale'] is False


def test_stale_after_failed_runs(db_session):
    now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    with db_session() as db:
        add_price(db, date(2026, 12, 2))
        db.add(PipelineRun(schedule='daily', step='collect_prices', status='success', finished_at=now - timedelta(hours=40)))
        db.add(PipelineRun(schedule='daily', step='collect_prices', status='failed', finished_at=now - timedelta(hours=10)))
        db.add(PipelineRun(schedule='daily', step='load_press', status='success', finished_at=now))
        db.commit()
        status = data_status(db, now)
    assert status.base_date == date(2026, 12, 2)
    assert status.stale is True
