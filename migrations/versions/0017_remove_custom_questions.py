'''맞춤 문제(F-40) 삭제: learn_questions.purpose에서 custom 값과 맞춤 문항 부분 색인 제거

- purpose 허용 값을 word, challenge로 줄임. 0001이 이름 없이 만든 CHECK라 PostgreSQL 자동 이름(learn_questions_purpose_check)으로 지우고 같은 이름으로 다시 생성
- 맞춤 문항 조회용 부분 색인 idx_learn_questions_stock 삭제
- stock_code 열은 유지 (팀원 파이프라인 적재 열 목록에 남아 있음, 값은 NULL)
- purpose = 'custom' 행이 남아 있으면 CHECK 생성이 실패해 마이그레이션 전체가 취소됨 (행을 지우지 않음)
- downgrade: 허용 값과 부분 색인을 원래대로 되돌림
- 0016(pipeline_runs community 실행 기록)의 다음 리비전
'''
from alembic import context, op

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None

UPGRADE = '''
DROP INDEX IF EXISTS idx_learn_questions_stock;
ALTER TABLE learn_questions DROP CONSTRAINT learn_questions_purpose_check;
ALTER TABLE learn_questions ADD CONSTRAINT learn_questions_purpose_check
    CHECK (purpose IN ('word', 'challenge'));
'''

DOWNGRADE = '''
ALTER TABLE learn_questions DROP CONSTRAINT learn_questions_purpose_check;
ALTER TABLE learn_questions ADD CONSTRAINT learn_questions_purpose_check
    CHECK (purpose IN ('word', 'challenge', 'custom'));
CREATE INDEX idx_learn_questions_stock ON learn_questions (stock_code) WHERE purpose = 'custom';
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0016과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
