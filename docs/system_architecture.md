# 시스템 아키텍처

- 근거 문서: `docs/guide/기획안_스톡냥이_v4.md`, `docs/guide/종합프로젝트_가이드_데이터기반_의사결정지원_서비스.md`, `docs/repo_structure.md`, `docker-compose.yml`
- 세부 기준값과 API는 `docs/tech_spec.md`, 미확정 항목은 8장에 정리

## 1. 설계 원칙

| 원칙 | 내용 |
|---|---|
| 사전 처리 | 외부 데이터 수집, 업종 대장주 선정과 업종 트렌드 계산, 급변일 탐지, 실데이터 문항 생성, 오늘의 뉴스 생성, 애널리스트 요약, 임베딩은 배치 파이프라인에서 미리 수행 후 DB·VectorDB에 저장 |
| 사람 검수 | 레슨과 도전 문항은 검수 완료 표시가 있는 것만 출제. 단어 문제는 검수 완료 여부와 관계없이 출제하고 검수 결과가 수정 필요·폐기인 것만 제외 |
| 조회 중심 서비스 | 서비스는 저장된 결과를 조회. 실시간 LLM 호출은 챗봇 답변과 커뮤니티 글·댓글 판별(심화, 1건 단위)로 한정 |
| 계층 독립성 | 수집·처리·서비스 계층을 독립 실행. 수집이 실패해도 서비스는 마지막으로 적재된 데이터로 동작 |
| 재실행 안전성 | 파이프라인 각 단계는 upsert로 적재해 재실행 시 중복 적재 없음 (`pipeline/run_all.py`) |
| 개인 데이터 최소화 | 체험 모드 데이터는 서버 세션(`sessions` 테이블)에만 보관하고 만료 시 삭제. 회원 기록은 로그인 사용자만 저장. 보유 수량·금액 미수집. 외부 LLM에는 챗봇 질문과 공개 문서, 커뮤니티 글·댓글 본문(심화)만 전송 |

## 2. 전체 구성도

```mermaid
flowchart LR
    subgraph SRC[외부 데이터]
        S1[DART OpenAPI<br/>재무제표·공시]
        S2[공공데이터포털<br/>주가·지수·기업정보]
        S3[KRX KIND<br/>관리종목·공시 접수 시각]
        S4[금융위·금감원·거래소<br/>정부·정책 보도자료]
        S5[한국은행 ECOS<br/>국고채 금리 예시]
        S6[FinanceDataReader<br/>상장폐지]
        S7[빅카인즈<br/>뉴스 엑셀 파일]
        S8[pykrx<br/>과거 수정주가·2015~2019 지수]
        S9[미래에셋증권 리서치<br/>애널리스트 의견 심화]
    end

    subgraph PIPE[배치 파이프라인 pipeline/]
        P1[collect<br/>수집]
        P2[process<br/>정제·mart 생성<br/>업종 대장주·급변일]
        P4[llm<br/>임베딩·오늘의 뉴스<br/>애널리스트 요약·커뮤니티 재판별 심화]
        P5[process<br/>도전 문항 생성<br/>정답 산출·자동 검사]
    end

    subgraph STORE[저장소]
        D1[(PostgreSQL<br/>raw · mart · 학습 · 사용자<br/>커뮤니티 심화)]
        D2[(pgvector<br/>public_docs)]
    end

    subgraph SVC[서비스]
        B1[Backend API<br/>FastAPI]
        F1[Frontend PWA<br/>학습·단어장·홈·도전 탭<br/>커뮤니티 탭 심화<br/>프로필·계정·플로팅 챗봇]
        A1[관리자 웹<br/>Streamlit admin/]
    end

    LLM[LLM API<br/>OpenAI]
    U((사용자))

    S1 & S2 & S3 & S4 & S5 & S6 & S7 & S8 & S9 --> P1 --> D1
    D1 --> P2 --> D1
    D1 --> P5 --> D1
    D1 --> P4
    P4 --> D1
    P4 --> D2
    P4 <--> LLM

    D1 <--> B1
    D2 <--> B1
    B1 <--> LLM
    B1 <--> F1
    U <--> F1
    A1 <--> D1

    subgraph EC2[AWS EC2 · Docker Compose]
        SVC
        STORE
    end
```

- 파이프라인은 상시 실행 컨테이너가 아닌 배치 작업. 실행 방법은 7장 참고
- 관리자 웹은 운영자 전용이며 Backend API를 거치지 않고 DB에 직접 연결 (tech_spec 6-10)
- 문항 생성(P5)이 만든 후보는 사람 검수 후 출제 대상이 됨

## 3. 구성요소

| 구성요소 | 디렉터리 | 역할 | 입력 | 출력 |
|---|---|---|---|---|
| 수집 | `pipeline/collect/` | 외부 API 호출, 크롤링, 원본 적재 | 외부 데이터 | `raw_*` 테이블 |
| 정제·지표 | `pipeline/process/` | 공시 본문·표 추출과 규칙 라벨, 업종 대장주와 업종 트렌드, 급변일 탐지, 수정주가 사건, 수료 보상 종목 목록, 용어 예문 추출, 레슨 구성 | `raw_*`, KRICS 업종 파일, `glossary` | `mart_disclosure_labels`, `stock_sectors`, `mart_sector_leaders`, `mart_sector_trend`, `mart_price_jumps`, `mart_price_adjust_events`, `reward_stock_options`, `learn_term_examples`, `learn_lessons` |
| 실데이터 문항 생성 (도전) | `pipeline/process/` | 문항 유형별 템플릿으로 후보·정답·오답 보기 생성, 자동 검사(정답 유일성, 보기 간 차이, 정답 노출 여부) | mart 테이블, `raw_prices`, `raw_financials` | `learn_questions` (검수 대기 상태) |
| LLM 처리 | `pipeline/llm/` | 학습 자료·공시·보도자료 청킹·임베딩, 오늘의 뉴스 카드·문제 생성, 애널리스트 업계 분석 요약(심화), 커뮤니티 글·댓글 주기 DB 스캔 재판별(심화) | `raw_disclosures`, `raw_press_releases`, `raw_analyst_opinions`, `learn_questions`, `glossary`, `community_posts`, `community_comments` | `public_docs`, `news_briefs`, `news_brief_questions`, `mart_analyst_summaries`, `community_moderations` |
| 머신러닝 1차 필터 (심화) | `pipeline/ml/`, `ml/models/` | 커뮤니티 판별 앞단에서 정상 글을 거르는 모델의 합성 데이터 생성·학습. 서비스 추론은 `backend/app/ml_filter.py` | 합성 글·댓글 | 모델 파일 (커밋하지 않음) |
| 파이프라인 실행 | `pipeline/run_all.py` | 주기별 단계 순차 실행 (`--schedule daily / weekly / community / news / local`) | - | `pipeline_runs`, 로그 파일 |
| Backend API | `backend/` | 오늘의 레슨·추가 학습 열림(하루 최대 4회), 단어 테스트 5문제 출제(틀린 단어 우선)·채점, 단어장, 도전 출제·채점, 진도·보상·수료·모의 계좌, 관심 종목, 업종 대장주 비교 조회, 오늘의 뉴스·업종 선택, 주간 리더보드, 애널리스트 의견·업종 관심도 조회(심화), 냥이 꾸미기 스토어·코인 지갑·코인 충전(결제 공급자 인터페이스), RAG 챗봇, 세션·계정 관리, 커뮤니티 글·댓글·좋아요·신고와 등록 시 금칙어·머신러닝·LLM 게시물 판별(심화) | DB, VectorDB, LLM API, 결제 대행사(후속) | JSON 응답 |
| Frontend | `frontend/` | PWA. 하단 탭 [학습](오늘의 레슨, 추가 학습, 수료 후 카드) [단어장] [홈](오늘의 뉴스, 관심 업종) [도전], 프로필(오른쪽 위 사람 아이콘. 학습 현황, 챕터 지도, 학습 기록, 모의 계좌, 관심 종목, [냥이 꾸미기] 버튼), 레슨(단어 카드·단어 테스트), 냥이 꾸미기(스토어·옷장)·코인 충전, 수료, 업종 대장주 비교, 계정(오른쪽 위 톱니바퀴 버튼, 로그인), 플로팅 챗봇. 심화 하단 탭 맨 오른쪽 [커뮤니티](전체·종목별 게시판, 글·댓글·좋아요·신고) | Backend API | 화면 |
| 관리자 웹 | `admin/` | Streamlit. 사용자 통계, 매출, 버그 제보, 문제은행 검수, 용어 사전, 빅카인즈 뉴스 업로드, 회원 계정, 커뮤니티 관리, 감사 기록 | DB, 빅카인즈 엑셀 | 화면, DB 수정 |
| 공통 | `shared/` | 용어 사전, 단어 문제·자료 세트 원본, 꾸미기 아이템·코인·배지 보상 값, 커뮤니티 금칙어·판별 기준, 상장 규정 기준값 | - | - |
| DB | `docker-compose.yml`의 `db` | PostgreSQL 16 + pgvector, Docker 볼륨 `db_data`로 영속화 | - | - |

## 4. 데이터 흐름

### 4-1. 배치 파이프라인

| 주기 (`--schedule`) | 단계 (`run_all.py` 기준) | 처리 내용 |
|---|---|---|
| 일 (`daily`) | `collect_prices`, `load_prices`, `collect_index`, `load_index` | 일별 주가·시가총액, KOSPI 지수 수집·적재 |
| 일 | `sector_trend` | 종목별 업종, 업종별 시가총액 상위 3종목, 1·3·6개월 변화율과 시장 대비 흐름 → `stock_sectors`, `mart_sector_leaders`, `mart_sector_trend` |
| 일 | `reward_options` | 업종별 시가총액 1위로 수료 보상 종목 목록 갱신 → `reward_stock_options` |
| 일 | `collect_press_fss`, `load_press`, `collect_press_crawl` | 금융감독원(보도자료 API, 소비자경보는 홈페이지), 금융위원회(홈페이지), 재정경제부·공정거래위원회(정책브리핑) 보도자료 |
| 일 | `collect_rates`, `load_rates` | 한국은행 ECOS 금리 |
| 일 | `collect_disclosures`, `load_disclosures`, `extract_disclosure_body` | 공시 목록·원문 수집, 본문 텍스트·표 추출 |
| 일 | `collect_analyst`, `load_analyst`, `summarize_analyst` | 애널리스트 의견 수집과 업계 분석 요약 (심화) |
| 일 | `embed_documents` | 용어 사전, 검수 완료 문항, 공시, 보도자료 청크 임베딩 → `public_docs` |
| 주 (`weekly`) | `collect_corp_codes`, `load_corp_codes`, `collect_corp_info`, `load_corp_info`, `collect_financials`, `load_financials` | 고유번호 목록, 기업기본정보, 재무제표·감사의견 |
| 주 | `scan_term_examples` | 공시·보도자료·뉴스에서 용어 예문 추출 → `learn_term_examples` |
| 30분 (`community`) | `scan_community` | 커뮤니티 글·댓글 재판별 (심화) |
| 매일 08:00 (`news`) | `build_news_briefs` | 오늘의 뉴스 카드와 문제 생성 → `news_briefs`, `news_brief_questions` |
| 국내 IP 환경 (`local`) | `collect_kind`, `collect_kind_managed_list`, `collect_delisting_audit`, `collect_press_krx` | 관리종목 지정 공시 이력·현재 목록, 상장폐지 종목 감사의견, 한국거래소 보도자료 |
| 수동 | `load_raw.py`(뉴스·용어 사전 등), `price_jumps.py`, `build_questions.py`, `word_questions.py`, `challenge_sets.py`, `lessons.py` | 빅카인즈 뉴스 일괄 적재(추가분은 관리자 웹 뉴스 업로드), 급변일 탐지(120거래일 변동성의 3배 이상), 도전 문항·단어 문제·자료 세트·레슨 적재 |

- 업종 대장주 비교 화면은 대상 종목을 뺀 상위 3종목이 필요해 `mart_sector_leaders` 대신 `stock_sectors`로 조회할 때 계산하고, 재무비율도 조회할 때 계산 (`backend/app/peers.py`)
- 종목 기준 정보(`corp_master`) 정리와 공시 LLM 분류·요약은 미구현. 위험 유형은 규칙 라벨(`disclosure_rule_labels.py`)과 사람 라벨 사용
- 문항은 이미 확정된 과거 데이터로만 정답을 정하고, 미래 예측 문항은 만들지 않음
- 수집 단계별 실패 로그를 남기고, 실패한 단계 이후의 mart는 직전 값 유지

### 4-2. 오늘의 레슨·단어 테스트와 추가 학습

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as Frontend
    participant B as Backend API
    participant DB as PostgreSQL

    U->>F: 학습 탭 진입
    F->>B: 진도 조회 (세션 또는 user_id)
    B->>DB: user_lesson_progress, user_words, user_learning 조회
    B-->>F: 오늘의 레슨(모든 레슨을 마쳤으면 남은 단어의 반복 레슨), 다시 나올 단어 수, 남은 추가 학습 횟수
    U->>F: 레슨 시작
    F->>B: 레슨 요청 (오늘의 레슨 또는 추가 학습)
    B->>B: 추가 학습이면 오늘의 레슨 완료 여부와 오늘 추가 학습 횟수(4회 미만) 확인
    B->>DB: 레슨 단어 5개를 user_words에 '테스트 전'으로 추가
    B->>DB: 테스트 5문제 구성: ① 어제까지 틀린 문항 그대로(틀린 날 오래된 순)<br/>② 복습할 날이 된 맞힌 단어(최대 2개)의 다른 문항<br/>③ 아직 테스트하지 않은 단어(배운 순)의 문항 중 예상 정답 확률이 목표에 가장 가까운 1개
    B->>DB: user_lesson_progress 시작 기록 (출제 5문제 고정), 출제 문항의 단어 카드 조회
    B-->>F: 단어 카드 5장, 테스트 5문제 (정답 제외)
    U->>F: 응답 제출
    B->>B: 채점, 맞힌 단어는 '맞힘', 틀린 단어는 '다시 나올 예정'(다음 날부터 출제)<br/>경험치·주 5회 목표 계산
    B->>B: 챕터 레슨을 모두 완료하면 도전 유형 열림, 1·2장을 모두 완료하면 3장 열림, 1~3장 모두 완료하면 수료 처리
    B->>DB: user_lesson_progress, user_words, user_learning 저장 (로그인 사용자)
    B-->>F: 결과, 문항별 정답·해설, 다시 나올 단어, 남은 추가 학습 횟수
```

- 체험 모드는 같은 흐름을 서버 세션(`sessions` 테이블)에 임시 기록하고 사용자 테이블에는 저장하지 않음

### 4-3. RAG 챗봇 질의

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as Frontend (플로팅 챗봇)
    participant B as Backend API
    participant V as pgvector
    participant L as LLM API

    U->>F: 질문
    F->>B: 질문 (세션 쿠키)
    B->>B: 로그인·문제 풀이 중 여부·일일 질문 수 확인
    B->>L: 질문 분류 (매매 권유 / 앱 사용법 / 무관 / 개념·사실)
    L-->>B: 분류 결과
    B->>B: 매매 권유는 거절 후 근거만 정리, 앱 사용법·무관은 고정 문구
    B->>V: 질문 임베딩으로 public_docs 검색 (source_type, corp_code, published_at)
    B->>B: 결과 재정렬 (완료한 챕터 학습 자료 가중), 유사도 기준 미만이면 근거 없음 처리
    B->>L: 질문 + 번호 붙인 근거 청크
    L-->>B: 답변
    B->>B: 근거 번호 인용 확인, 냥이 말투 적용
    B-->>F: 답변 + 출처 카드 [학습 자료] [공시] [보도자료]
    F->>B: (근거 없음일 때 선택) 일반 정보 찾아보기
    B->>L: 웹 검색 답변 요청
    B-->>F: 답변 + 출처 카드 [웹 검색]
```

- 챗봇 답변은 다시 RAG 자료로 저장하지 않음 (순환 오염 방지)
- 사용자별 일일 요청 수 제한 (`LLM_DAILY_REQUEST_LIMIT`)

## 5. 저장 구조

| 계층 | 저장 위치 | 대상 |
|---|---|---|
| raw | PostgreSQL | `raw_corp_codes`, `raw_corp_info`, `raw_financials`, `raw_audit_opinions`, `raw_disclosures`, `raw_kind_managed`, `raw_market_actions`, `raw_delisting`, `raw_prices`, `raw_indicators`, `raw_press_releases`, `raw_news`, `raw_analyst_opinions`(심화). 모두 `source`, `collected_at` 컬럼과 기본 키 |
| mart | PostgreSQL | `corp_master`(미적재), `mart_disclosure_labels`, `mart_sector_leaders`, `mart_price_jumps`, `mart_price_adjust_events`, `mart_sector_trend`, `stock_sectors`(KRICS 업종 대응표), `mart_analyst_summaries`(심화), `news_briefs` |
| 학습 콘텐츠 | PostgreSQL | `learn_chapters`, `learn_lessons`, `learn_lesson_words`(레슨별 단어 5개), `glossary`(용어 사전 = 단어, 단어 카드), `learn_questions`(단어 문제·도전 문항, 정답·해설·정답 근거·검수 여부), `learn_question_stats`(문항 점수), `learn_challenge_sets`(자료 세트), `learn_term_examples`·`learn_example_scans`(용어 예문), `news_brief_questions`(오늘의 문제), `reward_stock_options`, `store_items`(꾸미기 아이템, `shared/store_items.json`에서 동기화) |
| 사용자 | PostgreSQL | `users`, `user_watchlist`(관심 종목), `user_lesson_progress`, `user_words`(단어장·틀린 단어 재출제), `user_word_answers`(답안 기록), `user_challenge_attempts`(도전 풀이), `user_skill`(사용자 점수), `user_learning`, `weekly_points`(리더보드), `user_news_answers`, `user_sector_prefs`·`user_sector_signals`(업종 개인화), `llm_usage`, `login_attempts`, `user_activity_days`, `user_mock_holdings`, `user_wallets`·`coin_ledger`(코인 잔액·원장), `user_items`·`user_equipped`(꾸미기 보유·착용), `coin_orders`(충전 주문). 로그인 사용자만 |
| 커뮤니티 (심화) | PostgreSQL | `community_posts`, `community_comments`, `community_likes`, `community_reports`, `community_moderations`(판별 기록). 읽기·쓰기는 수료 또는 2주 연속 배지가 있는 사용자만, RAG 자료로 임베딩하지 않음 |
| 공용 문서 | pgvector `public_docs` | 학습 자료·공시·보도자료 청크. 메타데이터 `source_type`, `chapter_no`, `corp_code`, `published_at`, `title`, `url`. 사용자 데이터는 임베딩하지 않음 |
| 관리자·운영 | PostgreSQL | 관리자 계정·감사 기록, 버그 제보, 문항 신고, 탈퇴 설문, `pipeline_runs`(배치 실행 기록) |
| 체험 모드 | 서버 세션 (`sessions`) | 체험 레슨 기록(1회), 체험한 단어 5개. 세션 종료·만료 시 삭제 (챗봇은 로그인 사용자만) |

- 상세 컬럼 정의는 `docs/schema.sql`에서 관리

## 6. 보안·개인정보

| 항목 | 방식 |
|---|---|
| 계정 | 닉네임 + 비밀번호 해시. 이메일·실명·전화번호 미수집 |
| 세션 | 무작위 토큰 쿠키(`HttpOnly`·`SameSite=Lax`)와 토큰 해시로 찾는 서버 세션(`sessions`). 변경 요청은 `Origin` 허용 주소만 |
| 데이터 격리 | 사용자 테이블 조회 시 세션의 `user_id`를 서버에서 필터로 강제. 클라이언트가 보낸 `user_id`는 사용하지 않음 |
| 외부 LLM 전송 범위 | 챗봇 질문과 근거 문서 청크(학습 자료·공시·보도자료), 커뮤니티 글·댓글 본문(심화), 오늘의 뉴스 생성용 업종명·용어 목록만. 닉네임·학습 기록·관심 종목 목록 미전송 |
| 회원탈퇴 | 로그인 사용자 요청 시 학습 기록·단어장·도전 기록·보상·관심 종목·계정 행을 함께 삭제 (T-23). 내 커뮤니티 글·댓글·좋아요·신고도 함께 삭제 |
| 비밀 값 | API 키·DB 계정은 `.env`에만 보관하고 커밋하지 않음 (`.env.example` 참고) |
| 투자 권유 차단 | 챗봇 매매 권유 질문 거절(LLM 분류 + 규칙), 매매 판단 유도 문항 금지, 화면 면책 문구. 심화 커뮤니티의 투자 권유 글은 판별 기록을 남겨 관리자 웹에서 모니터링 |
| 채점 무결성 | 정답·해설은 응답 제출 후에만 내려보내고, 채점은 서버에서 수행 |

## 7. 배포 구성

```mermaid
flowchart TB
    U((사용자 브라우저·PWA)) -->|HTTPS 443| FE

    subgraph EC2[AWS EC2]
        subgraph DC[Docker Compose]
            FE[frontend<br/>nginx :80·:443]
            BE[backend<br/>:8000]
            DB[(db<br/>pgvector/pgvector:pg16<br/>:5432)]
            AD[admin<br/>Streamlit 127.0.0.1:8502]
        end
        VOL1[[볼륨 db_data]]
        JOB[파이프라인 배치<br/>run_all.py]
    end

    FE --> BE
    BE --> DB
    DB --- VOL1
    AD --> DB
    JOB --> DB
    BE --> LLM[LLM API]
    JOB --> EXT[외부 데이터 API]
```

| 항목 | 내용 |
|---|---|
| 실행 단위 | `docker compose --profile app up -d`로 frontend, backend, db 실행. 배치는 `docker compose --profile batch run --rm pipeline`(EC2 cron), 관리자 웹은 `admin` 프로필 |
| 재시작 정책 | 상시 서비스 `restart: unless-stopped`. SSH 종료 후에도 유지 |
| 영속화 | DB(벡터 포함) 데이터는 Docker 볼륨에 저장 |
| 외부 노출 | frontend 포트만 보안 그룹에서 개방 (현재 80, HTTPS 적용 후 443 추가). backend·db 포트는 외부 미개방 |
| HTTPS | PWA 설치와 서비스 워커는 HTTPS에서만 동작. 도메인과 TLS 인증서를 nginx에 적용 (도메인 미정) |
| 환경변수 | backend·pipeline은 `.env`를 `env_file`로 읽음. db·admin은 DB 변수만, frontend는 전달하지 않음 |
| 데이터 이전 | 과거 3년치 뉴스 적재·용어 추출, 임베딩 등 고부하 작업은 로컬에서 사전 수행 후 결과를 EC2로 이전 |
| 일정 | 5주차 로컬 `docker compose` 전체 동작, 6주차 EC2 배포 |

## 8. 미확정 사항

| 항목 | 현재 상태 | 영향 범위 |
|---|---|---|
| 청킹 전략 | 900자·겹침 150자로 적용 중. 질문 세트로 검색 적중률을 비교해 조정 | 검색 품질 |
| 문항 검수 운영 | 검수 담당과 주간 검수 분량 미정 | 단어별 문제 수, 도전 유형별 출제 가능 문항 수 |
| EC2 사양 | 6주차 제공 | 배치 실행 시간, 동시 접속 |
| 배포 도메인·HTTPS 인증서 | 미정 | PWA 설치, 서비스 워커 |
