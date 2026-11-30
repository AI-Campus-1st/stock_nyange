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
    is_financial    BOOLEAN      NOT NULL DEFAULT FALSE, -- 금융업·SPAC·리츠 등 재무 위험 평가 제외
    listed_on       DATE,
    delisted_on     DATE,
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 재무 위험 라벨: 기준일 t 이후 창(12·15개월) 안의 부실 이벤트
CREATE TABLE mart_labels (
    corp_code       CHAR(8)      NOT NULL REFERENCES corp_master (corp_code),
    base_date       DATE         NOT NULL,            -- 매년 4월 1일
    window_months   SMALLINT     NOT NULL,            -- 12 / 15
    label           SMALLINT,                         -- 1 양성 / 0 음성 / NULL 학습 제외
    event_type      VARCHAR(30),                      -- 재무 관리종목 / 재무 상장폐지 / 감사의견 비적정
    event_date      DATE,
    exclude_reason  TEXT,                             -- 이미 관리종목, 금융업, 비재무 폐지 등
    label_version   VARCHAR(20)  NOT NULL,
    PRIMARY KEY (corp_code, base_date, window_months, label_version)
);

-- 재무 위험 모델 변수 (변수 확정 전이라 JSONB로 보관)
CREATE TABLE mart_features (
    corp_code       CHAR(8)      NOT NULL REFERENCES corp_master (corp_code),
    base_date       DATE         NOT NULL,
    feature_version VARCHAR(20)  NOT NULL,
    features        JSONB        NOT NULL,
    PRIMARY KEY (corp_code, base_date, feature_version)
);

-- 재무 위험 등급 (F-04, F-05)
CREATE TABLE mart_fin_risk (
    corp_code       CHAR(8)      NOT NULL REFERENCES corp_master (corp_code),
    base_date       DATE         NOT NULL,
    model_version   VARCHAR(20)  NOT NULL,
    raw_prob        REAL,
    calibrated_prob REAL,
    grade           VARCHAR(20)  NOT NULL,            -- 양호 / 관찰 / 주의 / 경고 / 경고(확정 사유) / 평가 제외 / 데이터 부족
    override_reason TEXT,                             -- 규칙 덮어쓰기 사유
    top_factors     JSONB,                            -- SHAP 상위 요인
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (corp_code, base_date, model_version)
);

-- 주가 변동 위험 지표·등급 (F-28), 최근 6개월 기준
CREATE TABLE mart_market_risk (
    stock_code        VARCHAR(12)  NOT NULL,
    base_date         DATE         NOT NULL,          -- 주간 결산 기준일
    vol_120           NUMERIC(8, 5),                  -- 120거래일 일별 수익률 표준편차
    downside_vol      NUMERIC(8, 5),
    mdd               NUMERIC(8, 5),
    beta              NUMERIC(8, 4),
    avg_trading_value BIGINT,
    market_action     VARCHAR(20),
    grade             VARCHAR(10)  NOT NULL,          -- 매우 낮음 ~ 매우 높음
    threshold_version VARCHAR(20)  NOT NULL,
    PRIMARY KEY (stock_code, base_date)
);

-- 뉴스 감성 분류 (F-31): 기사 1건당 긍정 / 중립 / 부정
CREATE TABLE mart_news_sentiment (
    news_id         VARCHAR(40)  NOT NULL REFERENCES raw_news (news_id),
    sentiment       VARCHAR(10)  NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    stock_codes     VARCHAR(12)[],                    -- "기관" 컬럼으로 연결된 종목코드
    main_stock_codes VARCHAR(12)[],                   -- 제목에도 종목명이 있는 종목코드 (주인공 기사)
    classifier      VARCHAR(50)  NOT NULL,            -- 단어 목록, LLM 모델명 또는 분류 모델명
    classifier_version VARCHAR(20) NOT NULL,          -- 단어 목록·프롬프트·모델 버전
    classified_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (news_id, classifier_version)
);

-- 공포지수 (F-31), 매주 토요일 결산. 2장 심화학습 문항 정답 근거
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

-- 업종 대장주 비교 (F-33), 매주 토요일 결산. 4장 심화학습 문항 정답 근거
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

-- 공시 위험 유형 분류·요약 (F-06). 3장 심화학습 문항 정답 근거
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
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 챕터 (F-34): 1 주식 기초 / 2 경제 뉴스와 시장 심리 / 3 공시 읽기 / 4 업종 비교 / 5 심화 재무제표
CREATE TABLE learn_chapters (
    chapter_no      SMALLINT     PRIMARY KEY,
    title           TEXT         NOT NULL,
    required_for_completion BOOLEAN NOT NULL          -- 수료 조건 포함 여부 (심화는 FALSE)
);

-- 레슨 (F-34): 레슨 1개 = 단어 5개. 하루 오늘의 레슨 1개 + 추가 학습 최대 4회(1회 = 다음 레슨 1개)
-- - 챕터의 레슨을 모두 완료하면 다음 챕터와 그 챕터의 심화학습 문항 유형이 열림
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

-- 문항 (F-34 단어 문제, F-36·F-44 심화학습 문항, F-40 맞춤 문제): 검수 완료 문항만 출제
-- - 단어 문제: 단어마다 2개 이상 작성, 같은 단어가 다시 나오면 앞에서 내지 않은 문제를 먼저 출제
-- - 심화학습 문항: 파이프라인 자동 생성 + 사람 검수, 챕터 완료 후 유형별로 열림
CREATE TABLE learn_questions (
    question_id     BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purpose         VARCHAR(10)  NOT NULL CHECK (purpose IN ('word', 'deep', 'custom')), -- 단어 문제 / 심화학습 / 맞춤 문제
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    term            TEXT         REFERENCES glossary (term), -- 단어 문제의 연결 단어 (purpose = 'word'만)
    qtype           VARCHAR(30)  NOT NULL,            -- 단어: meaning / example / ox / blank, 심화: fear_band / jump_cause / sector_move / distress_pick 등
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

-- 보유·관심 종목 (입력 시점별, F-02)
CREATE TABLE user_portfolios (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    entered_on      DATE         NOT NULL,
    stock_code      VARCHAR(12)  NOT NULL,
    holding_type    VARCHAR(10)  NOT NULL CHECK (holding_type IN ('holding', 'watch')), -- 보유 / 관심
    quantity        NUMERIC(18, 4),                   -- 관심 종목은 NULL
    weight          NUMERIC(7, 4),                    -- 비중(%). 관심 종목만 있으면 평가 시 같은 비중 적용
    PRIMARY KEY (user_id, entered_on, stock_code)
);

-- 종합평가 리포트 (F-11, F-12)
CREATE TABLE user_reports (
    report_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    evaluated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    base_date       DATE         NOT NULL,            -- 평가에 쓴 데이터 기준일
    metrics         JSONB        NOT NULL,            -- 포트폴리오 지표
    body            TEXT         NOT NULL,            -- LLM 생성 문장
    verification    JSONB                             -- 수치 일치·금칙어 검사 결과
);
CREATE INDEX idx_user_reports_user ON user_reports (user_id, evaluated_at DESC);

-- 포트폴리오 자가 평가와 비교 결과 (F-41, F-42): 서비스 평가(user_reports)와 1:1
CREATE TABLE user_self_assessments (
    report_id       BIGINT       PRIMARY KEY REFERENCES user_reports (report_id) ON DELETE CASCADE,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    answers         JSONB        NOT NULL,            -- 항목별 선택 단계·근거 한 줄
    comparison      JSONB        NOT NULL,            -- 항목별 서비스 단계, 일치·차이, 복습 레슨
    match_count     SMALLINT     NOT NULL,            -- 일치 항목 수 (5개 중)
    threshold_version VARCHAR(20) NOT NULL,           -- 서비스 평가 단계 구간 기준 버전
    submitted_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_self_assessments_user ON user_self_assessments (user_id, submitted_at DESC);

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
    streak_days     INTEGER      NOT NULL DEFAULT 0,  -- 연속 학습일 (규칙 확정 전)
    last_learned_on DATE,
    badges          JSONB        NOT NULL DEFAULT '[]', -- [{"code": ..., "earned_on": ...}]
    completed_on    DATE,                             -- 수료일 (1~4장 레슨 모두 완료)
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
-- - 오늘 틀린 단어는 다음 날부터 출제, 맞히면 status = 'correct'로 바뀌고 더 출제하지 않음
CREATE TABLE user_words (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    term            TEXT         NOT NULL REFERENCES glossary (term),
    learned_on      DATE         NOT NULL,            -- 단어 카드를 본 날
    status          VARCHAR(10)  NOT NULL DEFAULT 'untested' CHECK (status IN ('untested', 'retry', 'correct')), -- 테스트 전 / 다시 나올 예정 / 맞힘
    correct_count   SMALLINT     NOT NULL DEFAULT 0,
    wrong_count     SMALLINT     NOT NULL DEFAULT 0,
    last_answered_on DATE,
    last_wrong_on   DATE,
    asked_question_ids BIGINT[]  NOT NULL DEFAULT '{}', -- 이미 낸 문제 (다시 나올 때 다른 문제 우선)
    PRIMARY KEY (user_id, term)
);
CREATE INDEX idx_user_words_queue ON user_words (user_id, status, last_wrong_on);

-- 심화학습 풀이 기록 (F-44, F-40): 유형별 푼 문항 수·정답률, 같은 사례 재출제 간격 판단
CREATE TABLE user_deep_attempts (
    attempt_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    answer          TEXT         NOT NULL,
    correct         BOOLEAN      NOT NULL,
    answered_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_deep_attempts_user ON user_deep_attempts (user_id, answered_at DESC);

-- 사용자별 일일 LLM 요청 수 (LLM_DAILY_REQUEST_LIMIT)
CREATE TABLE llm_usage (
    usage_key       VARCHAR(80)  NOT NULL,            -- user:<user_id> 또는 ip:<주소>
    usage_date      DATE         NOT NULL,
    request_count   INTEGER      NOT NULL DEFAULT 0,
    PRIMARY KEY (usage_key, usage_date)
);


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

-- 내 평가 리포트 청크 (F-13, F-17): user_id 필터 강제
CREATE TABLE user_docs (
    doc_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    report_id       BIGINT       NOT NULL REFERENCES user_reports (report_id) ON DELETE CASCADE,
    chunk_index     INTEGER      NOT NULL,
    content         TEXT         NOT NULL,
    embedding       vector(1536) NOT NULL,
    generated_by    VARCHAR(50)  NOT NULL,            -- 리포트를 생성한 LLM
    base_date       DATE         NOT NULL,
    embed_model     VARCHAR(50)  NOT NULL,
    UNIQUE (report_id, chunk_index)
);
CREATE INDEX idx_user_docs_user ON user_docs (user_id);
CREATE INDEX idx_user_docs_embedding ON user_docs USING hnsw (embedding vector_cosine_ops);
