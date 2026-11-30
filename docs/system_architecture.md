# 시스템 아키텍처

- 근거 문서: `docs/guide/기획안_스톡냥이_v4.md`, `docs/guide/종합프로젝트_가이드_데이터기반_의사결정지원_서비스.md`, `docs/repo_structure.md`, `docker-compose.yml`
- 기획안 v4가 팀 논의용 기획안이므로 이 문서도 초안. 미확정 항목은 8장에 별도 정리

## 1. 설계 원칙

| 원칙 | 내용 |
|---|---|
| 사전 처리 | 외부 데이터 수집, 재무 위험 모델 추론, 주가 변동 위험 계산, 공시 LLM 분류·요약, 뉴스 감성 분류·공포지수 계산, 업종 대장주 선정, 급변일 탐지, 실데이터 문항 생성, 임베딩은 배치 파이프라인에서 미리 수행 후 DB·VectorDB에 저장 |
| 사람 검수 | 단어 카드·단어 문제와 실데이터 문항은 검수 완료 표시가 있는 것만 출제 |
| 조회 중심 서비스 | 서비스는 저장된 결과를 조회. 실시간 LLM 호출은 종합평가 리포트 생성과 챗봇 답변으로 한정 |
| 계층 독립성 | 수집·처리·서비스 계층을 독립 실행. 수집이 실패해도 서비스는 마지막으로 적재된 데이터로 동작 |
| 재실행 안전성 | 파이프라인 각 단계는 upsert로 적재해 재실행 시 중복 적재 없음 (`pipeline/run_all.py`) |
| 두 축 분리 | 종합평가에서 재무 위험(ML)과 주가 변동 위험(계산 지표)을 별도 테이블·별도 등급으로 관리하고 합산 점수를 만들지 않음 |
| 개인 데이터 최소화 | 체험 모드 데이터는 세션에만 보관. 로그인 사용자만 DB 저장. 외부 LLM에는 비중(%)과 위험 요인만 전송 |

## 2. 전체 구성도

```mermaid
flowchart LR
    subgraph SRC[외부 데이터]
        S1[DART OpenAPI<br/>재무제표·공시]
        S2[공공데이터포털<br/>주가·기업정보]
        S3[KRX KIND<br/>관리종목·시장조치]
        S4[금융위·금감원·거래소<br/>정부·정책 보도자료]
        S5[한국은행 ECOS<br/>국고채 금리]
        S6[FinanceDataReader<br/>KOSPI·상장폐지]
        S7[빅카인즈<br/>주간 뉴스 파일]
    end

    subgraph PIPE[배치 파이프라인 pipeline/ · ml/]
        P1[collect<br/>수집]
        P2[process<br/>정제·계정 매핑·mart 생성<br/>주가 변동 위험 지표·공포지수<br/>업종 대장주·급변일]
        P3[ml/src<br/>재무 위험 추론·확률 보정·SHAP]
        P4[llm<br/>공시 분류·요약·뉴스 감성 분류<br/>단어 카드·문항 초안·임베딩]
        P5[process<br/>심화학습 문항 생성<br/>정답 산출·자동 검사]
    end

    subgraph STORE[저장소]
        D1[(PostgreSQL<br/>raw · mart · 학습 · 사용자)]
        D2[(pgvector<br/>public_docs · user_docs)]
    end

    subgraph SVC[서비스]
        B1[Backend API<br/>FastAPI]
        F1[Frontend<br/>학습·단어장·심화학습·평가 비교·플로팅 챗봇]
    end

    LLM[LLM API<br/>OpenAI · Gemini]
    U((사용자))

    S1 & S2 & S3 & S4 & S5 & S6 & S7 --> P1 --> D1
    D1 --> P2 --> D1
    D1 --> P3 --> D1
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

    subgraph EC2[AWS EC2 · Docker Compose]
        SVC
        STORE
    end
```

- 파이프라인은 상시 실행 컨테이너가 아닌 배치 작업. 실행 위치는 8장 참고
- 문항 생성(P5)이 만든 후보는 사람 검수 후 출제 대상이 됨

## 3. 구성요소

| 구성요소 | 디렉터리 | 역할 | 입력 | 출력 |
|---|---|---|---|---|
| 수집 | `pipeline/collect/` | 외부 API 호출, 크롤링, 원본 적재 | 외부 데이터 | `raw_*` 테이블 |
| 정제·지표 | `pipeline/process/` | 계정과목 표준화, 업종 평균, 기업-시점별 변수 생성, 주가 변동 위험 지표·등급 계산, 공포지수 계산, 업종 대장주 선정, 급변일 탐지 | `raw_*`, `mart_news_sentiment`, `mart_disclosure_labels` | `mart_features`, `mart_market_risk`, `mart_fear_index`, `mart_sector_leaders`, `mart_price_jumps` |
| 실데이터 문항 생성 (심화학습) | `pipeline/process/` | 문항 유형별 템플릿으로 후보·정답·오답 보기 생성, 자동 검사(정답 유일성, 보기 간 차이, 정답 노출 여부) | mart 테이블 | `learn_questions` (검수 대기 상태) |
| 재무 위험 모델 | `ml/src/` | 연 1회 학습, 주 1회 추론, 확률 보정, 등급 변환, 규칙 덮어쓰기, SHAP 요인 추출 | `mart_features`, 시장조치 | `mart_fin_risk`, `ml/models/` |
| LLM 처리 | `pipeline/llm/` | 공시 위험 유형 분류·3줄 요약·공시 분위기, 뉴스 감성 분류, 단어 카드·단어 문제·문항 초안 생성, 학습 자료·공시·보도자료 청킹·임베딩 | `raw_disclosures`, `raw_press_releases`, `raw_news`, `learn_lessons`, `glossary` | `mart_disclosure_labels`, `mart_news_sentiment`, `public_docs` |
| 파이프라인 실행 | `pipeline/run_all.py` | 위 단계 순차 실행 | - | - |
| Backend API | `backend/` | 오늘의 레슨·추가 학습 열림(하루 최대 4회), 단어 테스트 5문제 출제(틀린 단어 우선)·채점, 단어장, 심화학습 출제·채점, 진도·보상·수료·모의 계좌, 종목 입력, 맞춤 문제, 포트폴리오 지표 계산, 종합평가 리포트 생성·검증, 자가 평가 비교, RAG 챗봇, 세션·계정 관리 | DB, VectorDB, LLM API | JSON 응답 |
| Frontend | `frontend/` | 홈(오늘의 레슨, 다시 나올 단어 수, 남은 추가 학습 횟수, 진도, 공포지수), 레슨(단어 카드·단어 테스트), 단어장, 심화학습, 수료·모의 계좌, 종목 입력, 업종 대장주 비교, 자가 평가·종합평가 비교, 플로팅 챗봇, 로그인 | Backend API | 화면 |
| 공통 | `shared/` | 공통 스키마, 설정, 용어 사전, 등급·공포지수·문항 기준값, 상장 규정 기준값 | - | - |
| DB | `docker-compose.yml`의 `db` | PostgreSQL 16 + pgvector, Docker 볼륨 `db_data`로 영속화 | - | - |

## 4. 데이터 흐름

### 4-1. 배치 파이프라인

| 순서 | 단계 (`run_all.py` 기준) | 주기 | 처리 내용 |
|---|---|---|---|
| 1 | `collect_dart` | 일 (재무제표는 분기) | 재무제표, 공시 목록·원문 수집 |
| 2 | `collect_kind` | 일 | 관리종목·상장폐지 사유, 시장조치, 거래정지 이력 수집 |
| 3 | `collect_prices` | 일 | 일별 주가·시가총액, KOSPI 지수 수집 |
| 4 | `collect_press` | 일 | 금융위원회(금융위원회 홈페이지), 재정경제부·공정거래위원회(정책브리핑), 금융감독원(보도자료 API, 소비자경보는 홈페이지), 한국거래소(홈페이지) 보도자료 수집 |
| 5 | `build_mart_features` | 주 | 재무비율, 업종 평균(t 시점까지 공시된 기업만), 상장 규정 근접도, 공시 이벤트 변수, Merton 부도거리 |
| 6 | `price_risk` | 주 | 변동성(120거래일 일별 수익률 표준편차), 하락 변동성, MDD, 베타, 거래대금, 시장조치 반영 → 5단계 등급 |
| 7 | `score_financial_risk` | 주 (학습은 연 1회) | 보정 확률 → 4단계 등급, 규칙 덮어쓰기, 여유 구간 적용, 모델 버전 기록 |
| 8 | `classify_disclosures` | 일 | 위험 유형 분류·요약·공시 분위기 (LLM) |
| 9 | `load_bigkinds` | 주 (토요일 결산 전) | 담당자가 빅카인즈에서 내려받은 1주치 엑셀(검색어 `코스피`)을 `raw_news`에 적재. 과거 3년치는 1회 적재 |
| 10 | `classify_news` | 주 | 분석제외 기사 제외, "기관" 컬럼으로 종목 연결, 긍정·중립·부정 분류 → `mart_news_sentiment` |
| 11 | `fear_index` | 주 (토요일 결산) | 시장 순부정 비율의 과거 분포 백분위 점수, 종목별 주간 뉴스 분위기, 종목별 최근 4주 공시 분위기 → `mart_fear_index` |
| 12 | `sector_leaders` | 주 (토요일 결산) | 업종별 시가총액 상위 종목과 1·6개월 수익률 → `mart_sector_leaders` |
| 13 | `price_jumps` | 주 | 일 수익률 절댓값이 120거래일 변동성의 3배 이상인 급변일 탐지, 시장 전체 급변일·분할·병합일 제외, 원인 후보 위험 공시 연결 → `mart_price_jumps` |
| 14 | `build_questions` | 주 | 심화학습 문항 유형별 후보·정답·오답 보기 생성, 자동 검사, 검수 대기 상태로 `learn_questions` 적재. 수료 사용자 보유·관심 종목 맞춤 문항 후보 생성 |
| 15 | `embed_documents` | 일 | 학습 자료(검수 완료 단어 카드·용어 사전), 위험 유형 공시, 보도자료 청크 임베딩 → `public_docs` |

- 모든 변수는 공시일 기준으로 정렬해 t 시점 이전 정보만 사용 (라벨 누수 방지)
- 수집 단계별 실패 로그를 남기고, 실패한 단계 이후의 mart는 직전 값 유지

### 4-2. 오늘의 레슨·단어 테스트와 추가 학습

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as Frontend
    participant B as Backend API
    participant DB as PostgreSQL

    U->>F: 홈 진입
    F->>B: 진도 조회 (세션 또는 user_id)
    B->>DB: user_lesson_progress, user_words, user_learning 조회
    B-->>F: 오늘의 레슨, 다시 나올 단어 수, 남은 추가 학습 횟수, 연속 학습일
    U->>F: 레슨 시작
    F->>B: 레슨 요청 (오늘의 레슨 또는 추가 학습)
    B->>B: 추가 학습이면 오늘의 레슨 완료 여부와 오늘 추가 학습 횟수(4회 미만) 확인
    B->>DB: 레슨 단어 5개 카드 조회, user_words에 '테스트 전'으로 추가
    B->>DB: 테스트 5문제 구성: ① 어제까지 틀린 단어(틀린 날 오래된 순)<br/>② 아직 테스트하지 않은 단어(배운 순)<br/>단어마다 앞에서 내지 않은 검수 완료 문제 우선
    B->>DB: user_lesson_progress 시작 기록 (출제 5문제 고정)
    B-->>F: 단어 카드 5장, 테스트 5문제 (정답 제외)
    U->>F: 응답 제출
    B->>B: 채점, 맞힌 단어는 '맞힘', 틀린 단어는 '다시 나올 예정'(다음 날부터 출제)<br/>경험치·연속 학습일 계산
    B->>B: 챕터 레슨을 모두 완료하면 다음 챕터와 심화학습 유형 열림, 1~4장 모두 완료하면 수료 처리
    B->>DB: user_lesson_progress, user_words, user_learning 저장 (로그인 사용자)
    B-->>F: 결과, 문항별 정답·해설, 다시 나올 단어, 남은 추가 학습 횟수
```

- 체험 모드는 같은 흐름을 세션 메모리로 처리하고 DB에 저장하지 않음

### 4-3. 포트폴리오 자가 평가와 종합평가 비교

```mermaid
sequenceDiagram
    actor U as 사용자 (수료)
    participant F as Frontend
    participant B as Backend API
    participant DB as PostgreSQL
    participant L as LLM API

    U->>F: 보유·관심 종목 입력 (또는 CSV)
    F->>B: 포트폴리오 전송
    B->>B: 수량 → 비중(%) 변환 (관심 종목만 있으면 같은 비중)
    B-->>F: 자가 평가 화면용 원자료 (차트, 업종, 최근 공시, 재무 요약)
    U->>F: 항목별 자가 평가 제출
    F->>B: 자가 평가 전송
    B->>DB: 종목별 mart_fin_risk, mart_market_risk,<br/>mart_disclosure_labels 조회
    B->>B: 포트폴리오 지표 계산<br/>(위험 노출 비중, HHI, 변동성·MDD·베타, 상관)
    B->>L: 지표 JSON + 종목 위험 요인만 전송
    L-->>B: 종합평가 문장
    B->>B: 수치 일치 검증, 금칙어 필터<br/>(실패 시 재생성 또는 템플릿 문장)
    B->>B: 자가 평가와 서비스 평가 항목별 비교, 복습 챕터 연결
    B-->>F: 종합평가·리포트·비교 결과
    opt 로그인 사용자
        B->>DB: user_portfolios, user_reports, user_self_assessments 저장
        B->>B: 리포트 임베딩 → user_docs (user_id 메타데이터)
    end
```

- LLM 호출이 실패해도 지표·비교 결과는 정상 표시하고 리포트 영역에만 재시도 안내 (T-24)

### 4-4. RAG 챗봇 질의

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as Frontend (플로팅 챗봇)
    participant B as Backend API
    participant V as pgvector
    participant L as LLM API

    U->>F: 질문
    F->>B: 질문 + 세션 식별자
    B->>B: 매매 권유 질문 판별 → 해당 시 거절, 관련 레슨 안내
    B->>B: 챕터·종목·기간 추출 → 메타데이터 필터 생성
    B->>V: public_docs 검색 (source_type, chapter, corp_code, published_at)<br/>학습한 챕터 자료 가중치
    alt 로그인 사용자
        B->>V: user_docs 검색 (서버에서 user_id 필터 강제)
    end
    B->>B: 결과 병합·재정렬, 유사도 기준 미만이면 거절
    B->>L: 질문 + 근거 청크
    L-->>B: 답변
    B->>B: 사실 주장의 공식 원문 인용 확인
    B-->>F: 답변 + 출처 카드 [학습 자료] [공시] [보도자료] [내 평가 리포트(AI 생성)]
```

- 챗봇 답변은 다시 RAG 자료로 저장하지 않음 (순환 오염 방지)
- 사용자별 일일 요청 수 제한 (`LLM_DAILY_REQUEST_LIMIT`)

## 5. 저장 구조

| 계층 | 저장 위치 | 대상 |
|---|---|---|
| raw | PostgreSQL | `raw_financials`, `raw_disclosures`, `raw_prices`, `raw_delisting`, `raw_press_releases`, `raw_news`. 모두 `source`, `collected_at` 컬럼과 UNIQUE 키 |
| mart | PostgreSQL | `mart_features`, `mart_fin_risk`, `mart_market_risk`, `mart_disclosure_labels`, `mart_news_sentiment`, `mart_fear_index`, `mart_sector_leaders`, `mart_price_jumps` |
| 학습 콘텐츠 | PostgreSQL | `learn_chapters`, `learn_lessons`, `learn_lesson_words`(레슨별 단어 5개), `glossary`(용어 사전 = 단어, 단어 카드), `learn_questions`(단어 문제·심화학습 문항·맞춤 문항, 정답·해설·정답 근거·검수 여부), `reward_stock_options` |
| 사용자 | PostgreSQL | `users`, `user_portfolios`(보유·관심 구분), `user_lesson_progress`, `user_words`(단어장·틀린 단어 재출제), `user_deep_attempts`(심화학습 풀이), `user_learning`, `user_mock_holdings`, `user_reports`, `user_self_assessments`. 로그인 사용자만 |
| 공용 문서 | pgvector `public_docs` | 학습 자료·공시·보도자료 청크. 메타데이터 `source_type`, `chapter`, `corp_code`, `published_at`, `title`, `url` |
| 개인 문서 | pgvector `user_docs` | 로그인 사용자 리포트 청크. 메타데이터 `user_id`, `generated_by` 필수 |
| 체험 모드 | 서버 세션 | 체험 레슨 기록(1회), 체험한 단어 5개, 챗봇 대화. 세션 종료·만료 시 삭제 |
| 모델 | `ml/models/` (git 미포함) | 학습된 재무 위험 모델, 보정기. 버전은 `mart_fin_risk`에 기록 |

- 상세 컬럼 정의는 `docs/schema.sql`에서 관리

## 6. 보안·개인정보

| 항목 | 방식 |
|---|---|
| 계정 | 닉네임 + 비밀번호 해시. 이메일·실명·전화번호 미수집 |
| 세션 | `SESSION_SECRET_KEY`로 서명한 서버 세션 |
| 데이터 격리 | `user_docs`·사용자 테이블 조회 시 세션의 `user_id`를 서버에서 필터로 강제. 클라이언트가 보낸 `user_id`는 사용하지 않음 (T-31) |
| 외부 LLM 전송 범위 | 비중(%), 지표 JSON, 종목 위험 요인만. 수량·금액·닉네임·자가 평가 근거 미전송 |
| 데이터 삭제 | 로그인 사용자 요청 시 DB 행과 `user_docs` 벡터를 함께 삭제 (T-32) |
| 비밀 값 | API 키·DB 계정은 `.env`에만 보관하고 커밋하지 않음 (`.env.example` 참고) |
| 투자 권유 차단 | 리포트 금칙어 필터, 챗봇 매매 권유 질문 거절, 매매 판단 유도 문항 금지, 화면 면책 문구 |
| 채점 무결성 | 정답·해설은 응답 제출 후에만 내려보내고, 채점은 서버에서 수행 |

## 7. 배포 구성

```mermaid
flowchart TB
    U((사용자 브라우저)) -->|HTTP 80| FE

    subgraph EC2[AWS EC2]
        subgraph DC[Docker Compose]
            FE[frontend<br/>:80]
            BE[backend<br/>:8000]
            DB[(db<br/>postgres:16 + pgvector<br/>:5432)]
        end
        VOL1[[볼륨 db_data]]
        JOB[파이프라인 배치<br/>run_all.py]
    end

    FE --> BE
    BE --> DB
    DB --- VOL1
    JOB --> DB
    BE --> LLM[LLM API]
    JOB --> EXT[외부 데이터 API]
```

| 항목 | 내용 |
|---|---|
| 실행 단위 | `docker compose --profile app up -d`로 frontend, backend, db 실행. 배치는 `docker compose run --rm pipeline` |
| 재시작 정책 | 상시 서비스 `restart: unless-stopped`. SSH 종료 후에도 유지 |
| 영속화 | DB(벡터 포함) 데이터는 Docker 볼륨에 저장 |
| 외부 노출 | frontend 포트만 보안 그룹에서 개방. backend·db 포트는 외부 미개방 |
| 환경변수 | 각 컨테이너는 `.env`를 `env_file`로 읽음 |
| 데이터 이전 | 모델 학습 등 고부하 작업은 로컬에서 사전 수행 후 결과를 EC2로 이전 |
| 일정 | 5주차 로컬 `docker compose` 전체 동작, 6주차 EC2 배포 |

## 8. 미확정 사항

| 항목 | 현재 상태 | 영향 범위 |
|---|---|---|
| 임베딩 모델 | 후보 2개 비교 예정 (차원 1536 고정) | 검색 품질, 비용 |
| 뉴스 감성 분류 방식 | 미정 (LLM 또는 금융 특화 한국어 분류 모델, 표본 비교 후 선정) | 공포지수 품질, 비용, pipeline 컨테이너 크기 |
| 빅카인즈 주간 다운로드 운영 | 담당자·요일 미정 | 공포지수, 2장 문항 갱신 |
| 빅카인즈 키워드·제목의 문항 제시 | 이용 조건 확인 필요 | 2장 문항 제시 자료 |
| 문항 검수 운영 | 검수 담당과 주간 검수 분량 미정 | 단어별 문제 수, 심화학습 유형별 출제 가능 문항 수 |
| 네이버 뉴스 검색 활용 범위 | 이용약관상 저장·가공 금지라 backend가 조회 시 제목·링크만 표시 | 최근 기사 링크 표시 |
| EC2 사양 | 6주차 제공 | 배치 실행 시간, 동시 접속 |
