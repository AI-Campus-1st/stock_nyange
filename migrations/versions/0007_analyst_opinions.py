'''애널리스트 의견 원본 (Issue #180, 심화 F-54): 미래에셋증권 리서치 게시판 목록 제목에서 꺼낸 의견

- raw_analyst_opinions: 게시글 1건 = 1행. 의견이 매핑된 글만 적재 (Not Rated·매핑에 없는 표현·해외 종목 제외)
  - 기본 키 (broker, post_id): 같은 글을 다시 적재해도 1행
  - target_type: stock(종목, POP-10 보류 중에도 수집) / sector(업종, 커뮤니티 탭 업계 분석)
  - opinion_raw: 제목의 원문 표현, opinion: 표시 단계 (docs/data_spec.md 3-6 매핑)
  - 목표주가는 저장하지 않음
- 6개월 밖 의견도 지우지 않음. 표시 기간은 API에서 계산 (docs/tech_spec.md 6-11)
'''
from alembic import context, op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE raw_analyst_opinions (
    broker          VARCHAR(20)  NOT NULL,
    post_id         VARCHAR(20)  NOT NULL,
    published_at    DATE         NOT NULL,
    title           TEXT         NOT NULL,
    target_type     VARCHAR(10)  NOT NULL CONSTRAINT ck_raw_analyst_opinions_target CHECK (target_type IN ('stock', 'sector')),
    stock_code      VARCHAR(12),
    sector          TEXT,
    opinion_raw     TEXT         NOT NULL,
    opinion         VARCHAR(10)  NOT NULL
                    CONSTRAINT ck_raw_analyst_opinions_opinion CHECK (opinion IN ('바이', '홀드', '셀', '비중확대', '중립', '비중축소')),
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (broker, post_id),
    CONSTRAINT ck_raw_analyst_opinions_subject CHECK (
        (target_type = 'stock' AND stock_code IS NOT NULL) OR (target_type = 'sector' AND sector IS NOT NULL))
);
CREATE INDEX idx_raw_analyst_opinions_target ON raw_analyst_opinions (target_type, published_at DESC);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS raw_analyst_opinions;
'''

TABLES = ['raw_analyst_opinions']


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0006과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
