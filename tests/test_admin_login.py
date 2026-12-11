'''관리자 로그인 실패 기록 테스트 (admin_core.db.login, DB 없이 가짜 연결로 확인)'''
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import db  # noqa: E402


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConn:
    '''실행한 SQL과 값을 기록. 실패 횟수 조회는 failures, 관리자 조회는 None(없는 아이디)'''

    def __init__(self, failures=0):
        self.failures = failures
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if 'count(*)' in sql:
            return FakeResult({'n': self.failures})
        return FakeResult(None)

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
    conn = FakeConn(failures=10)
    admin, error = db.login(conn, 'c' * 40, 'wrong')
    assert admin is None and '잠겼어요' in error
    count_params = [p for s, p in conn.calls if 'count(*)' in s][0]
    assert count_params[0] == 'c' * 30 and conn.audit_rows() == []
