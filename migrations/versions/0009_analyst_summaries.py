'''애널리스트 업계 분석 요약본 테이블 (심화 F-54, Issue #191)

- mart_analyst_summaries: 매일 배치(`summarize_analyst`)가 만든 LLM 요약본. 하루 1행, 같은 날 다시 만들면 덮어씀
  - summary: 화면에 그대로 보여 줄 요약본(전체 흐름 1문장 + 업종별 문장)
  - sectors: 요약본에 넣은 업종 목록 (JSONB 배열)
  - source_start: 입력 의견 기간의 시작일 (요약일 - 1개월)
- 모든 사용자에게 같은 저장본을 보여 주고 조회 때 LLM을 부르지 않음 (docs/tech_spec.md 6-11)
'''
from alembic import context, op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

TABLES = ['mart_analyst_summaries']

UPGRADE = '''
CREATE TABLE mart_analyst_summaries (
    summary_date    DATE         PRIMARY KEY,          -- 요약일 (KST)
    summary         TEXT         NOT NULL,
    sectors         JSONB        NOT NULL,             -- 요약본에 넣은 업종 목록
    source_start    DATE         NOT NULL,             -- 입력 의견 기간 시작 (요약일 - 1개월)
    llm_model       VARCHAR(50)  NOT NULL,
    prompt_version  VARCHAR(20)  NOT NULL,
    generated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS mart_analyst_summaries;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0008과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
