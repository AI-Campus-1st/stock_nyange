'''관리자 웹 (Issue #122): 관리자 계정, 감사 기록, 커뮤니티 수동 조치, 회원 계정 상태·임시 비밀번호, 접속 기록, 탈퇴 설문, 버그 제보, 문항 신고

- admin_users: 관리자마다 본인 계정으로 로그인 (일반 회원 users와 분리). 관리자 생성은 admin/create_admin.py
- admin_audit_logs: 관리자 로그인·실패, 조회·변경·조치 기록. 임시 비밀번호 원문은 저장하지 않음
- community_restrictions: 관리자가 내린 경고, 작성 횟수 제한, 작성 금지 (기간·사유·처리자)
- user_activity_days: 회원별 접속일 (하루 1행). 일·주·월 사용자 수와 이용 기간 계산
- withdrawal_surveys: 탈퇴(내 데이터 전체 삭제) 때 선택 설문. 회원 정보와 연결하지 않고 익명 저장
- bug_reports: 회원 앱의 버그 제보. 관리자 웹에서 새 제보 알림과 처리 상태 관리
- question_reports: 문항의 "문제가 이상해요" 신고 (회원당 문항별 1건). 관리자가 확인 후 출제 중지(learn_questions.reviewed = FALSE) 가능
- users 열 추가
  - status: active / suspended (정지 계정은 로그인 불가)
  - must_change_password: 임시 비밀번호로 로그인하면 새 비밀번호 설정 강제
  - temp_password_expires_at: 임시 비밀번호 유효 시각 (지나면 로그인 불가)
'''
from alembic import context, op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE admin_users (
    admin_id        BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username        VARCHAR(30)  NOT NULL UNIQUE,
    display_name    VARCHAR(30)  NOT NULL,
    password_hash   TEXT         NOT NULL,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_login_at   TIMESTAMPTZ
);

CREATE TABLE admin_audit_logs (
    log_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    admin_id        BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    username        VARCHAR(30)  NOT NULL,
    action          VARCHAR(30)  NOT NULL,
    target_type     VARCHAR(20),
    target_id       TEXT,
    detail          JSONB        NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_admin_audit_logs_recent ON admin_audit_logs (created_at DESC);
CREATE INDEX idx_admin_audit_logs_login ON admin_audit_logs (username, action, created_at);

CREATE TABLE community_restrictions (
    restriction_id  BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    kind            VARCHAR(15)  NOT NULL CHECK (kind IN ('warning', 'write_limit', 'write_ban')),
    daily_limit     SMALLINT     CHECK (daily_limit > 0),
    reason          TEXT         NOT NULL,
    starts_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    ends_at         TIMESTAMPTZ,
    admin_id        BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    revoked_at      TIMESTAMPTZ,
    revoked_by      BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK ((kind = 'write_limit') = (daily_limit IS NOT NULL))
);
CREATE INDEX idx_community_restrictions_user ON community_restrictions (user_id, revoked_at);

CREATE TABLE user_activity_days (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    activity_date   DATE         NOT NULL,
    first_seen_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_seen_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, activity_date)
);
CREATE INDEX idx_user_activity_days_date ON user_activity_days (activity_date);

CREATE TABLE withdrawal_surveys (
    survey_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reasons         TEXT[]       NOT NULL DEFAULT '{}',
    comment         TEXT         CHECK (char_length(comment) <= 500),
    member_days     INTEGER      NOT NULL CHECK (member_days >= 0),
    lessons_completed INTEGER    NOT NULL DEFAULT 0,
    course_completed BOOLEAN     NOT NULL DEFAULT FALSE,
    last_chapter    SMALLINT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE bug_reports (
    report_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       REFERENCES users (user_id) ON DELETE SET NULL,
    screen          VARCHAR(30),
    category        VARCHAR(10)  NOT NULL CHECK (category IN ('error', 'display', 'content', 'other')),
    body            TEXT         NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
    app_version     VARCHAR(30),
    status          VARCHAR(12)  NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_progress', 'resolved', 'wontfix')),
    assignee_id     BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    admin_note      TEXT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    resolved_at     TIMESTAMPTZ
);
CREATE INDEX idx_bug_reports_status ON bug_reports (status, created_at DESC);

CREATE TABLE question_reports (
    report_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    user_id         BIGINT       REFERENCES users (user_id) ON DELETE SET NULL,
    reason          VARCHAR(20)  NOT NULL CHECK (reason IN ('wrong_answer', 'ambiguous_choices', 'data_mismatch', 'other')),
    comment         TEXT         CHECK (char_length(comment) <= 200),
    status          VARCHAR(12)  NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_progress', 'resolved', 'wontfix')),
    assignee_id     BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    admin_note      TEXT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    UNIQUE (question_id, user_id)
);
CREATE INDEX idx_question_reports_status ON question_reports (status, created_at DESC);

ALTER TABLE users
    ADD COLUMN status VARCHAR(10) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
    ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN temp_password_expires_at TIMESTAMPTZ;
'''

DOWNGRADE = '''
ALTER TABLE users
    DROP COLUMN IF EXISTS temp_password_expires_at,
    DROP COLUMN IF EXISTS must_change_password,
    DROP COLUMN IF EXISTS status;
DROP TABLE IF EXISTS question_reports;
DROP TABLE IF EXISTS bug_reports;
DROP TABLE IF EXISTS withdrawal_surveys;
DROP TABLE IF EXISTS user_activity_days;
DROP TABLE IF EXISTS community_restrictions;
DROP TABLE IF EXISTS admin_audit_logs;
DROP TABLE IF EXISTS admin_users;
'''

TABLES = ['admin_users', 'admin_audit_logs', 'community_restrictions', 'user_activity_days', 'withdrawal_surveys', 'bug_reports', 'question_reports']


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
