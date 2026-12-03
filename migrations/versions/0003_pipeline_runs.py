'''데이터 자동 갱신 (Issue #147): 파이프라인 단계별 실행 기록

- pipeline_runs: `pipeline/run_all.py`가 단계마다 1행 기록 (시작·종료 시각, 성공 여부, 오류 요약)
  - 출처별 마지막 성공 시각으로 데이터 갱신 지연 표시(관리자 웹·서비스 화면 기준 시각)에 사용
  - running으로 남은 행은 실행 중이거나 비정상 종료(서버 재시작 등)된 단계
'''
from alembic import context, op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE pipeline_runs (
    run_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    schedule        VARCHAR(10)  NOT NULL CHECK (schedule IN ('daily', 'weekly', 'local')),
    step            VARCHAR(40)  NOT NULL,
    status          VARCHAR(10)  NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'success', 'failed')),
    started_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    error           TEXT
);
CREATE INDEX idx_pipeline_runs_step ON pipeline_runs (step, status, started_at DESC);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS pipeline_runs;
'''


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
