'''버그 제보 API 테스트'''

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.bug_reports import DAILY_LIMIT, BugReportIn, create_report
from app.main import app
from app.models import BugReport
from tests.conftest import user_id_of

REPORT = {'category': 'display', 'content': '  단어 카드 글자가 겹쳐요  ', 'screen_id': 'SCR-02', 'app_version': '0.1.0'}


def test_create_report(client, db_session):
    res = client.post('/api/bug-reports', json=REPORT)
    assert res.status_code == 201 and res.json()['report_id'] > 0
    with db_session() as db:
        row = db.scalar(select(BugReport))
        assert (row.user_id, row.category, row.body, row.screen, row.app_version, row.status) == (
            user_id_of(client, db_session), 'display', '단어 카드 글자가 겹쳐요', 'SCR-02', '0.1.0', 'new')  # 앞뒤 공백 제거


def test_screen_and_version_optional(client):
    assert client.post('/api/bug-reports', json={'category': 'other', 'content': '기타 의견'}).status_code == 201


def test_invalid_input(client):
    assert client.post('/api/bug-reports', json={**REPORT, 'category': '오류가 나요'}).status_code == 422  # 코드만 허용
    assert client.post('/api/bug-reports', json={**REPORT, 'content': '   '}).status_code == 422
    assert client.post('/api/bug-reports', json={**REPORT, 'content': '가' * 2001}).status_code == 422
    assert client.post('/api/bug-reports', json={**REPORT, 'content': '가' * 2000}).status_code == 201


def test_daily_limit_resets_at_kst_midnight(client, db_session):
    user_id = user_id_of(client, db_session)
    body = BugReportIn(**REPORT)
    # 한국 시간 12월 9일 23시 (UTC 14시)에 10건
    night = datetime(2026, 12, 9, 14, 0, tzinfo=timezone.utc)
    with db_session() as db:
        for _ in range(DAILY_LIMIT):
            create_report(db, user_id, body, night)
        # 전날(한국 시간 12월 8일) 제보는 세지 않음
        db.add(BugReport(user_id=user_id, category='other', body='전날', created_at=night - timedelta(days=1),
                         updated_at=night - timedelta(days=1)))
        db.commit()
        try:
            create_report(db, user_id, body, night + timedelta(minutes=30))
            raise AssertionError('11번째 제보가 통과함')
        except Exception as e:
            assert getattr(e, 'code', None) == 'RATE_LIMITED'
        # 한국 시간 자정(UTC 15시)이 지나면 다시 가능
        assert create_report(db, user_id, body, night + timedelta(hours=1, minutes=1)).report_id > 0


def test_api_rate_limited_message(client):
    for _ in range(DAILY_LIMIT):
        client.post('/api/bug-reports', json=REPORT)
    res = client.post('/api/bug-reports', json=REPORT)
    assert res.status_code == 429 and res.json()['error']['code'] == 'RATE_LIMITED'


def test_requires_login(client):
    assert TestClient(app).post('/api/bug-reports', json=REPORT).status_code == 401
