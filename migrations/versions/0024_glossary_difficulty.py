'''용어 사전에 용어 난이도(difficulty) 열 추가 (Issue #489)

- difficulty: 용어 난이도 하 / 중 / 상 (docs/quiz/term_difficulty.md 3-1). 미지정이면 NULL
  - 같은 용어가 여러 분류에 있으면 같은 값 (적재 시 load_raw.py에서 검사)
- 원본은 shared/glossary_terms.csv의 '용어 난이도' 열 (적재: pipeline/collect/load_raw.py glossary)
- 0023(주간 리더보드 점수)의 다음 리비전
'''
from alembic import context, op

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE glossary
    ADD COLUMN difficulty VARCHAR(1) CONSTRAINT ck_glossary_difficulty CHECK (difficulty IN ('하', '중', '상'));
'''

DOWNGRADE = '''
ALTER TABLE glossary DROP COLUMN IF EXISTS difficulty;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0023과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
