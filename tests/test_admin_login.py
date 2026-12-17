'''관리자 로그인 실패 기록 테스트 (admin_core.db.login, DB 없이 가짜 연결로 확인)'''
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import db  # noqa: E402


NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConn:
    '''실행한 SQL과 값을 기록. 실패 기록 조회는 failures(실패 시각 목록), now()는 NOW, 관리자 조회는 없음(없는 아이디)'''

    def __init__(self, failures=()):
        self.failures = list(failures)
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if 'SELECT created_at FROM admin_audit_logs' in sql:
            return FakeResult([{'created_at': t} for t in self.failures])
        if sql.startswith('SELECT now()'):
            return FakeResult([{'now': NOW}])
        return FakeResult([])

    def commit(self):
        pass

    def audit_rows(self):
        return [p for s, p in self.calls if s.startswith('INSERT INTO admin_audit_logs')]


@pytest.mark.parametrize('username, key', [
    ('a' * 30, 'a' * 30),
    ('a' * 31, 'a' * 30),
    ('b' * 200, 'b' * 30),
])
def test_long_username_fails_without_db_error(username, key):
    conn = FakeConn()
    admin, error = db.login(conn, username, 'wrong')
    assert admin is None and error == '아이디 또는 비밀번호가 맞지 않아요'
    (row,) = conn.audit_rows()
    assert row[1] == key and len(row[1]) <= db.USERNAME_MAX  # 감사 기록 열 길이 안
    lookups = [p for s, p in conn.calls if 'FROM admin_users' in s]
    assert lookups == ([] if len(username) > db.USERNAME_MAX else [(username,)])  # 긴 아이디는 계정 조회 생략


def test_long_username_lock_uses_same_key():
    '''실패 기록과 잠금 확인이 같은 키(앞 30자)를 써서 긴 아이디로도 잠금이 걸림'''
    conn = FakeConn(failures=[NOW - timedelta(minutes=1)] * 5)
    admin, error = db.login(conn, 'c' * 40, 'wrong')
    assert admin is None and '잠겼어요' in error
    lookup = [p for s, p in conn.calls if 'SELECT created_at FROM admin_audit_logs' in s][0]
    assert lookup[0] == 'c' * 30 and conn.audit_rows() == []


@pytest.mark.parametrize('failures, locked', [
    ([NOW - timedelta(minutes=14, seconds=50)] + [NOW - timedelta(minutes=1)] * 4, True),
    # 20초 뒤: 가장 오래된 실패가 15분을 넘겼지만 5번째 실패(1분 20초 전)부터 15분이 지나지 않아 잠금 유지 (#403)
    ([NOW - timedelta(minutes=15, seconds=10)] + [NOW - timedelta(minutes=1, seconds=20)] * 4, True),
    ([NOW - timedelta(minutes=15, seconds=10)] * 5, None),
])
def test_lock_lasts_from_limit_failure(failures, locked):
    admin, error = db.login(FakeConn(failures), 'admin1', 'wrong')
    if locked:
        assert error == '로그인 실패가 많아 잠겼어요. 14분 뒤에 다시 시도해 주세요'
    else:
        assert error == '아이디 또는 비밀번호가 맞지 않아요'
