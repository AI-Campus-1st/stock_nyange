'''활동일 기록 테스트'''

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.activity import record_activity
from app.main import app
from app.models import UserActivityDay
from tests.conftest import user_id_of


def rows(db_session):
    with db_session() as db:
        return [(r.activity_date.isoformat(), r.first_seen_at.replace(tzinfo=None), r.last_seen_at.replace(tzinfo=None))
                for r in db.scalars(select(UserActivityDay).order_by(UserActivityDay.activity_date))]


def test_logged_in_request_records_day(client, db_session):
    client.get('/api/me/watchlist')  # 어떤 API든 로그인 사용자 확인을 거치면 기록
    user_id = user_id_of(client, db_session)
    with db_session() as db:
        assert db.scalars(select(UserActivityDay.user_id)).all() == [user_id]


def test_same_day_updates_last_seen_and_kst_midnight_adds_row(client, db_session):
    user_id = user_id_of(client, db_session)
    with db_session() as db:
        db.query(UserActivityDay).delete()
        db.commit()
        night = datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc)  # 한국 시간 12월 9일 22시
        record_activity(db, user_id, night)
        record_activity(db, user_id, night + timedelta(hours=1, minutes=30))  # 한국 23시 30분, 같은 날
        record_activity(db, user_id, night + timedelta(hours=2, minutes=10))  # 한국 12월 10일 0시 10분
    n = night.replace(tzinfo=None)
    assert rows(db_session) == [
        ('2026-12-09', n, n + timedelta(hours=1, minutes=30)),  # 처음 시각은 그대로, 마지막 시각만 갱신
        ('2026-12-10', n + timedelta(hours=2, minutes=10), n + timedelta(hours=2, minutes=10)),
    ]


def test_not_logged_in_records_nothing(db_session):
    assert TestClient(app).get('/api/me/watchlist').status_code == 401
    assert rows(db_session) == []
