'''오늘의 뉴스와 업종 개인화 테이블 추가 (F-57, F-58, Issue #486)

- news_briefs: 오늘의 뉴스 카드 (일반 시황 market 하루 1개, 업종별 sector). LLM 웹 검색으로 매일 생성
  - (brief_date, kind, sector_name) UNIQUE NULLS NOT DISTINCT: 일반 시황 카드의 sector_name이 NULL이어도 하루 1개만 허용
- learn_questions.purpose에 news(오늘의 문제) 추가, news 문항은 단어 문항과 같은 수준별 유형만 허용
  - purpose CHECK는 0001이 이름 없이 만든 제약이라 자동 이름(learn_questions_purpose_check)으로 지우고 다시 생성 (0017과 같은 방식)
- news_brief_questions: 카드와 오늘의 문제 연결 (카드마다 하수 2 + 중수 1)
- user_news_answers: 오늘의 문제 풀이 (문항별 첫 제출, 그날 첫 정답에만 보상)
- user_sector_prefs: 가입 직후 고른 관심 업종 1개
- user_sector_signals: 챗봇 답변 출처·커뮤니티 글 종목의 업종 관심 신호
- 되돌리기: 새 테이블 삭제, purpose = 'news' 문항 삭제 후 purpose CHECK를 word, challenge로 복구
- 0024(용어 난이도 열)의 다음 리비전
'''
from alembic import context, op

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE news_briefs (
    brief_id        BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brief_date      DATE         NOT NULL,
    kind            VARCHAR(10)  NOT NULL CONSTRAINT ck_news_briefs_kind CHECK (kind IN ('market', 'sector')),
    sector_name     TEXT,
    headline        VARCHAR(60)  NOT NULL,
    summary         TEXT         NOT NULL,
    body            TEXT         NOT NULL,
    sources         JSONB        NOT NULL,
    llm_model       VARCHAR(50)  NOT NULL,
    prompt_version  VARCHAR(20)  NOT NULL,
    generated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_news_briefs_sector CHECK ((kind = 'market') = (sector_name IS NULL)),
    CONSTRAINT uq_news_briefs_day UNIQUE NULLS NOT DISTINCT (brief_date, kind, sector_name)
);

ALTER TABLE learn_questions DROP CONSTRAINT learn_questions_purpose_check;
ALTER TABLE learn_questions ADD CONSTRAINT learn_questions_purpose_check
    CHECK (purpose IN ('word', 'challenge', 'news'));
ALTER TABLE learn_questions ADD CONSTRAINT ck_learn_questions_news CHECK (
    purpose <> 'news'
    OR (question_key IS NOT NULL AND term IS NOT NULL AND level IS NOT NULL AND stage IS NOT NULL AND (
        (level = '하수' AND qtype IN ('meaning', 'blank'))
        OR (level = '중수' AND qtype = 'result')
    ))
);

CREATE TABLE news_brief_questions (
    brief_id        BIGINT       NOT NULL REFERENCES news_briefs (brief_id) ON DELETE CASCADE,
    seq             SMALLINT     NOT NULL,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    PRIMARY KEY (brief_id, seq),
    CONSTRAINT uq_news_brief_questions_question UNIQUE (question_id)
);

CREATE TABLE user_news_answers (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    answered_on     DATE         NOT NULL,
    answer          TEXT         NOT NULL,
    correct         BOOLEAN      NOT NULL,
    rewarded        BOOLEAN      NOT NULL DEFAULT FALSE,
    answered_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, question_id)
);
CREATE INDEX idx_user_news_answers_day ON user_news_answers (user_id, answered_on);

CREATE TABLE user_sector_prefs (
    user_id         BIGINT       PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    sector_name     TEXT         NOT NULL,
    chosen_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE user_sector_signals (
    signal_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    sector_name     TEXT         NOT NULL,
    source          VARCHAR(10)  NOT NULL CONSTRAINT ck_user_sector_signals_source CHECK (source IN ('chat', 'community')),
    ref_key         VARCHAR(80)  NOT NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_user_sector_signals UNIQUE (user_id, source, ref_key, sector_name)
);
CREATE INDEX idx_user_sector_signals_recent ON user_sector_signals (user_id, created_at DESC);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS user_sector_signals;
DROP TABLE IF EXISTS user_sector_prefs;
DROP TABLE IF EXISTS user_news_answers;
DROP TABLE IF EXISTS news_brief_questions;
DROP TABLE IF EXISTS news_briefs;
DELETE FROM learn_questions WHERE purpose = 'news';
ALTER TABLE learn_questions DROP CONSTRAINT IF EXISTS ck_learn_questions_news;
ALTER TABLE learn_questions DROP CONSTRAINT learn_questions_purpose_check;
ALTER TABLE learn_questions ADD CONSTRAINT learn_questions_purpose_check
    CHECK (purpose IN ('word', 'challenge'));
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0024와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
