'''레슨 진행 기록에 회차 추가 (F-34 반복 레슨)

- user_lesson_progress.round_no: 1은 처음 배운 기록, 2 이상은 모든 레슨을 마친 뒤 반복한 기록
- 기본 키를 (user_id, lesson_id, round_no)로 변경. 기존 행은 모두 1회차
- 내리면 2회차 이상 기록은 삭제됨 (예전 기본 키로는 저장할 수 없음)
'''
from alembic import context, op

revision = '0028'
down_revision = '0027'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE user_lesson_progress ADD COLUMN round_no SMALLINT NOT NULL DEFAULT 1 CHECK (round_no >= 1);
ALTER TABLE user_lesson_progress DROP CONSTRAINT user_lesson_progress_pkey;
ALTER TABLE user_lesson_progress ADD PRIMARY KEY (user_id, lesson_id, round_no);
'''

DOWNGRADE = '''
DELETE FROM user_lesson_progress WHERE round_no > 1;
ALTER TABLE user_lesson_progress DROP CONSTRAINT user_lesson_progress_pkey;
ALTER TABLE user_lesson_progress ADD PRIMARY KEY (user_id, lesson_id);
ALTER TABLE user_lesson_progress DROP COLUMN round_no;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0027과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
