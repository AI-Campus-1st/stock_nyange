'''실데이터 문항 입력 데이터: 공시 접수 시각, 판정 용도, 수정주가 이벤트일 (Issue #270)

- raw_disclosures.rcept_time: KIND 공시 상세검색의 접수 시각 (분 단위). DART 목록에는 접수일만 있어 급변일 구간 공시만 채움
- mart_disclosure_labels.use_type: 급변일 원인 후보·jump_cause 오답 보기 선정 구분
  - risk(원인 후보) / distractor(해당 없음, 오답 가능) / no_distractor(해당 없음, 오답 제외) / excluded(후속·반응 공시, 후보·오답 모두 제외)
  - 기존 LLM 라벨은 NULL
- mart_price_adjust_events: 분할·병합·권리락 등 수정주가 이벤트일 (pykrx 수정주가 ÷ KRX 원 주가 비율 변화, price_adjust_events.py)
  - 급변일 탐지 제외 조건 (docs/quiz/quiz_pipeline_spec.md 5장)
'''
from alembic import context, op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE raw_disclosures
    ADD COLUMN rcept_time TIME;

ALTER TABLE mart_disclosure_labels
    ADD COLUMN use_type VARCHAR(20);
ALTER TABLE mart_disclosure_labels
    ADD CONSTRAINT ck_mart_disclosure_labels_use_type
    CHECK (use_type IN ('risk', 'distractor', 'no_distractor', 'excluded'));

CREATE TABLE mart_price_adjust_events (
    stock_code      VARCHAR(12)  NOT NULL,
    event_date      DATE         NOT NULL,
    kind            VARCHAR(10)  NOT NULL CHECK (kind IN ('split', 'merge', 'rights', 'other')),
    factor          NUMERIC(14, 6) NOT NULL,
    shares_ratio    NUMERIC(14, 6),
    raw_return      NUMERIC(10, 6),
    computed_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (stock_code, event_date)
);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS mart_price_adjust_events;

ALTER TABLE mart_disclosure_labels
    DROP CONSTRAINT IF EXISTS ck_mart_disclosure_labels_use_type;
ALTER TABLE mart_disclosure_labels
    DROP COLUMN IF EXISTS use_type;

ALTER TABLE raw_disclosures
    DROP COLUMN IF EXISTS rcept_time;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0010과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
