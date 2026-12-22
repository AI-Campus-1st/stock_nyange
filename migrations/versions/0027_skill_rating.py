'''사용자 점수·문항 점수 테이블 추가 (F-34 문항 선택, Issue #508)

- user_skill: 사용자 점수, 첫 레슨 평가 이후 반영 답안 수, 초기 점수를 정한 시각
- learn_question_stats: 문항 점수, 반영 답안 수, 정답 수. 반영한 답안이 없는 문항은 행이 없음
- 계산 규칙: docs/quiz/term_difficulty.md 4-3, 5-1 (backend/app/skill.py)
- 0026(pipeline_runs.schedule에 news 허용)의 다음 리비전
'''
from alembic import context, op

revision = '0027'
down_revision = '0026'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE user_skill (
    user_id         BIGINT        PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    rating          NUMERIC(7, 2) NOT NULL DEFAULT 1000,
    n_answers       INTEGER       NOT NULL DEFAULT 0,
    initialized_at  TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT now()
);

CREATE TABLE learn_question_stats (
    question_id     BIGINT        PRIMARY KEY REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    rating          NUMERIC(7, 2) NOT NULL,
    n_answers       INTEGER       NOT NULL DEFAULT 0,
    n_correct       INTEGER       NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT now()
);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS learn_question_stats;
DROP TABLE IF EXISTS user_skill;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0026과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
