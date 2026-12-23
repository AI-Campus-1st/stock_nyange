-- 스톡냥이 (Stock_NyangE) DB 스키마 (설계 기준 초안)
-- - 대상: PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`)
-- - 근거: docs/tech_spec.md 7-2 저장 구조, docs/data_spec.md
-- - 실제 테이블 생성·변경은 Alembic 마이그레이션으로 관리하고, 이 파일은 설계 기준 문서로 유지
-- - 계층: raw(원본) → mart(가공·산출) → 학습 콘텐츠 → 사용자·세션 → 벡터 → 커뮤니티(심화)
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
-- - 같은 재무제표 안에서 ord(표시 순서)가 반복되므로 응답 안의 순서(row_no)를 키로 사용
-- - 금액은 주당 지표 등 소수 값이 있어 소수 4자리까지 저장. 빈 값·'-'는 NULL
CREATE TABLE raw_financials (
    corp_code        CHAR(8)      NOT NULL,
    bsns_year        SMALLINT     NOT NULL,
    reprt_code       CHAR(5)      NOT NULL,           -- 11011 사업보고서, 11012 반기보고서 등
    fs_div           VARCHAR(3)   NOT NULL,           -- CFS 연결 / OFS 별도
    sj_div           VARCHAR(5)   NOT NULL,           -- BS 재무상태표, IS 손익계산서, CIS, CF, SCE
    row_no           INTEGER      NOT NULL,           -- API 응답 list 안의 순서 (1부터)
    ord              INTEGER,                         -- 계정 표시 순서 (중복 가능)
    account_id       TEXT,
    account_nm       TEXT         NOT NULL,
    account_detail   TEXT,
    thstrm_amount    NUMERIC(24, 4),                  -- 당기
    frmtrm_amount    NUMERIC(24, 4),                  -- 전기
    bfefrmtrm_amount NUMERIC(24, 4),                  -- 전전기
    currency         VARCHAR(5),
    rcept_no         CHAR(14)     NOT NULL,           -- 앞 8자리가 제출일
    source           TEXT         NOT NULL DEFAULT 'dart',
    collected_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (corp_code, bsns_year, reprt_code, fs_div, sj_div, row_no)
);

-- DART 회계감사인·감사의견 (accnutAdtorNmNdAdtOpinion)
-- - 응답 행을 모두 저장. 보고서 1건에 당기 행이 없거나(기수 표기 없음) 연결·별도로 나뉘어 2행 이상인 경우가 있음
-- - 당기 의견은 term = '당기'인 행으로 조회
CREATE TABLE raw_audit_opinions (
    corp_code       CHAR(8)      NOT NULL,
    bsns_year       SMALLINT     NOT NULL,            -- 요청한 사업연도 (응답의 "제00기(당기)" 대신)
    reprt_code      CHAR(5)      NOT NULL,
    row_no          SMALLINT     NOT NULL,            -- API 응답 list 안의 순서 (1부터)
    term_raw        TEXT,                             -- 응답의 기수 표기 원문 ("제56기(당기)")
    term            VARCHAR(5),                       -- 당기 / 전기 / 전전기, 표기가 없으면 NULL
    auditor         TEXT,
    opinion_raw     TEXT,                             -- 원문 표기 ("적정", "적 정", "의견거절" 등)
    opinion_group   VARCHAR(10),                      -- 적정 / 한정 / 부적정 / 의견거절 / 확인 불가 (공백 제거 후 단어 기준 분류)
    emphasis        TEXT,                             -- 강조사항 (emphs_matter)
    key_audit_matters TEXT,                           -- 핵심감사사항 (core_adt_matter)
    special_matters TEXT,                             -- 특기사항 (adt_reprt_spcmnt_matter)
    settlement_date DATE,                             -- 결산일 (stlm_dt)
    rcept_no        CHAR(14),
    source          TEXT         NOT NULL DEFAULT 'dart',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (corp_code, bsns_year, reprt_code, row_no)
);

-- DART 공시 목록·원문 (list.json, document.xml)
-- - 원문은 대상 공시(주요사항, 거래소 위험 공시)만 ZIP으로 받아 파일로 보관하고, body는 텍스트 추출 단계에서 채움
CREATE TABLE raw_disclosures (
    rcept_no        CHAR(14)     PRIMARY KEY,
    corp_code       CHAR(8)      NOT NULL,
    corp_name       TEXT         NOT NULL,            -- 공시 당시 응답의 회사명
    corp_cls        CHAR(1),                          -- 조회 시점 시장 구분 Y 유가 / K 코스닥 / N 코넥스 / E 기타(상장폐지 포함)
    stock_code      VARCHAR(12),
    report_nm       TEXT         NOT NULL,
    rcept_dt        DATE         NOT NULL,
    rcept_time      TIME,                             -- KIND 접수 시각 (분 단위, 급변일 구간 공시만. kind_disclosure_times.py)
    pblntf_ty       CHAR(1),                          -- 조회한 공시 유형 (A 정기, B 주요사항, I 거래소 등)
    flr_nm          TEXT,                             -- 공시 제출인
    rm              TEXT,                             -- 비고 (유: 유가증권 소관, 코: 코스닥 소관, 정: 정정 등)
    doc_status      VARCHAR(10),                      -- 원문 수집 상태: saved / API status 코드 / NULL(대상 아님)
    doc_path        TEXT,                             -- 원문 ZIP 경로 (data/raw/dart/disclosures/documents/YYYY/<rcept_no>.zip)
    body            TEXT,                             -- 원문 텍스트 (추출 후 채움)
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
-- - 한국거래소 일별 시세(source='krx', 2020-01-02부터 일 갱신. 2026-12-02까지 KRX Open API, 이후 공공데이터포털 금융위원회_주식시세정보)와
--   pykrx 수정주가(source='pykrx')를 출처별로 보관
--   (금융위 주식시세정보 source='fsc'는 KRX로 통일하며 삭제). krx는 수정주가 아님, 거래정지일은 시가·고가·저가·거래량 0
CREATE TABLE raw_prices (
    stock_code      VARCHAR(12)  NOT NULL,
    trade_date      DATE         NOT NULL,
    source          TEXT         NOT NULL,            -- krx / pykrx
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
    source          TEXT         NOT NULL,            -- ecos / pykrx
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

-- 빅카인즈 뉴스: 과거 3년치 엑셀 다운로드 파일 1회 적재. 레슨 단어 선정(용어 출현 빈도)에 사용
-- - 본문은 빅카인즈가 제공하는 첫 200자만 보관. 기고자(기자 이름)는 적재하지 않음
CREATE TABLE raw_news (
    news_id         VARCHAR(40)  PRIMARY KEY,         -- 빅카인즈 뉴스 식별자 (문자열로 읽음)
    news_date       DATE         NOT NULL,            -- 일자
    press           TEXT         NOT NULL,            -- 언론사
    title           TEXT         NOT NULL,
    body_head       TEXT,                             -- 본문 첫 200자
    categories      TEXT[],                           -- 통합 분류1 ~ 3
    orgs            TEXT[],                           -- 기관 (쉼표 구분 → 배열)
    keywords        TEXT[],                           -- 키워드
    url             TEXT,
    excluded        VARCHAR(20),                      -- 분석제외 여부 (중복 / 예외 / 중복, 예외 / NULL)
    query           TEXT         NOT NULL,            -- 다운로드 검색어 (예: 코스피)
    source_file     TEXT         NOT NULL,            -- 원본 파일명 (NewsResult_YYYYMMDD-YYYYMMDD.xlsx)
    source          VARCHAR(20)  NOT NULL DEFAULT 'bigkinds',
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_raw_news_date ON raw_news (news_date);

-- 애널리스트 의견 (심화 F-54): 미래에셋증권 리서치 게시판 목록 제목에서 꺼낸 의견. 게시글 1건 = 1행
-- - 의견이 매핑된 글만 적재 (Not Rated·매핑에 없는 표현·해외 종목 제외). 목표주가 미저장
-- - 6개월 밖 의견도 지우지 않음. 표시 기간은 API에서 계산
CREATE TABLE raw_analyst_opinions (
    broker          VARCHAR(20)  NOT NULL,            -- 증권사 (미래에셋증권)
    post_id         VARCHAR(20)  NOT NULL,            -- 게시판 글 고유 번호
    published_at    DATE         NOT NULL,            -- 게시일 (= 발표일)
    title           TEXT         NOT NULL,            -- 목록의 굵은 제목 원문
    target_type     VARCHAR(10)  NOT NULL CONSTRAINT ck_raw_analyst_opinions_target CHECK (target_type IN ('stock', 'sector')),
    stock_code      VARCHAR(12),                      -- 종목일 때
    sector          TEXT,                             -- 업종일 때 (미래에셋증권 업종명 그대로)
    opinion_raw     TEXT         NOT NULL,            -- 원문 표현 (예: 매수, 비중확대)
    opinion         VARCHAR(10)  NOT NULL             -- 표시 단계
                    CONSTRAINT ck_raw_analyst_opinions_opinion CHECK (opinion IN ('바이', '홀드', '셀', '비중확대', '중립', '비중축소')),
    collected_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (broker, post_id),
    CONSTRAINT ck_raw_analyst_opinions_subject CHECK (
        (target_type = 'stock' AND stock_code IS NOT NULL) OR (target_type = 'sector' AND sector IS NOT NULL))
);
CREATE INDEX idx_raw_analyst_opinions_target ON raw_analyst_opinions (target_type, published_at DESC);

-- 애널리스트 업계 분석 LLM 요약본 (심화 F-54). 매일 배치로 하루 1행, 모든 사용자에게 같은 저장본 표시
CREATE TABLE mart_analyst_summaries (
    summary_date    DATE         PRIMARY KEY,          -- 요약일 (KST)
    summary         TEXT         NOT NULL,
    headline        VARCHAR(60),                       -- 한 줄 요약 (커뮤니티 [전체] 맨 위 카드). 생성 실패·규칙 위반이면 NULL
    sectors         JSONB        NOT NULL,             -- 요약본에 넣은 업종 목록
    source_start    DATE         NOT NULL,             -- 입력 의견 기간 시작 (요약일 - 1개월)
    llm_model       VARCHAR(50)  NOT NULL,
    prompt_version  VARCHAR(20)  NOT NULL,
    generated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);



-- =========================================================
-- 2. mart: 가공·산출
-- =========================================================

-- 오늘의 뉴스 카드 (F-57, F-58). 매일 배치가 LLM 웹 검색으로 생성, 같은 카드는 모든 사용자에게 같은 저장본 표시
-- - kind = 'market': 일반 시황 카드 (하루 1행, sector_name NULL)
-- - kind = 'sector': 업종별 카드 (그날 사용자의 선택 업종·개인화 업종인 KRICS 업종만)
-- - 헤드라인·요약·심화 내용은 LLM이 새로 쓴 문장
CREATE TABLE news_briefs (
    brief_id        BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brief_date      DATE         NOT NULL,            -- 카드 날짜 (생성일, KST)
    kind            VARCHAR(10)  NOT NULL CHECK (kind IN ('market', 'sector')),
    sector_name     TEXT,                             -- KRICS 중분류 (kind = 'sector'만)
    headline        VARCHAR(60)  NOT NULL,            -- 큰 제목 1줄
    summary         TEXT         NOT NULL,            -- 요약 3줄 이하 (줄바꿈 구분)
    body            TEXT         NOT NULL,            -- 줄글 심화 내용
    sources         JSONB        NOT NULL,            -- 웹 검색 출처 목록 (제목, URL, 발행처, 일자). 화면에 링크 목록으로 표시
    llm_model       VARCHAR(50)  NOT NULL,
    prompt_version  VARCHAR(20)  NOT NULL,
    generated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_news_briefs_sector CHECK ((kind = 'market') = (sector_name IS NULL)),
    UNIQUE NULLS NOT DISTINCT (brief_date, kind, sector_name)
);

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

-- 업종 대장주 비교 (F-33): sector_trend 단계가 매일 적재. 수료 보상 종목 목록(reward_options 단계)이 업종별 1위를 사용
-- - 관심 종목 비교 화면의 대장주는 이 표가 아니라 stock_sectors의 시가총액으로 조회할 때 계산 (내 종목 제외)
CREATE TABLE mart_sector_leaders (
    base_date       DATE         NOT NULL,
    market          VARCHAR(10)  NOT NULL,            -- KOSPI / KOSDAQ (업종 분류는 두 시장 공통, 대장주는 시장별로 따로 묶음)
    sector_name     TEXT         NOT NULL,            -- 한국거래소 KRICS 중분류명
    rank            SMALLINT     NOT NULL,            -- 업종 내 시가총액 순위 (보통주)
    stock_code      VARCHAR(12)  NOT NULL,
    market_cap      NUMERIC(20, 0) NOT NULL,
    return_1m       REAL,
    return_6m       REAL,
    PRIMARY KEY (base_date, market, sector_name, rank)
);

-- 종목 -> 업종 대응표 (F-33): 한국거래소 KRICS 중분류 기준. 관심 종목(F-02)의 업종을 찾을 때 사용
CREATE TABLE stock_sectors (
    base_date       DATE         NOT NULL,
    stock_code      VARCHAR(12)  NOT NULL,
    stock_name      TEXT         NOT NULL,
    market          VARCHAR(10)  NOT NULL,
    sector_name     TEXT         NOT NULL,
    market_cap      NUMERIC(20, 0),
    PRIMARY KEY (base_date, stock_code)
);

-- 업종 트렌드 지표 (F-33): 대장주 3개 시가총액 합의 변화율과 같은 시장 전체 시가총액 변화율 비교
-- - 지난 기간 흐름 요약이며 예측이 아님. 계산: pipeline/process/sector_trend.py
CREATE TABLE mart_sector_trend (
    base_date       DATE         NOT NULL,
    market          VARCHAR(10)  NOT NULL,
    sector_name     TEXT         NOT NULL,
    sector_size     SMALLINT     NOT NULL,            -- 업종 보통주 종목 수
    leader_return_1m  REAL,
    market_return_1m  REAL,
    excess_return_1m  REAL,
    leader_return_3m  REAL,
    market_return_3m  REAL,
    excess_return_3m  REAL,
    leader_return_6m  REAL,
    market_return_6m  REAL,
    excess_return_6m  REAL,
    trend_1m        VARCHAR(10),                      -- 시장보다 강함 / 시장과 비슷 / 시장보다 약함 / 데이터 부족
    trend_3m        VARCHAR(10),
    trend_6m        VARCHAR(10),
    PRIMARY KEY (base_date, market, sector_name)
);

-- 공시 위험 유형 분류·요약 (F-06). 3장 도전 문항 정답 근거
CREATE TABLE mart_disclosure_labels (
    rcept_no        CHAR(14)     PRIMARY KEY REFERENCES raw_disclosures (rcept_no),
    risk_type       VARCHAR(20)  NOT NULL,            -- 자금조달 / 감사·회계 / 지배구조 / 영업·법적 / 해당 없음
    summary         TEXT,                             -- 3줄 쉬운 말 요약
    llm_model       VARCHAR(50)  NOT NULL,
    prompt_version  VARCHAR(20)  NOT NULL,
    classified_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    reviewed        BOOLEAN      NOT NULL DEFAULT FALSE, -- 사람 검수 완료 여부. TRUE인 라벨만 3장 risk_type 문항 정답 근거
    reviewed_by     VARCHAR(30),
    reviewed_at     TIMESTAMPTZ,
    -- 급변일 원인 후보·jump_cause 오답 보기 선정 구분 (규칙 판정 라벨만, LLM 라벨은 NULL)
    -- risk 원인 후보 / distractor 오답 가능 / no_distractor 오답 제외 / excluded 후속·반응 공시
    -- 규칙 라벨은 llm_model이 rule:keyword(보고서명) / rule:body(본문), disclosure_rule_labels.py
    use_type        VARCHAR(20),
    CONSTRAINT ck_mart_disclosure_labels_use_type
        CHECK (use_type IN ('risk', 'distractor', 'no_distractor', 'excluded'))
);

-- 수정주가 이벤트일 (분할·병합·권리락 등). 급변일 탐지 제외 조건
-- - pykrx 수정 시가 ÷ KRX 원 시가 비율이 바뀐 날 (price_adjust_events.py)
-- - factor: 이벤트 전후 비율 변화, shares_ratio: 상장주식수 변화 (분할·병합 구분)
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
-- - 원본: shared/glossary_terms.csv (적재: pipeline/collect/load_raw.py glossary)
-- - 같은 용어가 여러 분류(챕터)에 나올 수 있어 (용어, 분류)를 기본 키로 사용 (예: 거래정지는 주식·시장과 기업·공시에 모두 있음)
-- - 외부 사전(재정경제부 시사경제용어사전, 한국은행 경제금융용어 800선)에서 가져온 용어도 함께 관리하고, 출제하지 않는 용어는 quiz_target = FALSE
CREATE TABLE glossary (
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,            -- docs/quiz/quiz.md 출제 분류: 주식·시장(1장) / 금융·경제(2장) / 기업·공시(3장)
    subcategory     VARCHAR(30),                      -- 하위 분류 (예: 매매·거래제도, 금리·통화정책, 자본 변동)
    english         VARCHAR(120),                     -- 영문·약어 (예: PER, Convertible Bond, CB)
    explanation     TEXT         NOT NULL,            -- 쉬운 풀이
    source_hint     TEXT,                             -- 주로 나오는 자료 예시 (시황 뉴스, 공시명 등)
    card            JSONB,                            -- 단어 카드 예시 (그림·차트·공시 예시, 관련 단어). 레슨 단어만
    frequency       INTEGER,                          -- DB 자료(뉴스·공시·보도자료) 출현 빈도. 챕터 안 출제 순서에서 단어 난이도 6단계 다음 기준
    max_level       VARCHAR(4)   CONSTRAINT ck_glossary_max_level CHECK (max_level IN ('하수', '중수')), -- 용어별 최고 수준 (docs/quiz/quiz.md). 고수는 has_challenge로 구분, 미지정이면 NULL
    has_challenge   BOOLEAN      NOT NULL DEFAULT FALSE, -- 출제 가능 도전 세트의 선수 용어 여부 (고수). pipeline/process/challenge_sets.py load가 계산
    source          TEXT,                             -- 쉬운 풀이의 출처. 여러 곳이면 '; '로 병기, LLM이 고쳐 쓴 풀이는 출처 뒤에 '(LLM 수정)'. 유사한 출처가 없으면 NULL
    quiz_target     BOOLEAN      NOT NULL DEFAULT TRUE, -- 레슨 단어·단어 문항 출제 대상 여부. FALSE면 툴팁·챗봇·RAG에만 사용
    difficulty      VARCHAR(1)   CONSTRAINT ck_glossary_difficulty CHECK (difficulty IN ('하', '중', '상')), -- 용어 난이도 (docs/quiz/term_difficulty.md). 같은 용어는 분류가 달라도 같은 값, 미지정이면 NULL
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (term, category)
);

-- 챕터 (F-34): 1 주식 / 2 금융 / 3 공시. 2장 도전은 자료 세트만 (실데이터 문항 유형 없음)
CREATE TABLE learn_chapters (
    chapter_no      SMALLINT     PRIMARY KEY,
    title           TEXT         NOT NULL,
    required_for_completion BOOLEAN NOT NULL          -- 수료 조건 포함 여부 (현재 1~3장 모두 TRUE)
);

-- 레슨 (F-34): 레슨 1개 = 단어 5개. 하루 오늘의 레슨 1개 + 추가 학습 최대 4회(1회 = 다음 레슨 1개)
-- - 챕터의 레슨을 모두 완료하면 그 챕터의 도전 문항 유형이 열림. 1·2장을 모두 완료하면 3장이 열림
CREATE TABLE learn_lessons (
    lesson_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    seq             SMALLINT     NOT NULL,            -- 배우는 순서. 1·2장은 섞어서 이어진 번호, 3장은 1부터 따로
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
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    PRIMARY KEY (lesson_id, word_no),
    UNIQUE (term, category),                          -- 같은 분류 안에서 한 단어는 한 레슨에서만 배움
    FOREIGN KEY (term, category) REFERENCES glossary (term, category)
);

-- 도전 자료 세트 (F-44, docs/quiz/quiz.md 도전 탭): 실제 자료 문단 1개 + 문항 3~5개, 제작 기준은 docs/quiz/quiz_prod_plan_high.md
-- - 자료는 공시·보도자료만 (뉴스는 원문 게재 불가로 제외)
-- - 세트 원본: shared/challenge_sets/*.jsonl. set_key 기준 upsert로 재적재해도 set_id 유지
CREATE TABLE learn_challenge_sets (
    set_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    set_key         VARCHAR(20)  CONSTRAINT uq_learn_challenge_sets_key UNIQUE, -- 원본 세트 파일의 세트 키 (예: C3-001)
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    title           TEXT,                             -- 자료 목록 카드 제목 (SCR-04-E02)
    category        VARCHAR(20),                      -- 세트 분류 (1장 주식·시장 / 2장 금융·경제 / 3장 기업·공시)
    subcategory     VARCHAR(30),                      -- 세트가 주로 다루는 하위 분류. 하위 분류별 세트 수 관리
    passage         TEXT         NOT NULL,            -- 자료 문단 (화면 상단 고정)
    passage_format  VARCHAR(10)  NOT NULL DEFAULT 'text'
                    CONSTRAINT ck_learn_challenge_sets_format CHECK (passage_format IN ('text', 'list')), -- text: 문단, list: 공시 표 항목의 '항목: 값' 목록
    source_type     VARCHAR(20)  NOT NULL
                    CONSTRAINT ck_learn_challenge_sets_source CHECK (source_type IN ('disclosure', 'press')), -- 공시 / 보도자료
    source_key      VARCHAR(80),                      -- 원천 키 (공시 rcept_no 또는 보도자료 <source>:<출처 고유 키>). 원문 대조 검사용
    source_url      TEXT         NOT NULL,            -- 원문 출처 링크
    source_title    TEXT,                             -- 공시 보고서명 또는 보도자료 제목
    publisher       TEXT,                             -- 공시 회사명 또는 발행 기관 (CMP-03-E02 표시)
    published_at    DATE,                             -- 자료 기준일 (CMP-03-E02 표시)
    generator       VARCHAR(50),                      -- 작성자: AI 모델 ID / admin:<관리자 아이디>. 내부 관리용, 사용자 API에 내보내지 않음
    auto_check      JSONB,                            -- 세트 단위 자동 검사 결과
    reviewed        BOOLEAN      NOT NULL DEFAULT FALSE,
    reviewed_by     VARCHAR(30),
    reviewed_at     TIMESTAMPTZ,
    review_result   VARCHAR(10)  CONSTRAINT ck_learn_challenge_sets_review_result CHECK (review_result IN ('pass', 'revise', 'discard')), -- 관리자 웹 세트 검수 결과 (learn_questions.review_result와 같은 규칙)
    review_note     TEXT,                             -- 세트 검수 메모 1칸
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 문항 (F-34 단어 문항, F-36·F-44 도전 문항, F-57 오늘의 문제): 작성 기준은 docs/quiz/quiz.md
-- - 단어·도전 문항은 검수 완료(reviewed = TRUE) 문항만 출제
-- - 오늘의 문제(purpose = 'news')는 배치가 LLM 초안을 자동 검사해 오류 없는 문항만 적재하고 사람 검수 없이 출제 (reviewed = FALSE 유지, paused = TRUE면 출제 안 함)
-- - 문항 난이도와 인지 단계: 하수 = 인식, 중수 = 이해, 고수 = 적용·해석
-- - 단어 문항: 하수(meaning / blank)는 단어마다 3개 이상(실제 자료 용례 또는 예문 1개 = 문항 1개),
--   중수(result)는 최고 수준이 중수 이상인 단어마다 3개 이상. 단어를 먼저 고른 뒤 연결된 문항 중 예상 정답 확률이 목표에 가장 가까운 1개 출제 (docs/quiz/term_difficulty.md)
-- - 단어 문항 원본: shared/word_questions/*.jsonl. question_key 기준 upsert로 재적재해도 question_id 유지
-- - 틀린 단어 문항은 같은 문항 그대로 다시 출제 (user_words.retry_question_id)
-- - 도전 문항: 자료 세트 문항(set_id) 또는 파이프라인 자동 생성 실데이터 문항, 챕터 완료 후 열림
CREATE TABLE learn_questions (
    question_id     BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_key    VARCHAR(60)  CONSTRAINT uq_learn_questions_key UNIQUE, -- 원본 문항 파일의 문항 키 (단어 문항: W<챕터>-<용어>-<번호>, 예: W1-상한가-1)
    purpose         VARCHAR(10)  NOT NULL CHECK (purpose IN ('word', 'challenge', 'news')), -- 단어 문제 / 도전 / 오늘의 문제(F-57)
    chapter_no      SMALLINT     NOT NULL REFERENCES learn_chapters (chapter_no),
    term            TEXT,                             -- 단어 문항의 연결 단어 (purpose = 'word'만)
    term_category   VARCHAR(20),                      -- 연결 단어의 분류 (glossary 기본 키의 두 번째 열)
    subcategory     VARCHAR(30),                      -- 문항의 하위 분류 (docs/quiz/quiz.md 출제 범위 및 분류). 분류별 정답률 점검용
    set_id          BIGINT       REFERENCES learn_challenge_sets (set_id) ON DELETE CASCADE, -- 도전 자료 세트 문항만
    set_seq         SMALLINT,                         -- 자료 세트 안 문항 순서 (1~5)
    level           VARCHAR(4)   CONSTRAINT ck_learn_questions_level CHECK (level IN ('하수', '중수', '고수')), -- 문항 난이도
    stage           VARCHAR(10)  CONSTRAINT ck_learn_questions_stage CHECK (stage IN ('인식', '이해', '적용', '해석')), -- 인지 단계
    prereq_terms    TEXT[],                           -- 도전 문항의 선수 용어
    source_url      TEXT,                             -- 실제 자료 용례의 출처 링크 (예문이면 NULL)
    qtype           VARCHAR(30)  NOT NULL,            -- 단어: meaning / blank(하수), result(중수), 도전: passage / vol_pick / mdd_range / mcap_order / jump_cause / risk_type 등
    prompt          TEXT         NOT NULL,
    materials       JSONB,                            -- 제시 자료 (차트 기간·종목, 주간 키워드, 공시 제목 등)
    choices         JSONB,                            -- 보기
    answer          TEXT         NOT NULL,
    explanation     TEXT         NOT NULL,
    evidence        JSONB,                            -- 정답 근거 데이터 (변동성·최대낙폭 값, 공시 접수번호, 수익률 차이 등)
    case_key        VARCHAR(80),                      -- 같은 사례 재출제 간격 관리용 (예: jump:005930:2024-08-05)
    stock_code      VARCHAR(12),                      -- 사용하지 않음 (맞춤 문제 F-40 제외 후 남은 열, 파이프라인 적재 열 목록 호환)
    generator       VARCHAR(50)  NOT NULL,            -- 작성자: AI 모델 ID / admin:<관리자 아이디> / template:<템플릿 이름>. 내부 관리용, 사용자 API에 내보내지 않음
    rule_version    VARCHAR(20),                      -- 자동 생성 규칙 버전
    auto_check      JSONB,                            -- 자동 검사 결과 (정답 유일성, 보기 간 차이, 정답 노출)
    reviewed        BOOLEAN      NOT NULL DEFAULT FALSE,
    reviewed_by     VARCHAR(30),
    reviewed_at     TIMESTAMPTZ,
    review_result   VARCHAR(10)  CONSTRAINT ck_learn_questions_review_result CHECK (review_result IN ('pass', 'revise', 'discard')), -- 관리자 웹 검수 결과: 통과 / 수정 필요 / 폐기. pass일 때만 reviewed = TRUE. 단어 문항은 reviewed와 관계없이 출제하고 revise·discard만 제외. 원본 파일 검수 행과 검수 전은 NULL, 재적재로 내용이 바뀌면 NULL
    review_note     TEXT,                             -- 검수 메모 1칸 (덮어씀, 재적재로 내용이 바뀌어도 유지)
    paused          BOOLEAN      NOT NULL DEFAULT FALSE, -- 관리자 출제 중지. TRUE면 검수 여부와 관계없이 출제하지 않음 (재적재가 바꾸지 않음)
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    FOREIGN KEY (term, term_category) REFERENCES glossary (term, category),
    CONSTRAINT ck_learn_questions_level_stage CHECK (  -- 난이도와 인지 단계 대응
        level IS NULL OR stage IS NULL
        OR (level = '하수' AND stage = '인식')
        OR (level = '중수' AND stage = '이해')
        OR (level = '고수' AND stage IN ('적용', '해석'))
    ),
    CONSTRAINT ck_learn_questions_word CHECK (  -- 단어 문항 필수 열과 수준별 유형 (CHECK는 NULL 결과를 통과시키므로 IS NOT NULL 명시)
        purpose <> 'word'
        OR (question_key IS NOT NULL AND term IS NOT NULL AND level IS NOT NULL AND stage IS NOT NULL AND (
            (level = '하수' AND qtype IN ('meaning', 'blank'))
            OR (level = '중수' AND qtype = 'result')
        ))
    ),
    CONSTRAINT ck_learn_questions_news CHECK (  -- 오늘의 문제: 단어 문항과 같은 수준별 유형 (하수 meaning / blank, 중수 result)
        purpose <> 'news'
        OR (question_key IS NOT NULL AND term IS NOT NULL AND level IS NOT NULL AND stage IS NOT NULL AND (
            (level = '하수' AND qtype IN ('meaning', 'blank'))
            OR (level = '중수' AND qtype = 'result')
        ))
    )
);
CREATE INDEX idx_learn_questions_pick ON learn_questions (purpose, chapter_no, reviewed);
CREATE INDEX idx_learn_questions_term ON learn_questions (term) WHERE purpose = 'word';

-- 문항 점수와 답안 수 (F-34 문항 선택): 재적재가 덮어쓰지 않도록 learn_questions와 분리
-- - 반영한 답안이 없는 문항은 행이 없고, 용어 난이도 × 문항 난이도 초깃값을 계산해 사용 (docs/quiz/term_difficulty.md 4-3)
CREATE TABLE learn_question_stats (
    question_id     BIGINT        PRIMARY KEY REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    rating          NUMERIC(7, 2) NOT NULL,           -- 문항 점수
    n_answers       INTEGER       NOT NULL DEFAULT 0, -- 반영한 답안 수
    n_correct       INTEGER       NOT NULL DEFAULT 0, -- 반영한 정답 수
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- 오늘의 뉴스 카드의 오늘의 문제 (F-57, F-58): 카드마다 하수 2 + 중수 1. 문항 본체는 learn_questions (purpose = 'news')
CREATE TABLE news_brief_questions (
    brief_id        BIGINT       NOT NULL REFERENCES news_briefs (brief_id) ON DELETE CASCADE,
    seq             SMALLINT     NOT NULL,            -- 표시 순서 (하수 먼저)
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    PRIMARY KEY (brief_id, seq),
    UNIQUE (question_id)
);

-- 단어 문항 용례 후보 풀: 뉴스·공시·보도자료에서 용어가 들어간 문장을 후보로 쌓고 사용·탈락 이력 유지 (docs/quiz/quiz_prod_plan.md ②)
-- - 추출: pipeline/process/extract_term_examples.py scan (증분, learn_example_scans 기준). 같은 (용어, 분류, 출처, 문장)은 1행만
-- - status: candidate(후보) / used(문항에 사용) / rejected(탈락, 다시 제안하지 않음). used는 문항 적재 시 word_questions.py load가 기록
-- - 한국거래소 보도자료(source = 'krx')는 원문 재게시 금지로 후보에서 제외
-- - 문항은 유효기간 없이 유지 (용례가 오래되어도 교체하지 않음)
CREATE TABLE learn_term_examples (
    example_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    source_type     VARCHAR(20)  NOT NULL CONSTRAINT ck_learn_term_examples_source CHECK (source_type IN ('news', 'disclosure', 'press')),
    source_key      VARCHAR(80)  NOT NULL,            -- 뉴스 식별자 / 공시 접수번호 / <보도자료 출처>:<게시물 키>
    sentence        TEXT         NOT NULL,            -- 원문 문장 그대로 (문항 지문은 다듬거나 빈칸으로 바꿀 수 있음)
    url             TEXT         NOT NULL,            -- 원문 링크
    source_title    TEXT,                             -- 기사 제목, 회사명 + 보고서명, 보도자료 제목
    publisher       TEXT,                             -- 언론사, DART, 발행 기관
    published_at    DATE         NOT NULL,            -- 원문 날짜 (후보 정렬: 최근 자료 우선)
    status          VARCHAR(10)  NOT NULL DEFAULT 'candidate'
                    CONSTRAINT ck_learn_term_examples_status CHECK (status IN ('candidate', 'used', 'rejected')),
    question_key    VARCHAR(60)  CONSTRAINT fk_learn_term_examples_question REFERENCES learn_questions (question_key), -- 사용한 문항
    reject_reason   TEXT,                             -- 탈락 사유 (다른 뜻으로 쓰임, 업종 지식 필요 등)
    extracted_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_learn_term_examples UNIQUE (term, category, source_type, source_key, sentence),
    CONSTRAINT fk_learn_term_examples_term FOREIGN KEY (term, category) REFERENCES glossary (term, category),
    CONSTRAINT ck_learn_term_examples_used CHECK ((status = 'used') = (question_key IS NOT NULL))
);
CREATE INDEX idx_learn_term_examples_pick ON learn_term_examples (term, category, status, published_at DESC);

-- 용례 검색 범위 기록 (증분 추출): (용어, 분류, 출처 종류)별로 어느 날짜까지 검색했는지
-- - 다음 검색은 scanned_through - 겹침 기간(7일)부터. 공시 본문 추출처럼 적재 후 늦게 채워지는 자료를 놓치지 않게 겹쳐 검색
-- - 기록이 없는 용어(새로 추가된 용어)는 최근 자료부터 검색. --full이면 기록과 관계없이 다시 검색
CREATE TABLE learn_example_scans (
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    source_type     VARCHAR(20)  NOT NULL CONSTRAINT ck_learn_example_scans_source CHECK (source_type IN ('news', 'disclosure', 'press')),
    scanned_through DATE         NOT NULL,            -- 검색한 자료의 마지막 날짜 (검색 시점의 출처별 최신 자료 날짜)
    scanned_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (term, category, source_type),
    CONSTRAINT fk_learn_example_scans_term FOREIGN KEY (term, category) REFERENCES glossary (term, category)
);

-- 수료 보상 지급 종목 목록 (F-39): 기준으로 정한 목록에서 사용자가 선택
CREATE TABLE reward_stock_options (
    stock_code      VARCHAR(12)  PRIMARY KEY,
    selection_rule  TEXT         NOT NULL,            -- 예: 업종별 시가총액 1위 (기준일)
    active          BOOLEAN      NOT NULL DEFAULT TRUE
);

-- 냥이 꾸미기 스토어 아이템 (F-50): shared/store_items.json을 backend 시작 시 동기화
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
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    status          VARCHAR(10)  NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')), -- 관리자 정지 시 로그인 불가 (마이그레이션 0002)
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE, -- 관리자가 임시 비밀번호를 발급하면 TRUE, 다음 로그인 때 새 비밀번호 설정 강제
    temp_password_expires_at TIMESTAMPTZ               -- 임시 비밀번호 유효 시각 (지나면 로그인 불가, 새 비밀번호 설정 후 NULL)
);
-- 영문 대소문자를 구분하지 않는 닉네임 중복 방지 (Cat과 cat은 같은 닉네임, 마이그레이션 0013)
CREATE UNIQUE INDEX uq_users_nickname_lower ON users (lower(nickname));

-- 로그인 실패 기록 (F-03, 마이그레이션 0013): 실패 1건당 1행
-- - 최근 15분 실패가 닉네임 기준 5회 또는 IP 기준 20회면 15분 동안 로그인 차단
-- - nickname_key는 입력한 닉네임의 소문자 (없는 닉네임도 기록). 로그인 성공 시 그 닉네임의 기록 삭제
CREATE TABLE login_attempts (
    attempt_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nickname_key    VARCHAR(30)  NOT NULL,
    ip              VARCHAR(45)  NOT NULL,
    attempted_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_login_attempts_nickname ON login_attempts (nickname_key, attempted_at);
CREATE INDEX idx_login_attempts_ip ON login_attempts (ip, attempted_at);

-- 관심 종목 (F-02): 수량·금액은 받지 않음. 수료 후 업종 대장주 비교(F-33)와 애널리스트 의견(F-54) 대상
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
-- - 모든 레슨을 마친 뒤 반복하는 레슨은 회차(round_no)를 올린 새 행으로 기록
CREATE TABLE user_lesson_progress (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    lesson_id       BIGINT       NOT NULL REFERENCES learn_lessons (lesson_id) ON DELETE CASCADE,
    round_no        SMALLINT     NOT NULL DEFAULT 1 CHECK (round_no >= 1), -- 회차 (2 이상이면 반복 레슨)
    session_kind    VARCHAR(10)  NOT NULL CHECK (session_kind IN ('today', 'extra')), -- 오늘의 레슨 / 추가 학습
    learned_on      DATE         NOT NULL,            -- 시작일 (한국 시간 자정 기준)
    question_ids    BIGINT[]     NOT NULL CHECK (cardinality(question_ids) <= 5), -- 출제한 테스트 문항 (다시 나온 단어 포함, 고정 5문제)
    completed_at    TIMESTAMPTZ,                      -- 진행 중이면 NULL
    PRIMARY KEY (user_id, lesson_id, round_no)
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

-- 단어별 학습 상태 (F-37, F-43 단어장): 시작한 레슨에 정해진 모든 단어
-- - 테스트 5문제 출제 순서: ① status = 'retry'이고 last_wrong_on < 오늘 (last_wrong_on 오래된 순)
--   ② 복습할 날이 된 status = 'correct' (복습할 날이 오래된 순, 최대 2개)
--   ③ status = 'untested' (learned_on, 레슨 순서, word_no 순)
-- - 오늘 틀린 단어는 다음 날부터 틀린 문항 그대로(retry_question_id) 출제, 맞히면 status = 'correct'로 바뀜
-- - 복습할 날 = last_answered_on + 5일(correct_count 1) / 15일(2) / 30일(3). 같은 단어의 다른 문항으로 출제하고, 4 이상이면 출제하지 않음
CREATE TABLE user_words (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,            -- 같은 용어라도 챕터(분류)마다 따로 학습 상태 관리
    learned_on      DATE         NOT NULL,            -- 단어 카드를 본 날
    status          VARCHAR(10)  NOT NULL DEFAULT 'untested' CHECK (status IN ('untested', 'retry', 'correct')), -- 테스트 전 / 다시 나올 예정 / 맞힘
    correct_count   SMALLINT     NOT NULL DEFAULT 0,
    wrong_count     SMALLINT     NOT NULL DEFAULT 0,
    last_answered_on DATE,
    last_wrong_on   DATE,
    retry_question_id BIGINT     REFERENCES learn_questions (question_id), -- 다시 낼 문항 (틀린 문항 그대로)
    PRIMARY KEY (user_id, term, category),
    FOREIGN KEY (term, category) REFERENCES glossary (term, category)
);
CREATE INDEX idx_user_words_queue ON user_words (user_id, status, last_wrong_on);

-- 단어 테스트 답안 기록 (F-43 단어장 테스트 기록): 기록에 반영된 답안만
-- - 같은 단어는 하루 1번만 user_words에 반영하므로 단어마다 하루 1행
CREATE TABLE user_word_answers (
    user_id         BIGINT       NOT NULL,
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    solved_on       DATE         NOT NULL,            -- 풀이일 (한국 시간)
    question_id     BIGINT       REFERENCES learn_questions (question_id) ON DELETE SET NULL, -- 출제 문항
    result          VARCHAR(10)  NOT NULL CHECK (result IN ('correct', 'wrong', 'skipped')), -- 정답 / 오답 / 건너뜀
    PRIMARY KEY (user_id, term, category, solved_on),
    FOREIGN KEY (user_id, term, category) REFERENCES user_words (user_id, term, category) ON DELETE CASCADE
);

-- 주간 리더보드 점수 (F-56): 학습 활동 점수·도전 점수 1건마다 1행. 같은 주 같은 참조는 1번만
CREATE TABLE weekly_points (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    board           VARCHAR(10)  NOT NULL CHECK (board IN ('learn', 'challenge')), -- 학습 / 도전
    week_start      DATE         NOT NULL,            -- 그 주 월요일 (한국 시간). 주가 바뀌면 0점부터
    ref_key         VARCHAR(40)  NOT NULL,            -- q:문항 ID / week7(월~일 모두 오늘의 레슨 완료)
    points          SMALLINT     NOT NULL,            -- 정답 1, week7 10
    earned_at       TIMESTAMPTZ  NOT NULL DEFAULT now(), -- 동점이면 마지막 점수를 먼저 얻은 사람이 위
    PRIMARY KEY (user_id, board, week_start, ref_key)
);
CREATE INDEX idx_weekly_points_board_week ON weekly_points (board, week_start);

-- 도전 풀이 기록 (F-44): 유형별 푼 문항 수·정답률, 같은 사례 재출제 간격 판단
CREATE TABLE user_challenge_attempts (
    attempt_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    answer          TEXT         NOT NULL,
    correct         BOOLEAN      NOT NULL,
    answered_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_challenge_attempts_user ON user_challenge_attempts (user_id, answered_at DESC);

-- 사용자 점수 (F-34 문항 선택): 계산 규칙은 docs/quiz/term_difficulty.md 4-3, 5-1
-- - 첫 레슨 평가를 마치면 정답 수로 초기 점수를 정하고, 이후 문항을 처음 푼 단어 테스트·도전 답안마다 갱신
-- - 행이 없으면 기본 점수 1000
CREATE TABLE user_skill (
    user_id         BIGINT        PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    rating          NUMERIC(7, 2) NOT NULL DEFAULT 1000,
    n_answers       INTEGER       NOT NULL DEFAULT 0, -- 첫 레슨 평가 이후 반영 답안 수 (갱신 폭 K 선택 기준)
    initialized_at  TIMESTAMPTZ,                      -- 첫 레슨 평가로 초기 점수를 정한 시각. 정하지 않았으면 NULL
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- 오늘의 문제 풀이 (F-57): 로그인 사용자. 비로그인 풀이는 sessions.data에 보관했다가 로그인 때 옮김(보상 없음)
-- - 문항마다 첫 제출만 기록 (다시 제출하면 채점 결과만 응답)
-- - 보상(경험치·학습 코인)은 일반 시황 카드와 개인화 업종 카드의 문항을 모두 푼 답안에 1번 지급. 코인은 coin_ledger (reason = 'news_quiz', ref_key = 카드 날짜)로 중복 방지
CREATE TABLE user_news_answers (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    answered_on     DATE         NOT NULL,            -- 풀이일 (KST)
    answer          TEXT         NOT NULL,
    correct         BOOLEAN      NOT NULL,
    rewarded        BOOLEAN      NOT NULL DEFAULT FALSE, -- 이 답안으로 그날 카드의 보상을 받았는지 (로그인 때 옮긴 답안은 FALSE)
    answered_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, question_id)
);
CREATE INDEX idx_user_news_answers_day ON user_news_answers (user_id, answered_on);

-- 업종 관심 시작 선택 (F-58): 가입 직후 1개 선택, 프로필 탭에서 변경. 행이 없으면 선택 전
CREATE TABLE user_sector_prefs (
    user_id         BIGINT       PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    sector_name     TEXT         NOT NULL,            -- KRICS 중분류 (stock_sectors.sector_name)
    chosen_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 업종 관심 신호 (F-58): 개인화 카드 업종 = 최근 30일 신호가 가장 많은 업종 (없으면 user_sector_prefs)
-- - chat: 챗봇 답변 출처 문서(public_docs.corp_code → 종목 → 업종). 답변 1개에서 같은 업종은 1건
-- - community: 글 작성 때 지정한 종목의 업종. 글 1개에 1건 (수정으로 종목이 바뀌어도 추가 적립 없음)
CREATE TABLE user_sector_signals (
    signal_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    sector_name     TEXT         NOT NULL,
    source          VARCHAR(10)  NOT NULL CHECK (source IN ('chat', 'community')),
    ref_key         VARCHAR(80)  NOT NULL,            -- chat: 답변 식별자, community: 글 ID
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (user_id, source, ref_key, sector_name)
);
CREATE INDEX idx_user_sector_signals_recent ON user_sector_signals (user_id, created_at DESC);

-- 사용자별 일일 LLM 요청 수 (LLM_DAILY_REQUEST_LIMIT)
CREATE TABLE llm_usage (
    usage_key       VARCHAR(80)  NOT NULL,            -- user:<user_id> 또는 ip:<주소>
    usage_date      DATE         NOT NULL,
    request_count   INTEGER      NOT NULL DEFAULT 0,
    PRIMARY KEY (usage_key, usage_date)
);

-- 코인 지갑 (F-51, F-52): 학습 보상 코인(free)과 충전 코인(paid)을 나눠 보관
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

-- 보유 아이템 (F-50): 같은 아이템은 한 번만 구매
CREATE TABLE user_items (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    item_id         VARCHAR(40)  NOT NULL REFERENCES store_items (item_id),
    acquired_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, item_id)
);

-- 착용 상태 (F-50): 슬롯마다 아이템 1개. 보유한 아이템만 착용 (backend에서 확인)
CREATE TABLE user_equipped (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    slot            VARCHAR(20)  NOT NULL,
    item_id         VARCHAR(40)  NOT NULL REFERENCES store_items (item_id),
    PRIMARY KEY (user_id, slot)
);

-- 코인 충전 주문 (F-52): 주문 시점의 코인 수·금액을 보관하고, 결제 승인 후 paid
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


-- =========================================================
-- 6. 커뮤니티 (심화: F-46~F-49, 필수 기능 구현 후 적용)
-- =========================================================
-- - 읽기·작성·좋아요·신고 모두 수료 사용자만 (user_learning.completed_on IS NOT NULL)
-- - 게시 상태: visible(게시) / pending(판별 대기, 게시 유지 후 DB 스캔에서 재판별) / hidden(숨김, 작성자 본인에게만 표시)
--   / held(보류: 홍보. 작성자에게만 게시된 것처럼 보임) / flagged(알림: LLM이 욕설·개인정보로 판별, 게시 유지)
--   held·flagged는 관리자 웹에서 승인(visible) 또는 숨김(hidden) 처리. 욕설·개인정보 금칙어는 저장 전에 거부
-- - 판별 유형: ok(정상) / advice(투자 권유·종목 추천) / spam(홍보·스팸) / abuse(욕설·비방) / privacy(개인정보 노출)
-- - 보류·알림 여부는 금칙어·판별 결과로 결정하고, 숨김(hidden)은 관리자 확인 처리로만. 신고는 기록만 하고 게시 상태를 바꾸지 않음
-- - 판별 시점: 등록·수정 시(backend) + 주기 DB 스캔(pipeline/llm scan_community)
--   스캔 대상: ① status = 'pending' ② last_reported_at > moderated_at ③ prompt_version IS DISTINCT FROM 현재 버전 (NULL 포함)
-- - 커뮤니티 글은 RAG 자료(public_docs)로 임베딩하지 않음
-- - 내 데이터 전체 삭제(F-03) 시 users 행 삭제로 글·댓글·좋아요·신고가 함께 삭제 (ON DELETE CASCADE)

-- 커뮤니티 글 (F-46, F-47): 종목 지정 시 종목별 게시판에 표시
CREATE TABLE community_posts (
    post_id         BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    stock_code      VARCHAR(12),                      -- 지정 종목 (최대 1개, corp_master.stock_code). NULL이면 전체 게시판에만 표시
    title           VARCHAR(50)  NOT NULL,
    body            TEXT         NOT NULL CHECK (char_length(body) <= 2000),
    status          VARCHAR(10)  NOT NULL DEFAULT 'pending' CHECK (status IN ('visible', 'pending', 'flagged', 'held', 'hidden')),
    hidden_reason   VARCHAR(10)  CHECK (hidden_reason IN ('advice', 'spam', 'abuse', 'privacy')), -- 숨김·보류·알림 사유 = 판별 유형
    masked_spans    JSONB,       -- 욕설·개인정보 판정 시 *로 가릴 문구 목록 (원문은 title·body 그대로, 응답할 때만 가림)
    like_count      INTEGER      NOT NULL DEFAULT 0,  -- community_likes 집계 캐시
    comment_count   INTEGER      NOT NULL DEFAULT 0,  -- 게시 중인 댓글 수 캐시
    report_count    INTEGER      NOT NULL DEFAULT 0,  -- 서로 다른 사용자 신고 수 캐시 (숨김 기준 아님)
    moderated_at    TIMESTAMPTZ,                      -- 마지막 판별 시각 (금칙어 1차 판단 포함)
    prompt_version  VARCHAR(20),                      -- 마지막 LLM 판별의 프롬프트 버전 (현재 버전과 다르면 스캔 대상)
    last_reported_at TIMESTAMPTZ,                     -- 마지막 신고 시각 (moderated_at보다 나중이면 스캔 대상)
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_community_posts_list ON community_posts (status, created_at DESC);
CREATE INDEX idx_community_posts_stock ON community_posts (stock_code, status, created_at DESC) WHERE stock_code IS NOT NULL;
CREATE INDEX idx_community_posts_user ON community_posts (user_id, created_at DESC);
CREATE INDEX idx_community_posts_scan ON community_posts (prompt_version, moderated_at);  -- DB 스캔 대상 조회용

-- 커뮤니티 댓글 (F-46): 1단계 댓글만 (대댓글 없음)
CREATE TABLE community_comments (
    comment_id      BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id         BIGINT       NOT NULL REFERENCES community_posts (post_id) ON DELETE CASCADE,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    body            TEXT         NOT NULL CHECK (char_length(body) <= 500),
    status          VARCHAR(10)  NOT NULL DEFAULT 'pending' CHECK (status IN ('visible', 'pending', 'flagged', 'held', 'hidden')),
    hidden_reason   VARCHAR(10)  CHECK (hidden_reason IN ('advice', 'spam', 'abuse', 'privacy')),
    masked_spans    JSONB,       -- community_posts.masked_spans와 같음
    report_count    INTEGER      NOT NULL DEFAULT 0,
    moderated_at    TIMESTAMPTZ,
    prompt_version  VARCHAR(20),
    last_reported_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_community_comments_post ON community_comments (post_id, created_at);
CREATE INDEX idx_community_comments_scan ON community_comments (prompt_version, moderated_at);  -- DB 스캔 대상 조회용

-- 좋아요 (F-46): 글 1개당 사용자 1회, 다시 누르면 행 삭제(취소)
CREATE TABLE community_likes (
    post_id         BIGINT       NOT NULL REFERENCES community_posts (post_id) ON DELETE CASCADE,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (post_id, user_id)
);

-- 신고 (F-48): 글 또는 댓글 중 하나만 대상. 같은 사용자는 같은 대상을 1회만 신고
-- - 신고 시 대상의 report_count, last_reported_at만 갱신하고 게시 상태는 그대로 둠. 다음 DB 스캔에서 우선 재판별
CREATE TABLE community_reports (
    report_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id         BIGINT       REFERENCES community_posts (post_id) ON DELETE CASCADE,
    comment_id      BIGINT       REFERENCES community_comments (comment_id) ON DELETE CASCADE,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE, -- 신고자
    reason          VARCHAR(10)  NOT NULL CHECK (reason IN ('advice', 'spam', 'abuse', 'privacy', 'other')),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK ((post_id IS NULL) <> (comment_id IS NULL))
);
CREATE UNIQUE INDEX uq_community_reports_post ON community_reports (post_id, user_id) WHERE post_id IS NOT NULL;
CREATE UNIQUE INDEX uq_community_reports_comment ON community_reports (comment_id, user_id) WHERE comment_id IS NOT NULL;

-- 게시물 판별 기록 (F-49): 판별할 때마다 1행 추가. 판별 정확도 점검 표본으로 사용
-- - 원문은 저장하지 않고 대상 ID로 연결 (대상 삭제 시 함께 삭제)
CREATE TABLE community_moderations (
    moderation_id   BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id         BIGINT       REFERENCES community_posts (post_id) ON DELETE CASCADE,
    comment_id      BIGINT       REFERENCES community_comments (comment_id) ON DELETE CASCADE,
    trigger_type    VARCHAR(10)  NOT NULL CHECK (trigger_type IN ('create', 'edit', 'scan')), -- 등록 / 수정 / 주기 DB 스캔
    method          VARCHAR(10)  NOT NULL CHECK (method IN ('llm', 'keyword', 'ml')), -- LLM 판별 / 홍보 금칙어 보류(spam) 또는 LLM 실패(pending) / 머신러닝 점수가 기준선 아래라 LLM 없이 게시(ok)
    verdict         VARCHAR(10)  NOT NULL CHECK (verdict IN ('ok', 'advice', 'spam', 'abuse', 'privacy', 'pending')), -- pending: LLM 실패, 다음 DB 스캔에서 재판별
    reason          TEXT,                             -- 판별 사유 한 줄. LLM 실패(verdict = 'pending')면 'LLM 실패: 원인'
    model           VARCHAR(50),                      -- LLM 모델 (method = 'llm'일 때), 머신러닝 모델 버전 (method = 'ml'일 때)
    prompt_version  VARCHAR(20),                      -- 프롬프트 버전 (method = 'llm' 또는 'ml'일 때. 'ml'은 DB 스캔 재판별 제외용)
    ml_score        DOUBLE PRECISION CHECK (ml_score BETWEEN 0 AND 1), -- 머신러닝 1차 필터 문제 글 점수 (머신러닝 실패 시 NULL)
    ml_threshold    DOUBLE PRECISION,                 -- 이 점수 이상이면 LLM 판별
    ml_model_version VARCHAR(40),                     -- 머신러닝 모델 버전 (예: cf-20261217-svc-r99)
    ml_route        VARCHAR(10)  CHECK (ml_route IN ('llm', 'random', 'skip', 'error')), -- 기준선 이상 / 기준선 아래 무작위 확인 / LLM 없이 게시 / 머신러닝 실패. 금칙어 판단·DB 스캔 기록은 NULL
    decided_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK ((post_id IS NULL) <> (comment_id IS NULL))
);
CREATE INDEX idx_community_moderations_post ON community_moderations (post_id, decided_at DESC) WHERE post_id IS NOT NULL;
CREATE INDEX idx_community_moderations_comment ON community_moderations (comment_id, decided_at DESC) WHERE comment_id IS NOT NULL;


-- =========================================================
-- 7. 관리자 웹 (Issue #122, 마이그레이션 0002)
-- =========================================================

-- 관리자 계정: 관리자마다 본인 계정으로 로그인. 일반 회원(users)과 분리, 생성은 admin/create_admin.py
CREATE TABLE admin_users (
    admin_id        BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username        VARCHAR(30)  NOT NULL UNIQUE,
    display_name    VARCHAR(30)  NOT NULL,
    password_hash   TEXT         NOT NULL,            -- Argon2id
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_login_at   TIMESTAMPTZ
);

-- 관리자 감사 기록: 로그인·실패, 변경·조치 1건마다 1행. 임시 비밀번호 원문은 저장하지 않음
CREATE TABLE admin_audit_logs (
    log_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    admin_id        BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    username        VARCHAR(30)  NOT NULL,            -- 로그인 실패도 기록하므로 admin_id 없이 아이디 보관
    action          VARCHAR(30)  NOT NULL,            -- login / login_failed / glossary_add / user_temp_password / restriction_add 등
    target_type     VARCHAR(20),                      -- user / glossary / post / restriction
    target_id       TEXT,
    detail          JSONB        NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_admin_audit_logs_recent ON admin_audit_logs (created_at DESC);
CREATE INDEX idx_admin_audit_logs_login ON admin_audit_logs (username, action, created_at);

-- 커뮤니티 수동 조치: 관리자가 선동 의심 점수·신고를 보고 내린 경고, 작성 횟수 제한, 작성 금지
-- - 글 숨김은 여기서 하지 않음 (숨김은 LLM 판별 결과로만 결정, F-48)
CREATE TABLE community_restrictions (
    restriction_id  BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    kind            VARCHAR(15)  NOT NULL CHECK (kind IN ('warning', 'write_limit', 'write_ban')),
    daily_limit     SMALLINT     CHECK (daily_limit > 0), -- write_limit일 때 하루 작성 가능 수
    reason          TEXT         NOT NULL,
    starts_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    ends_at         TIMESTAMPTZ,                      -- NULL이면 해제할 때까지
    admin_id        BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    revoked_at      TIMESTAMPTZ,
    revoked_by      BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK ((kind = 'write_limit') = (daily_limit IS NOT NULL))
);
CREATE INDEX idx_community_restrictions_user ON community_restrictions (user_id, revoked_at);

-- 회원 접속일 (하루 1행): 로그인하거나 앱을 사용한 날 backend가 upsert (last_seen_at만 갱신)
-- - 일·주·월 사용자 수(DAU·WAU·MAU), 가입 주별 잔존율, 이용 기간 계산에 사용 (관리자 웹 사용자 통계)
CREATE TABLE user_activity_days (
    user_id         BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    activity_date   DATE         NOT NULL,            -- 한국 시간 기준 날짜
    first_seen_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_seen_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, activity_date)
);
CREATE INDEX idx_user_activity_days_date ON user_activity_days (activity_date);

-- 탈퇴 사유 설문: 내 데이터 전체 삭제(POP-03) 때 선택 응답. user_id 없이 익명 저장 (회원 데이터 삭제 후에도 남음)
-- - 응답 시점의 이용 일수·완료 레슨 수·수료 여부·마지막 챕터만 함께 저장 (닉네임·학습 기록 원본은 저장하지 않음)
CREATE TABLE withdrawal_surveys (
    survey_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reasons         TEXT[]       NOT NULL DEFAULT '{}', -- too_hard / too_easy / no_time / not_useful / bugs / other_service / privacy / other
    comment         TEXT         CHECK (char_length(comment) <= 500), -- 선택 입력
    member_days     INTEGER      NOT NULL CHECK (member_days >= 0), -- 가입 후 경과 일수
    lessons_completed INTEGER    NOT NULL DEFAULT 0,
    course_completed BOOLEAN     NOT NULL DEFAULT FALSE,
    last_chapter    SMALLINT,                         -- 마지막으로 완료한 레슨의 챕터
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 버그 제보: 회원 앱 계정 화면(SCR-09)의 [버그 제보]에서 등록, 관리자 웹에서 새 제보 알림과 처리 상태 관리
-- - 회원이 데이터를 삭제해도 제보는 남기고 작성자만 NULL
CREATE TABLE bug_reports (
    report_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       REFERENCES users (user_id) ON DELETE SET NULL,
    screen          VARCHAR(30),                      -- 제보한 화면 ID (예: SCR-02), 회원이 고르거나 앱이 자동 입력
    category        VARCHAR(10)  NOT NULL CHECK (category IN ('error', 'display', 'content', 'other')), -- 오류 / 화면 표시 / 내용(문제·단어) / 기타
    body            TEXT         NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
    app_version     VARCHAR(30),
    status          VARCHAR(12)  NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_progress', 'resolved', 'wontfix')),
    assignee_id     BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    admin_note      TEXT,                             -- 관리자 메모 (회원에게 보이지 않음)
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    resolved_at     TIMESTAMPTZ
);
CREATE INDEX idx_bug_reports_status ON bug_reports (status, created_at DESC);

-- 문항 신고: 문항 카드(CMP-03-E05) "문제가 이상해요"에서 등록, 관리자 웹 버그 제보 화면의 [문항 신고] 탭에서 처리
-- - 같은 회원은 같은 문항을 1번만 신고 (UNIQUE). 회원 데이터 삭제 시 신고는 남기고 작성자만 NULL
-- - 관리자가 출제 중지하면 learn_questions.paused = TRUE (재개 전까지 출제·재출제 제외)
CREATE TABLE question_reports (
    report_id       BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id     BIGINT       NOT NULL REFERENCES learn_questions (question_id) ON DELETE CASCADE,
    user_id         BIGINT       REFERENCES users (user_id) ON DELETE SET NULL,
    reason          VARCHAR(20)  NOT NULL CHECK (reason IN ('wrong_answer', 'ambiguous_choices', 'data_mismatch', 'other')), -- 정답이 틀림 / 보기가 헷갈림 / 자료가 맞지 않음 / 기타
    comment         TEXT         CHECK (char_length(comment) <= 200), -- 선택 의견
    status          VARCHAR(12)  NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_progress', 'resolved', 'wontfix')),
    assignee_id     BIGINT       REFERENCES admin_users (admin_id) ON DELETE SET NULL,
    admin_note      TEXT,                             -- 관리자 메모 (회원에게 보이지 않음)
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    UNIQUE (question_id, user_id)
);
CREATE INDEX idx_question_reports_status ON question_reports (status, created_at DESC);

-- =========================================================
-- 8. 파이프라인 운영 (Issue #147, 마이그레이션 0003)
-- =========================================================

-- 파이프라인 단계별 실행 기록: pipeline/run_all.py가 단계마다 1행 기록
-- - 단계별 마지막 성공 시각으로 데이터 갱신 지연 표시 (관리자 웹·서비스 화면 기준 시각)
-- - running으로 남은 행은 실행 중이거나 비정상 종료된 단계
CREATE TABLE pipeline_runs (
    run_id          BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    schedule        VARCHAR(10)  NOT NULL CHECK (schedule IN ('daily', 'weekly', 'community', 'news', 'local')), -- run_all.py --schedule 값
    step            VARCHAR(40)  NOT NULL,            -- run_all.py STEPS 이름 (예: collect_prices)
    status          VARCHAR(10)  NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'success', 'failed')),
    started_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    error           TEXT                              -- 실패 시 오류 요약 (앞 500자)
);
CREATE INDEX idx_pipeline_runs_step ON pipeline_runs (step, status, started_at DESC);
