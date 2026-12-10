'''로그인 시도 기록 테이블과 닉네임 대소문자 무시 중복 방지 (F-03 가입·로그인)

- login_attempts: 로그인 실패 1건당 1행. 최근 15분 실패 수로 닉네임·IP별 로그인 차단 판단
  - nickname_key: 입력한 닉네임의 소문자 (없는 닉네임도 기록해 대입 공격 차단)
  - 로그인에 성공하면 그 닉네임의 실패 기록 삭제
- uq_users_nickname_lower: 영문 대소문자를 구분하지 않는 닉네임 중복 방지 (Cat과 cat은 같은 닉네임)
  - 적용 전 서버 DB와 로컬 DB 모두 대소문자만 다른 닉네임이 없음을 확인
- 0012(단어 테스트 답안 기록)의 다음 리비전
'''
from alembic import context, op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE UNIQUE INDEX uq_users_nickname_lower ON users (lower(nickname));

CREATE TABLE login_attempts (
    attempt_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nickname_key    VARCHAR(30)  NOT NULL,
    ip              VARCHAR(45)  NOT NULL,
    attempted_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_login_attempts_nickname ON login_attempts (nickname_key, attempted_at);
CREATE INDEX idx_login_attempts_ip ON login_attempts (ip, attempted_at);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS login_attempts;
DROP INDEX IF EXISTS uq_users_nickname_lower;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0012와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
