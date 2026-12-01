-- 스톡냥이 (Stock_NyangE) DB 스키마 (설계 기준 초안)
-- - 대상: PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`)
-- - 근거: docs/tech_spec.md 7-2 저장 구조, docs/data_spec.md
-- - 실제 테이블 생성·변경은 Alembic 마이그레이션으로 관리하고, 이 파일은 설계 기준 문서로 유지
-- - 계층: raw(원본) → mart(가공·산출) → 학습 콘텐츠 → 사용자·세션 → 벡터
-- - 모든 raw 테이블에 source, collected_at 컬럼과 중복 방지용 기본 키(또는 UNIQUE) 포함
-- - 식별자: DART 고유번호 corp_code(8자리), 종목코드 stock_code(6자리, 신규 영문 혼합 코드 대비 VARCHAR)
-- - 재실행 시 INSERT ... ON CONFLICT (기본 키) DO UPDATE 로 upsert

CREATE EXTENSION IF NOT EXISTS vector;


-- =========================================================
-- 1. raw: 외부 원본
-- =========================================================

-- DART 고유번호 목록 (corpCode.xml)
CREATE TABLE raw_corp_codes (
    corp_code       CHAR(8)      PRIMARY KEY,
    corp_name       TEXT         NOT NULL,
    stock_code      VARCHAR(12),                      -- 비상장사는 NULL
    modify_date     DATE,
    source          TEXT         NOT NULL DEFAULT 'dart',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 기업 기본정보 (공공데이터포털 금융위원회_기업기본정보): 업종, 시장, 결산월
CREATE TABLE raw_corp_info (
    corp_code       CHAR(8)      PRIMARY KEY,
    stock_code      VARCHAR(12),
    market          VARCHAR(10),                      -- KOSPI / KOSDAQ / KONEX
    sector_code     VARCHAR(10),
    sector_name     TEXT,
    fiscal_month    SMALLINT,
    source          TEXT         NOT NULL DEFAULT 'data_go_kr',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- DART 단일회사 전체 재무제표 (fnlttSinglAcntAll)
-- - 계정 1행 단위. 연결(CFS)이 없으면 별도(OFS)로 대체한 결과를 저장
CREATE TABLE raw_financials (
    corp_code        CHAR(8)      NOT NULL,
    bsns_year        SMALLINT     NOT NULL,
    reprt_code       CHAR(5)      NOT NULL,           -- 11011 사업보고서, 11012 반기보고서 등
    fs_div           VARCHAR(3)   NOT NULL,           -- CFS 연결 / OFS 별도
    sj_div           VARCHAR(5)   NOT NULL,           -- BS 재무상태표, IS 손익계산서, CIS, CF, SCE
    ord              INTEGER      NOT NULL,           -- 계정 표시 순서
    account_id       TEXT,
    account_nm       TEXT         NOT NULL,
    account_detail   TEXT,
    thstrm_amount    NUMERIC(20, 0),                  -- 당기
    frmtrm_amount    NUMERIC(20, 0),                  -- 전기
    bfefrmtrm_amount NUMERIC(20, 0),                  -- 전전기
    currency         VARCHAR(5),
    rcept_no         CHAR(14)     NOT NULL,           -- 앞 8자리가 제출일
    source           TEXT         NOT NULL DEFAULT 'dart',
    collected_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (corp_code, bsns_year, reprt_code, fs_div, sj_div, ord)
);

-- DART 회계감사인·감사의견 (accnutAdtorNmNdAdtOpinion), 당기 행만 저장
CREATE TABLE raw_audit_opinions (
    corp_code       CHAR(8)      NOT NULL,
    bsns_year       SMALLINT     NOT NULL,            -- 요청한 사업연도 (응답의 "제00기(당기)" 대신)
    reprt_code      CHAR(5)      NOT NULL,
    auditor         TEXT,
    opinion_raw     TEXT,                             -- 원문 표기 ("적정", "의견거절" 등)
    opinion_group   VARCHAR(10),                      -- 적정 / 비적정 / 확인 불가
    rcept_no        CHAR(14),
    source          TEXT         NOT NULL DEFAULT 'dart',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (corp_code, bsns_year, reprt_code)
);

-- DART 공시 목록·원문
CREATE TABLE raw_disclosures (
    rcept_no        CHAR(14)     PRIMARY KEY,
    corp_code       CHAR(8)      NOT NULL,
    stock_code      VARCHAR(12),
    report_nm       TEXT         NOT NULL,
    rcept_dt        DATE         NOT NULL,
    pblntf_ty       CHAR(1),                          -- 공시 유형 (A 정기, B 주요사항, I 거래소 등)
    body            TEXT,                             -- 원문 텍스트 (임베딩 대상만 수집)
    source          TEXT         NOT NULL DEFAULT 'dart',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_raw_disclosures_corp_date ON raw_disclosures (corp_code, rcept_dt);

-- KIND 관리종목 지정·사유추가·해제 공시 (공시 상세검색)
CREATE TABLE raw_kind_managed (
    acpt_no         VARCHAR(20)  PRIMARY KEY,         -- KIND 접수번호
    stock_code      VARCHAR(12)  NOT NULL,
    corp_name       TEXT         NOT NULL,
    disclosed_at    TIMESTAMP    NOT NULL,
    title           TEXT         NOT NULL,
    reason_title    TEXT,                             -- 제목 괄호 안 사유
    reason_body     TEXT,                             -- 제목에 사유가 없을 때 본문에서 추출
    source          TEXT         NOT NULL DEFAULT 'kind',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 거래소 시장조치: 관리종목·투자주의환기·거래정지(현재 목록), 투자주의·경고·위험(이력)
CREATE TABLE raw_market_actions (
    stock_code      VARCHAR(12)  NOT NULL,
    action_type     VARCHAR(20)  NOT NULL,            -- managed / hwangi / halt / attention / warning / risk / overheat
    designated_on   DATE         NOT NULL,            -- 목록형 메뉴에서 지정일이 없으면 스냅샷일 사용
    released_on     DATE,
    reason_raw      TEXT,
    snapshot_on     DATE,                             -- 현재 목록형 메뉴의 수집일
    source          TEXT         NOT NULL DEFAULT 'kind',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (stock_code, action_type, designated_on)
);

-- 상장폐지 목록·사유 (FinanceDataReader KRX-DELISTING)
CREATE TABLE raw_delisting (
    stock_code      VARCHAR(12)  NOT NULL,
    delisted_on     DATE         NOT NULL,
    corp_name       TEXT         NOT NULL,
    market          VARCHAR(10),
    security_type   VARCHAR(20),
    listed_on       DATE,
    reason_raw      TEXT,
    reason_code     VARCHAR(20),                      -- shared/ 사유 분류 매핑 결과
    source          TEXT         NOT NULL DEFAULT 'fdr',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (stock_code, delisted_on)
);

-- 일별 종목 시세
-- - 금융위 주식시세정보(source='fsc', 수정주가 아님)와 FinanceDataReader 수정주가(source='fdr')를 출처별로 보관
CREATE TABLE raw_prices (
    stock_code      VARCHAR(12)  NOT NULL,
    trade_date      DATE         NOT NULL,
    source          TEXT         NOT NULL,            -- fsc / fdr
    open            NUMERIC(14, 2),
    high            NUMERIC(14, 2),
    low             NUMERIC(14, 2),
    close           NUMERIC(14, 2) NOT NULL,
    volume          BIGINT,                           -- 0이면 거래정지일
    trading_value   BIGINT,
    market_cap      BIGINT,
    listed_shares   BIGINT,
    market          VARCHAR(10),
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (stock_code, trade_date, source)
);
CREATE INDEX idx_raw_prices_date ON raw_prices (trade_date);

-- 일별·월별 지표 시계열: KOSPI 지수, 금리, 경기 지표 등
CREATE TABLE raw_indicators (
    indicator_code  VARCHAR(40)  NOT NULL,            -- 예: KS11, KTB3Y, CALL
    obs_date        DATE         NOT NULL,
    value           NUMERIC(20, 6) NOT NULL,
    unit            VARCHAR(20),
    frequency       CHAR(1)      NOT NULL DEFAULT 'D', -- D 일 / M 월
    source          TEXT         NOT NULL,            -- ecos / fdr
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (indicator_code, obs_date)
);

-- 보도자료·소비자경보: 금융위, 금감원(API), 정책브리핑, 한국거래소
CREATE TABLE raw_press_releases (
    source          VARCHAR(20)  NOT NULL,            -- fsc / fss / fss_alert / korea_kr / krx
    source_key      VARCHAR(40)  NOT NULL,            -- 게시물 번호, contentId, nttId, newsId, noti_no
    title           TEXT         NOT NULL,
    published_at    DATE         NOT NULL,
    publisher       TEXT,                             -- 발행 기관·담당 부서
    body            TEXT,
    url             TEXT         NOT NULL,
    attachments     JSONB,                            -- [{"name": ..., "url": ...}]
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (source, source_key)
);

-- 빅카인즈 뉴스 (F-31): 과거 3년치 + 매주 1주치 엑셀 다운로드 파일 적재
-- - 본문은 빅카인즈가 제공하는 첫 200자만 보관. 기고자(기자 이름)는 적재하지 않음
-- - 네이버 뉴스 검색 결과는 이용약관상 저장하지 않으므로 이 테이블에 넣지 않음
CREATE TABLE raw_news (
    news_id         VARCHAR(40)  PRIMARY KEY,         -- 빅카인즈 뉴스 식별자 (문자열로 읽음)
    news_date       DATE         NOT NULL,            -- 일자
    press           TEXT         NOT NULL,            -- 언론사
    title           TEXT         NOT NULL,
    body_head       TEXT,                             -- 본문 첫 200자
    categories      TEXT[],                           -- 통합 분류1 ~ 3
    orgs            TEXT[],                           -- 기관 (쉼표 구분 → 배열), 종목 연결에 사용
    keywords        TEXT[],                           -- 키워드
    url             TEXT,
    excluded        VARCHAR(20),                      -- 분석제외 여부 (중복 / 예외 / 중복, 예외 / NULL)
    query           TEXT         NOT NULL,            -- 다운로드 검색어 (예: 코스피)
    source_file     TEXT         NOT NULL,            -- 원본 파일명 (NewsResult_YYYYMMDD-YYYYMMDD.xlsx)
    source          VARCHAR(20)  NOT NULL DEFAULT 'bigkinds',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_raw_news_date ON raw_news (news_date);
CREATE INDEX idx_raw_news_orgs ON raw_news USING gin (orgs);



-- =========================================================
-- 2. mart: 가공·산출
-- =========================================================

-- 종목 기준 정보 (식별자 매핑): 서비스 계층의 기준 키
CREATE TABLE corp_master (
    corp_code       CHAR(8)      PRIMARY KEY,
    stock_code      VARCHAR(12)  UNIQUE,
    corp_name       TEXT         NOT NULL,
    market          VARCHAR(10),
    sector_code     VARCHAR(10),
    sector_name     TEXT,
    is_financial    BOOLEAN      NOT NULL DEFAULT FALSE, -- 금융업·SPAC·리츠 등 (대장주 재무비율 비교에서 제외)
    listed_on       DATE,
    delisted_on     DATE,
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 뉴스 감성 분류 (F-31): 기사 1건당 긍정 / 중립 / 부정
CREATE TABLE mart_news_sentiment (
    news_id         VARCHAR(40)  NOT NULL REFERENCES raw_news (news_id),
    sentiment       VARCHAR(10)  NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    stock_codes     VARCHAR(12)[],                    -- "기관" 컬럼으로 연결된 종목코드
    main_stock_codes VARCHAR(12)[],                   -- 제목에도 종목명이 있는 종목코드 (주인공 기사)
    classifier      VARCHAR(50)  NOT NULL DEFAULT 'keyword_list', -- 키워드 단어 목록 방식 (AI 미사용)
    classifier_version VARCHAR(20) NOT NULL,          -- 단어 목록 버전 (shared/ 단어 목록 파일)
    classified_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (news_id, classifier_version)
);

-- 공포지수 (F-31), 매주 토요일 결산. 1장 도전 문항 정답 근거
-- - 시장 단위는 target_code = 'MARKET', 종목 단위는 종목코드
CREATE TABLE mart_fear_index (
    scope           VARCHAR(10)  NOT NULL CHECK (scope IN ('market', 'stock')),
    target_code     VARCHAR(12)  NOT NULL,
    base_date       DATE         NOT NULL,            -- 결산 기준일 (그 주 마지막 거래일)
    pos_count       INTEGER      NOT NULL,
    neu_count       INTEGER      NOT NULL,
    neg_count       INTEGER      NOT NULL,
    net_negative    REAL,                             -- (부정 - 긍정) / 전체, 건수 부족 시 NULL
    news_score      REAL,                             -- 시장 단위: 과거 분포 내 백분위 (0~100)
    fear_score      REAL,                             -- 시장 단위 최종 점수 (0~100, 높을수록 공포)
    change_vs_4w    REAL,                             -- 종목 단위: 직전 4주 평균 대비 순부정 비율 변화
    disc_pos_count  INTEGER,                          -- 종목 단위: 최근 4주 공시 분위기 건수
    disc_neu_count  INTEGER,
    disc_neg_count  INTEGER,
    status          VARCHAR(20)  NOT NULL,            -- ok / 뉴스 적음 / 갱신 지연
    threshold_version VARCHAR(20) NOT NULL,
    PRIMARY KEY (scope, target_code, base_date)
);

-- 업종 대장주 비교 (F-33), 매주 토요일 결산. 수료 후 관심 종목 비교 화면과 맞춤 문제 근거
CREATE TABLE mart_sector_leaders (
    base_date       DATE         NOT NULL,
    sector_code     VARCHAR(20)  NOT NULL,            -- 기업기본정보 업종 (분류 수준 확정 전)
    rank            SMALLINT     NOT NULL,            -- 업종 내 시가총액 순위
    stock_code      VARCHAR(12)  NOT NULL,
    market_cap      NUMERIC(20, 0) NOT NULL,
    return_1m       REAL,
    return_6m       REAL,
    PRIMARY KEY (base_date, sector_code, rank)
);

-- 공시 위험 유형 분류·요약 (F-06). 3장 도전 문항 정답 근거
CREATE TABLE mart_disclosure_labels (
    rcept_no        CHAR(14)     PRIMARY KEY REFERENCES raw_disclosures (rcept_no),
    risk_type       VARCHAR(20)  NOT NULL,            -- 자금조달 / 감사·회계 / 지배구조 / 영업·법적 / 해당 없음
    summary         TEXT,                             -- 3줄 쉬운 말 요약
    sentiment       VARCHAR(10)  CHECK (sentiment IN ('positive', 'neutral', 'negative')), -- 공시 분위기 (F-31)
    llm_model       VARCHAR(50)  NOT NULL,
    prompt_version  VARCHAR(20)  NOT NULL,
    classified_at   TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 주가 급변일과 원인 후보 공시 (F-36, 3장 "원인 공시 고르기" 문항)
-- - 급변일: 일 수익률 절댓값이 120거래일 일 변동성의 3배 이상. 시장 전체 급변일·분할·병합일 제외
CREATE TABLE mart_price_jumps (
    stock_code      VARCHAR(12)  NOT NULL,
    jump_date       DATE         NOT NULL,
    daily_return    NUMERIC(8, 5) NOT NULL,
    vol_120         NUMERIC(8, 5) NOT NULL,
    cause_rcept_no  CHAR(14)     REFERENCES raw_disclosures (rcept_no), -- 원인 후보 위험 공시가 1건일 때만
    candidate_count SMALLINT     NOT NULL,            -- 급변일 당일·전 거래일 위험 공시 건수
    usable          BOOLEAN      NOT NULL,            -- 문항 사례로 사용 가능 여부 (후보 1건, 제외 조건 미해당)
    rule_version    VARCHAR(20)  NOT NULL,
    PRIMARY KEY (stock_code, jump_date, rule_version)
);


-- =========================================================
-- 3. 학습 콘텐츠
-- =========================================================

-- 용어 사전 (F-27): 툴팁 풀이와 레슨에서 배우는 단어를 함께 관리
CREATE TABLE glossary (
    term            TEXT         PRIMARY KEY,
    explanation     TEXT         NOT NULL,            -- 쉬운 풀이
    card            JSONB,                            -- 단어 카드 예시 (그림·차트·공시 예시, 관련 단어). 레슨 단어만
    category        VARCHAR(20),                      -- docs/quiz.md 출제 분류: 주식·시장 / 금융·경제 / 기업·공시. 레슨 단어만
    subcategory     VARCHAR(30),                      -- 하위 분류 (예: 매매·거래제도, 금리·통화정책, 자본 변동)
    frequency       INTEGER,                          -- DB 자료(뉴스·공시·보도자료) 출현 빈도. 챕터 안 출제 순서 기준
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 챕터 (F-34): 1 주식 / 2 금융 / 3 공시. 2장은 단어 테스트만 (도전 문항 없음)
CREATE TABLE learn_chapters (
    chapter_no      SMALLINT     PRIMARY KEY,
    title           TEXT         NOT NULL,
    required_for_completion BOOLEAN NOT NULL          -- 수료 조건 포함 여부 (현재 1~3장 모두 TRUE)
);

-- 레슨 (F-34): 레슨 1개 = 단어 5개. 하루 오늘의 레슨 1개 + 추가 학습 최대 4회(1회 = 다음 레슨 1개)
-- - 챕터의 레슨을 모두 완료하면 다음 챕터와 그 챕터의 도전 문항 유형이 열림
CREATE TABLE learn_lessons (
    lesson_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    seq             SMALLINT     NOT NULL,            -- 챕터 안 순서
    title           TEXT         NOT NULL,
    drafted_by      VARCHAR(50)  NOT NULL,            -- team 또는 LLM 모델명
    reviewed        BOOLEAN      NOT NULL DEFAULT FALSE,
    reviewed_by     VARCHAR(30),
    reviewed_at     TIMESTAMPTZ,
    UNIQUE (chapter_no, seq)
);

-- 레슨의 단어 5개 (F-34): 카드 표시 순서
CREATE TABLE learn_lesson_words (
    lesson_id       BIGINT       NOT NULL REFERENCES learn_lessons (lesson_id) ON DELETE CASCADE,
    word_no         SMALLINT     NOT NULL CHECK (word_no BETWEEN 1 AND 5),
    term            TEXT         NOT NULL UNIQUE REFERENCES glossary (term), -- 한 단어는 한 레슨에서만 배움
    PRIMARY KEY (lesson_id, word_no)
);

-- 도전 자료 세트 (F-44, docs/quiz.md 도전 탭): 실제 뉴스·공시 문단 1개 + 문항 3~5개
CREATE TABLE learn_challenge_sets (
    set_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    passage         TEXT         NOT NULL,            -- 자료 문단 (화면 상단 고정)
    source_type     VARCHAR(20)  NOT NULL,            -- news / disclosure / press
    source_url      TEXT         NOT NULL,            -- 원문 출처 링크
    reviewed        BOOLEAN      NOT NULL DEFAULT FALSE,
    reviewed_by     VARCHAR(30),
    reviewed_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 문항 (F-34 단어 문항, F-36·F-44 도전 문항, F-40 맞춤 문제): 검수 완료 문항만 출제, 작성 기준은 docs/quiz.md
-- - 단어 문항: 단어마다 3개 이상(실제 자료 용례 또는 예문 1개 = 문항 1개). 단어를 먼저 고른 뒤 연결된 문항 1개를 무작위 출제
-- - 틀린 단어 문항은 같은 문항 그대로 다시 출제 (user_words.retry_question_id)
-- - 도전 문항: 자료 세트 문항(set_id) 또는 파이프라인 자동 생성 실데이터 문항, 챕터 완료 후 열림
CREATE TABLE learn_questions (
    question_id     BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purpose         VARCHAR(10)  NOT NULL CHECK (purpose IN ('word', 'challenge', 'custom')), -- 단어 문제 / 도전 / 맞춤 문제
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    term            TEXT         REFERENCES glossary (term), -- 단어 문항의 연결 단어 (purpose = 'word'만)
    set_id          BIGINT       REFERENCES learn_challenge_sets (set_id) ON DELETE CASCADE, -- 도전 자료 세트 문항만
    set_seq         SMALLINT,                         -- 자료 세트 안 문항 순서 (1~5)
    stage           VARCHAR(10),                      -- 인식 / 적용 / 해석 단계
    prereq_terms    TEXT[],                           -- 도전 문항의 선수 용어
    source_url      TEXT,                             -- 실제 자료 용례의 출처 링크 (예문이면 NULL)
    qtype           VARCHAR(30)  NOT NULL,            -- 단어: meaning / blank, 도전: passage / vol_pick / fear_band / jump_cause / risk_type 등
    prompt          TEXT         NOT NULL,
    materials       JSONB,                            -- 제시 자료 (차트 기간·종목, 주간 키워드, 공시 제목 등)
    choices         JSONB,                            -- 보기
    answer          TEXT         NOT NULL,
    explanation     TEXT         NOT NULL,
    evidence        JSONB,                            -- 정답 근거 데이터 (공포지수 값·기준일, 공시 접수번호, 수익률 차이 등)
    case_key        VARCHAR(80),                      -- 같은 사례 재출제 간격 관리용 (예: fear:2024-08-09)
    stock_code      VARCHAR(12),                      -- 맞춤 문제 대상 종목
    generator       VARCHAR(50)  NOT NULL,            -- team / 생성 템플릿 이름 / LLM 모델명
    rule_version    VARCHAR(20),                      -- 자동 생성 규칙 버전
    auto_check      JSONB,                            -- 자동 검사 결과 (정답 유일성, 보기 간 차이, 정답 노출)
    reviewed        BOOLEAN      NOT NULL DEFAULT FALSE,
    reviewed_by     VARCHAR(30),
    reviewed_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_learn_questions_pick ON learn_questions (purpose, chapter_no, reviewed);
CREATE INDEX idx_learn_questions_term ON learn_questions (term) WHERE purpose = 'word';
CREATE INDEX idx_learn_questions_stock ON learn_questions (stock_code) WHERE purpose = 'custom';

-- 수료 보상 지급 종목 목록 (F-39): 기준으로 정한 목록에서 사용자가 선택
CREATE TABLE reward_stock_options (
    stock_code      VARCHAR(12)  PRIMARY KEY,
    selection_rule  TEXT         NOT NULL,            -- 예: 업종별 시가총액 1위 (기준일)
    active          BOOLEAN      NOT NULL DEFAULT TRUE
);

-- 냥이 꾸미기 스토어 아이템 (F-45): shared/store_items.json을 backend 시작 시 동기화
-- - 그림(SVG)은 화면에서 JSON을 직접 사용하므로 DB에는 이름·슬롯·가격만 저장
-- - 카탈로그에서 빠진 아이템은 is_active = FALSE (보유자는 계속 착용 가능)
CREATE TABLE store_items (
    item_id         VARCHAR(40)  PRIMARY KEY,
    slot            VARCHAR(20)  NOT NULL,            -- background / outfit / neck / eyewear / hat / handheld
    name            VARCHAR(40)  NOT NULL,
    description     TEXT         NOT NULL DEFAULT '',
    price           INTEGER      NOT NULL CHECK (price > 0),
    sort_order      INTEGER      NOT NULL DEFAULT 0,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE
);

-- =========================================================
-- 4. 사용자·세션
-- =========================================================

-- 로그인 사용자 (닉네임 + 비밀번호 해시, 이메일·실명 미수집)
CREATE TABLE users (
    user_id         BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nickname        VARCHAR(30)  NOT NULL UNIQUE,
    password_hash   TEXT         NOT NULL,            -- Argon2id
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 관심 종목 (F-02): 수량·금액은 받지 않음. 수료 후 맞춤 문제(F-40)와 업종 대장주 비교(F-33) 대상
CREATE TABLE user_watchlist (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    stock_code      VARCHAR(12)  NOT NULL,
    added_on        DATE         NOT NULL,
    PRIMARY KEY (user_id, stock_code)
);

-- 서버 세션 (체험 모드 데이터, 챗봇 대화 맥락, 로그인 상태)
-- - 쿠키에는 무작위 토큰만 전달하고, DB에는 토큰의 해시를 저장
CREATE TABLE sessions (
    session_id      CHAR(64)     PRIMARY KEY,         -- 토큰의 SHA-256 해시
    user_id         BIGINT       REFERENCES users (user_id) ON DELETE CASCADE, -- 체험 모드는 NULL
    data            JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_seen_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ  NOT NULL
);
CREATE INDEX idx_sessions_expires ON sessions (expires_at);  -- 만료 세션 정리용

-- 학습 보상 요약 (F-38, F-39): 로그인 사용자만 저장
CREATE TABLE user_learning (
    user_id         BIGINT       PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    xp              INTEGER      NOT NULL DEFAULT 0,  -- 경험치
    level           SMALLINT     NOT NULL DEFAULT 1,
    streak_weeks    INTEGER      NOT NULL DEFAULT 0,  -- 연속 달성 주 (월~일 한 주에 오늘의 레슨 5일 이상이면 달성)
    last_achieved_week DATE,                          -- 마지막으로 목표를 달성한 주의 월요일
    badges          JSONB        NOT NULL DEFAULT '[]', -- [{"code": ..., "earned_on": ...}]
    completed_on    DATE,                             -- 수료일 (1~3장 레슨 모두 완료)
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 레슨 진행·완료 기록 (F-34): 오늘의 레슨·추가 학습 횟수 판단에 사용
-- - 시작할 때 테스트 5문제를 정해 고정 (user_words의 출제 순서 규칙 적용)
-- - 오늘 추가 학습 횟수 = learned_on이 오늘이고 session_kind = 'extra'인 행 수 (최대 4)
-- - 다시 보기는 기록하지 않음
CREATE TABLE user_lesson_progress (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    lesson_id       BIGINT       NOT NULL REFERENCES learn_lessons (lesson_id) ON DELETE CASCADE,
    session_kind    VARCHAR(10)  NOT NULL CHECK (session_kind IN ('today', 'extra')), -- 오늘의 레슨 / 추가 학습
    learned_on      DATE         NOT NULL,            -- 시작일 (한국 시간 자정 기준)
    question_ids    BIGINT[]     NOT NULL CHECK (cardinality(question_ids) <= 5), -- 출제한 테스트 문항 (다시 나온 단어 포함, 고정 5문제)
    completed_at    TIMESTAMPTZ,                      -- 진행 중이면 NULL
    PRIMARY KEY (user_id, lesson_id)
);
CREATE INDEX idx_user_lesson_progress_day ON user_lesson_progress (user_id, learned_on);

-- 수료 보상 모의 계좌 (F-39): 지급 종목 수익률만 표시, 추가 매매 없음
CREATE TABLE user_mock_holdings (
    user_id         BIGINT       PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    stock_code      VARCHAR(12)  NOT NULL REFERENCES reward_stock_options (stock_code),
    granted_on      DATE         NOT NULL,
    grant_amount    NUMERIC(14, 0) NOT NULL,          -- 가상 지급 금액 (원)
    grant_price     NUMERIC(14, 2) NOT NULL,          -- 지급일 종가
    shares          NUMERIC(18, 6) NOT NULL           -- 소수 단위 수량 = 지급 금액 / 지급일 종가
);

-- 단어별 학습 상태 (F-37, F-43 단어장): 단어 카드를 본 모든 단어
-- - 테스트 5문제 출제 순서: ① status = 'retry'이고 last_wrong_on < 오늘 (last_wrong_on 오래된 순)
--   ② status = 'untested' (learned_on, 레슨 순서, word_no 순)
-- - 오늘 틀린 단어는 다음 날부터 틀린 문항 그대로(retry_question_id) 출제, 맞히면 status = 'correct'로 바뀌고 더 출제하지 않음
CREATE TABLE user_words (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    term            TEXT         NOT NULL REFERENCES glossary (term),
    learned_on      DATE         NOT NULL,            -- 단어 카드를 본 날
    status          VARCHAR(10)  NOT NULL DEFAULT 'untested' CHECK (status IN ('untested', 'retry', 'correct')), -- 테스트 전 / 다시 나올 예정 / 맞힘
    correct_count   SMALLINT     NOT NULL DEFAULT 0,
    wrong_count     SMALLINT     NOT NULL DEFAULT 0,
    last_answered_on DATE,
    last_wrong_on   DATE,
    retry_question_id BIGINT     REFERENCES learn_questions (question_id), -- 다시 낼 문항 (틀린 문항 그대로)
    PRIMARY KEY (user_id, term)
);
CREATE INDEX idx_user_words_queue ON user_words (user_id, status, last_wrong_on);

-- 도전 풀이 기록 (F-44, F-40): 유형별 푼 문항 수·정답률, 같은 사례 재출제 간격 판단
CREATE TABLE user_challenge_attempts (
    attempt_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    answer          TEXT         NOT NULL,
    correct         BOOLEAN      NOT NULL,
    answered_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_challenge_attempts_user ON user_challenge_attempts (user_id, answered_at DESC);

-- 사용자별 일일 LLM 요청 수 (LLM_DAILY_REQUEST_LIMIT)
CREATE TABLE llm_usage (
    usage_key       VARCHAR(80)  NOT NULL,            -- user:<user_id> 또는 ip:<주소>
    usage_date      DATE         NOT NULL,
    request_count   INTEGER      NOT NULL DEFAULT 0,
    PRIMARY KEY (usage_key, usage_date)
);

-- 코인 지갑 (F-46, F-47): 학습 보상 코인(free)과 충전 코인(paid)을 나눠 보관
-- - 구매 시 free를 먼저 쓰고 부족분을 paid에서 차감. 환불 대상은 쓰지 않은 paid만
-- - 잔액 변경은 coin_ledger 기록과 같은 트랜잭션에서 수행, 행 잠금(FOR UPDATE)으로 음수 잔액 방지
CREATE TABLE user_wallets (
    user_id         BIGINT       PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    free_coins      INTEGER      NOT NULL DEFAULT 0 CHECK (free_coins >= 0),
    paid_coins      INTEGER      NOT NULL DEFAULT 0 CHECK (paid_coins >= 0),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 코인 거래 원장: 적립 +, 사용 -. 같은 사유·참조·코인 종류는 한 번만 기록 (중복 지급 방지)
-- - reason: lesson_complete / word_correct / chapter_complete / streak_7 / course_complete / item_purchase / coin_charge
-- - ref_key 예: lesson:12, item:hat_crown, ord_<주문 ID>
CREATE TABLE coin_ledger (
    ledger_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    coin_type       VARCHAR(10)  NOT NULL CHECK (coin_type IN ('free', 'paid')),
    amount          INTEGER      NOT NULL,
    reason          VARCHAR(30)  NOT NULL,
    ref_key         VARCHAR(80)  NOT NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (user_id, reason, ref_key, coin_type)
);
CREATE INDEX idx_coin_ledger_user ON coin_ledger (user_id, created_at DESC);

-- 보유 아이템 (F-45): 같은 아이템은 한 번만 구매
CREATE TABLE user_items (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    item_id         VARCHAR(40)  NOT NULL REFERENCES store_items (item_id),
    acquired_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, item_id)
);

-- 착용 상태 (F-45): 슬롯마다 아이템 1개. 보유한 아이템만 착용 (backend에서 확인)
CREATE TABLE user_equipped (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    slot            VARCHAR(20)  NOT NULL,
    item_id         VARCHAR(40)  NOT NULL REFERENCES store_items (item_id),
    PRIMARY KEY (user_id, slot)
);

-- 코인 충전 주문 (F-47): 주문 시점의 코인 수·금액을 보관하고, 결제 승인 후 paid
-- - 결제 금액은 클라이언트 값이 아닌 이 행의 amount_krw로 결제 대행사에 승인 요청
CREATE TABLE coin_orders (
    order_id        VARCHAR(40)  PRIMARY KEY,         -- ord_<UUID>
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    package_id      VARCHAR(30)  NOT NULL,
    coins           INTEGER      NOT NULL CHECK (coins > 0),
    amount_krw      INTEGER      NOT NULL CHECK (amount_krw > 0),
    status          VARCHAR(10)  NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'paid', 'failed', 'canceled')),
    provider        VARCHAR(20)  NOT NULL,            -- mock (개발용) / 실제 결제 대행사 이름
    provider_payment_key VARCHAR(200) UNIQUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    paid_at         TIMESTAMPTZ
);
CREATE INDEX idx_coin_orders_user ON coin_orders (user_id, created_at DESC);


-- =========================================================
-- 5. 벡터 (pgvector, 임베딩 1536차원)
-- =========================================================

-- 학습 자료·공시·보도자료 청크 (F-13)
CREATE TABLE public_docs (
    doc_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_type     VARCHAR(20)  NOT NULL CHECK (source_type IN ('lesson', 'disclosure', 'press')),
    source_key      VARCHAR(60)  NOT NULL,            -- 레슨 ID·용어, 공시 접수번호 또는 "<source>:<source_key>"
    chunk_index     INTEGER      NOT NULL,
    content         TEXT         NOT NULL,
    embedding       vector(1536) NOT NULL,
    chapter_no      SMALLINT,                         -- 학습 자료의 챕터
    corp_code       CHAR(8),                          -- 보도자료는 종목 직접 언급 시에만
    published_at    DATE         NOT NULL,
    title           TEXT         NOT NULL,
    url             TEXT         NOT NULL,
    publisher       TEXT,
    metadata        JSONB,                            -- 업종·시장·키워드 등
    embed_model     VARCHAR(50)  NOT NULL,
    UNIQUE (source_type, source_key, chunk_index)
);
CREATE INDEX idx_public_docs_embedding ON public_docs USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_public_docs_filter ON public_docs (source_type, chapter_no, corp_code, published_at);
