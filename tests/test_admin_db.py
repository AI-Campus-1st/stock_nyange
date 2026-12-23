'''관리자 웹 DB 작업 테스트: 임시 비밀번호 발급, 문항 출제 중지·재개, 매출 조회 (DB 없이 가짜 연결로 확인)'''
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import db, security  # noqa: E402

ADMIN = {'admin_id': 1, 'username': 'admin1'}


class FakeResult:
    def __init__(self, rows=(), rowcount=0):
        self.rows, self.rowcount = list(rows), rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConn:
    '''실행한 SQL과 값을 기록. 문항 1개의 paused 값만 실제 DB처럼 바뀜'''

    def __init__(self, paused=False):
        self.paused, self.calls, self.commits = paused, [], 0

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if sql.startswith('SELECT paused FROM learn_questions'):
            return FakeResult([{'paused': self.paused}])
        if sql.startswith('UPDATE learn_questions SET paused'):
            self.paused = params[0]
        if sql.startswith('DELETE FROM sessions'):
            return FakeResult(rowcount=2)
        return FakeResult()

    def commit(self):
        self.commits += 1

    def audits(self):
        '''감사 기록 (작업, 대상 ID, 상세)'''
        return [(p[2], p[4], p[5].obj) for s, p in self.calls if s.startswith('INSERT INTO admin_audit_logs')]


def test_temp_password_is_not_saved_as_plain_text():
    '''임시 비밀번호 원문은 감사 기록을 포함해 DB로 보내는 어떤 값에도 없고, 해시로만 저장 (T-41)'''
    conn = FakeConn()
    temp, expires = db.issue_temp_password(conn, ADMIN, 7, '분실')
    (password_hash, saved_expires, user_id), = [p for s, p in conn.calls if s.startswith('UPDATE users')]
    assert security.verify_password(password_hash, temp) and (saved_expires, user_id) == (expires, 7)
    assert conn.audits() == [('user_temp_password', '7', {'reason': '분실', 'expires_at': expires.isoformat(),
                                                          'sessions_deleted': 2})]
    sent = [getattr(value, 'obj', value) for _, params in conn.calls for value in params]
    assert temp not in str(sent)


def test_pause_and_resume_are_audited():
    '''출제 중지와 재개가 각각 감사 기록에 남고 paused 값이 되돌아옴 (T-47)'''
    conn = FakeConn()
    assert db.set_question_serving(conn, ADMIN, 3, False, '정답 오류') is None and conn.paused is True
    assert db.set_question_serving(conn, ADMIN, 3, False, '다시') == '이미 그 상태예요'
    assert db.set_question_serving(conn, ADMIN, 3, True, '수정 완료') is None and conn.paused is False
    assert conn.audits() == [('question_pause', '3', {'reason': '정답 오류'}), ('question_resume', '3', {'reason': '수정 완료'})]


def test_serving_change_needs_reason():
    conn = FakeConn()
    assert db.set_question_serving(conn, ADMIN, 3, False, '') == '사유를 입력해 주세요'
    assert conn.calls == [] and conn.commits == 0


def test_revenue_query_reads_paid_orders_only():
    '''매출 조회 SQL이 결제 완료(paid) 주문만 고르는지 조건 문구로 확인 (T-44)'''
    conn = FakeConn()
    assert db.load_revenue(conn) == ([], {})
    (sql,) = [s for s, _ in conn.calls if 'FROM coin_orders' in s]
    assert "WHERE status = 'paid' AND paid_at IS NOT NULL" in sql
