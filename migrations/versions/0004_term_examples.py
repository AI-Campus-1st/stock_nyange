'''단어 문항 용례 후보 풀 (Issue #137): 새 자료(보도자료·최신 공시·뉴스)가 들어올 때마다 후보를 쌓고 사용·탈락 이력을 유지

- learn_term_examples: 용어별 용례 후보 문장. 원문(뉴스·공시·보도자료) 1건의 문장 1개 = 1행
  - status: candidate(후보) / used(문항에 사용, question_key 기록) / rejected(문항 작성자가 탈락시킴, 다시 제안하지 않음)
  - 같은 (용어, 분류, 출처 종류, 출처 키, 문장)은 1행만 (재추출해도 중복·상태 초기화 없음)
- learn_example_scans: (용어, 분류, 출처 종류)별 마지막 검색 범위. 다음 검색은 이 날짜 근처부터만 (증분 추출)
  - 처음 추가된 용어는 기록이 없어 최근 자료부터 검색
- 문항은 유효기간 없이 유지하므로 용례가 오래되어도 문항을 교체하지 않음 (docs/quiz_production_plan.md)
'''
from alembic import context, op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE learn_term_examples (
    example_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    source_type     VARCHAR(20)  NOT NULL CONSTRAINT ck_learn_term_examples_source CHECK (source_type IN ('news', 'disclosure', 'press')),
    source_key      VARCHAR(80)  NOT NULL,
    sentence        TEXT         NOT NULL,
    url             TEXT         NOT NULL,
    source_title    TEXT,
    publisher       TEXT,
    published_at    DATE         NOT NULL,
    status          VARCHAR(10)  NOT NULL DEFAULT 'candidate'
                    CONSTRAINT ck_learn_term_examples_status CHECK (status IN ('candidate', 'used', 'rejected')),
    question_key    VARCHAR(60)  CONSTRAINT fk_learn_term_examples_question REFERENCES learn_questions (question_key),
    reject_reason   TEXT,
    extracted_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_learn_term_examples UNIQUE (term, category, source_type, source_key, sentence),
    CONSTRAINT fk_learn_term_examples_term FOREIGN KEY (term, category) REFERENCES glossary (term, category),
    CONSTRAINT ck_learn_term_examples_used CHECK ((status = 'used') = (question_key IS NOT NULL))
);
CREATE INDEX idx_learn_term_examples_pick ON learn_term_examples (term, category, status, published_at DESC);

CREATE TABLE learn_example_scans (
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    source_type     VARCHAR(20)  NOT NULL CONSTRAINT ck_learn_example_scans_source CHECK (source_type IN ('news', 'disclosure', 'press')),
    scanned_through DATE         NOT NULL,
    scanned_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (term, category, source_type),
    CONSTRAINT fk_learn_example_scans_term FOREIGN KEY (term, category) REFERENCES glossary (term, category)
);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS learn_example_scans;
DROP TABLE IF EXISTS learn_term_examples;
'''

TABLES = ['learn_term_examples', 'learn_example_scans']


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0003과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
