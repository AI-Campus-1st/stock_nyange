'''애널리스트 요약본 한 줄 요약 열 추가 (심화 F-54, Issue #210)

- mart_analyst_summaries에 headline 추가. docs/schema.sql에는 #210에서 들어감
  - headline: 커뮤니티 [게시판] [전체] 맨 위 카드에 보여 줄 한 줄 요약 (60자 이하)
  - 생성 실패·문장 규칙 위반이면 NULL (요약본은 저장, docs/tech_spec.md 6-11)
- 기존 행은 NULL로 채워짐
'''
from alembic import context, op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE mart_analyst_summaries
    ADD COLUMN headline VARCHAR(60);
'''

DOWNGRADE = '''
ALTER TABLE mart_analyst_summaries
    DROP COLUMN IF EXISTS headline;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0009와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
