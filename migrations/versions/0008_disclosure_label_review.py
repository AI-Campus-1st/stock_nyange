'''공시 라벨 검수 열 추가 (Issue #187)

- mart_disclosure_labels에 사람 검수 열 3개 추가. docs/schema.sql에는 #137에서 들어갔으나 마이그레이션에 빠져 있었음
  - reviewed: 검수 완료 여부. TRUE인 라벨만 3장 risk_type 문항 정답 근거 (docs/tech_spec.md)
  - reviewed_by, reviewed_at: 검수자, 검수 시각
- 기존 행은 reviewed = FALSE로 채워짐
'''
from alembic import context, op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE mart_disclosure_labels
    ADD COLUMN reviewed BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN reviewed_by VARCHAR(30),
    ADD COLUMN reviewed_at TIMESTAMPTZ;
'''

DOWNGRADE = '''
ALTER TABLE mart_disclosure_labels
    DROP COLUMN IF EXISTS reviewed_at,
    DROP COLUMN IF EXISTS reviewed_by,
    DROP COLUMN IF EXISTS reviewed;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0007과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
