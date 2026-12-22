# 시스템 아키텍처

- 근거 문서: `docs/guide/기획안_스톡냥이_v4.md`, `docs/guide/종합프로젝트_가이드_데이터기반_의사결정지원_서비스.md`, `docs/repo_structure.md`, `docker-compose.yml`
- 기획안 v4가 팀 논의용 기획안이므로 이 문서도 초안. 미확정 항목은 8장에 별도 정리

## 1. 설계 원칙

| 원칙 | 내용 |
|---|---|
| 사전 처리 | 외부 데이터 수집, 종목 기준 정보 정리, 공시 LLM 분류·요약, 업종 대장주 선정, 급변일 탐지, 실데이터 문항 생성, 임베딩은 배치 파이프라인에서 미리 수행 후 DB·VectorDB에 저장 |
| 사람 검수 | 단어 카드·단어 문제와 실데이터 문항은 검수 완료 표시가 있는 것만 출제 |
| 조회 중심 서비스 | 서비스는 저장된 결과를 조회. 실시간 LLM 호출은 챗봇 답변과 커뮤니티 글·댓글 판별(심화, 1건 단위)로 한정 |
| 계층 독립성 | 수집·처리·서비스 계층을 독립 실행. 수집이 실패해도 서비스는 마지막으로 적재된 데이터로 동작 |
| 재실행 안전성 | 파이프라인 각 단계는 upsert로 적재해 재실행 시 중복 적재 없음 (`pipeline/run_all.py`) |
| 개인 데이터 최소화 | 체험 모드 데이터는 세션에만 보관. 로그인 사용자만 DB 저장. 보유 수량·금액 미수집. 외부 LLM에는 챗봇 질문과 공개 문서, 커뮤니티 글·댓글 본문(심화)만 전송 |

## 2. 전체 구성도

```mermaid
flowchart LR
    subgraph SRC[외부 데이터]
        S1[DART OpenAPI<br/>재무제표·공시]
        S2[공공데이터포털<br/>주가·지수·기업정보]
        S3[KRX KIND<br/>관리종목·시장조치]
        S4[금융위·금감원·거래소<br/>정부·정책 보도자료]
        S5[한국은행 ECOS<br/>국고채 금리 예시]
        S6[FinanceDataReader<br/>상장폐지]
        S7[빅카인즈<br/>과거 뉴스 파일 1회]
        S8[pykrx<br/>과거 수정주가·2015~2019 지수]
    end

    subgraph PIPE[배치 파이프라인 pipeline/]
        P1[collect<br/>수집]
        P2[process<br/>정제·mart 생성<br/>업종 대장주·급변일]
        P4[llm<br/>공시 분류·요약<br/>단어 카드·문항 초안·임베딩]
        P5[process<br/>도전 문항 생성<br/>정답 산출·자동 검사]
    end

    subgraph STORE[저장소]
        D1[(PostgreSQL<br/>raw · mart · 학습 · 사용자<br/>커뮤니티 심화)]
        D2[(pgvector<br/>public_docs)]
    end

    subgraph SVC[서비스]
        B1[Backend API<br/>FastAPI]
        F1[Frontend PWA<br/>학습·단어장·도전·프로필 탭<br/>커뮤니티 탭 심화<br/>계정·플로팅 챗봇]
    end

    LLM[LLM API<br/>OpenAI]
    U((사용자))

    S1 & S2 & S3 & S4 & S5 & S6 & S7 & S8 --> P1 --> D1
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
| 정제·지표 | `pipeline/process/` | 계정과목 표준화, 종목 기준 정보, 업종 대장주 선정, 급변일 탐지 | `raw_*`, `mart_disclosure_labels` | `corp_master`, `mart_sector_leaders`, `mart_price_jumps` |
| 실데이터 문항 생성 (도전) | `pipeline/process/` | 문항 유형별 템플릿으로 후보·정답·오답 보기 생성, 자동 검사(정답 유일성, 보기 간 차이, 정답 노출 여부) | mart 테이블 | `learn_questions` (검수 대기 상태) |
| LLM 처리 | `pipeline/llm/` | 공시 위험 유형 분류·3줄 요약, 단어 카드·단어 문제·문항 초안 생성, 학습 자료·공시·보도자료 청킹·임베딩, 커뮤니티 글·댓글 주기 DB 스캔 재판별(심화) | `raw_disclosures`, `raw_press_releases`, `raw_news`, `learn_lessons`, `glossary`, `community_posts`, `community_comments` | `mart_disclosure_labels`, `public_docs`, `community_moderations` |
| 파이프라인 실행 | `pipeline/run_all.py` | 위 단계 순차 실행 | - | - |
| Backend API | `backend/` | 오늘의 레슨·추가 학습 열림(하루 최대 4회), 단어 테스트 5문제 출제(틀린 단어 우선)·채점, 단어장, 도전 출제·채점, 진도·보상·수료·모의 계좌, 관심 종목, 업종 대장주 비교 조회, 냥이 꾸미기 스토어·코인 지갑·코인 충전(결제 공급자 인터페이스), RAG 챗봇, 세션·계정 관리, 커뮤니티 글·댓글·좋아요·신고와 등록 시 LLM 게시물 판별(심화) | DB, VectorDB, LLM API, 결제 대행사(후속) | JSON 응답 |
| Frontend | `frontend/` | PWA. 하단 탭 [홈](오늘의 뉴스, 오늘의 레슨, 추가 학습, 수료 후 카드) [단어장] [도전] [프로필](학습 현황, 챕터 지도, 학습 기록, 모의 계좌, 관심 종목, [냥이 꾸미기] 버튼), 레슨(단어 카드·단어 테스트), 냥이 꾸미기(스토어·옷장)·코인 충전, 수료, 업종 대장주 비교, 계정(오른쪽 위 톱니바퀴 버튼, 로그인), 플로팅 챗봇. 심화 구현 시 하단 탭 5번째 [커뮤니티](전체·종목별 게시판, 글·댓글·좋아요·신고) | Backend API | 화면 |
| 공통 | `shared/` | 공통 스키마, 설정, 용어 사전, 문항 기준값, 상장 규정 기준값, 관리종목·상장폐지 사유 분류 매핑 | - | - |
| DB | `docker-compose.yml`의 `db` | PostgreSQL 16 + pgvector, Docker 볼륨 `db_data`로 영속화 | - | - |

## 4. 데이터 흐름

### 4-1. 배치 파이프라인

| 순서 | 단계 (`run_all.py` 기준) | 주기 | 처리 내용 |
|---|---|---|---|
| 1 | `collect_dart` | 일 (재무제표는 분기) | 고유번호 목록, 재무제표, 감사의견, 공시 목록·원문 수집, 원문 본문 텍스트 추출 |
| 2 | `collect_kind` | 일 | 관리종목 지정 공시 이력, 시장조치(투자주의·경고·위험, 거래정지) 수집 |
| 3 | `collect_prices` | 일 | 일별 주가·시가총액, KOSPI 지수, 상장폐지 목록·사유 수집 |
| 4 | `collect_press` | 일 | 금융위원회(금융위원회 홈페이지), 재정경제부·공정거래위원회(정책브리핑), 금융감독원(보도자료 API, 소비자경보는 홈페이지), 한국거래소(홈페이지) 보도자료 수집 |
| 5 | `build_corp_master` | 주 | 고유번호·기업기본정보·상장폐지 목록으로 종목 기준 정보(종목코드·업종·금융업 여부·상장·폐지일) 정리 → `corp_master` |
| 6 | `classify_disclosures` | 일 | 위험 유형 분류·요약 (LLM) |
| 7 | `load_bigkinds` | 1회 | 빅카인즈 `코스피` 과거 3년치 엑셀을 `raw_news`에 적재. 레슨 단어 선정의 용어 출현 빈도 계산에 사용 |
| 8 | `sector_leaders` | 주 (토요일 결산) | 업종별 시가총액 상위 종목과 1·6개월 수익률, 재무비율 → `mart_sector_leaders` |
| 9 | `price_jumps` | 주 | 일 수익률 절댓값이 120거래일 변동성의 3배 이상인 급변일 탐지, 시장 전체 급변일·분할·병합일 제외, 원인 후보 위험 공시 연결 → `mart_price_jumps` |
| 10 | `build_questions` | 주 | 도전 문항 유형별 후보·정답·오답 보기 생성(변동성·최대낙폭은 `raw_prices`에서 직접 계산), 자동 검사, 검수 대기 상태로 `learn_questions` 적재 |
| 11 | `embed_documents` | 일 | 학습 자료(검수 완료 단어 카드·용어 사전), 위험 유형 공시, 보도자료 청크 임베딩 → `public_docs` |

- 문항은 이미 확정된 과거 데이터로만 정답을 정하고, 미래 예측 문항은 만들지 않음
- 수집 단계별 실패 로그를 남기고, 실패한 단계 이후의 mart는 직전 값 유지

### 4-2. 오늘의 레슨·단어 테스트와 추가 학습

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as Frontend
    participant B as Backend API
    participant DB as PostgreSQL

    U->>F: 홈 탭 진입 (앱 첫 화면)
    F->>B: 진도 조회 (세션 또는 user_id)
    B->>DB: user_lesson_progress, user_words, user_learning 조회
    B-->>F: 오늘의 레슨, 다시 나올 단어 수, 남은 추가 학습 횟수 (수료 후에는 수료 후 카드)
    U->>F: 레슨 시작
    F->>B: 레슨 요청 (오늘의 레슨 또는 추가 학습)
    B->>B: 추가 학습이면 오늘의 레슨 완료 여부와 오늘 추가 학습 횟수(4회 미만) 확인
    B->>DB: 레슨 단어 5개 카드 조회, user_words에 '테스트 전'으로 추가
    B->>DB: 테스트 5문제 구성: ① 어제까지 틀린 문항 그대로(틀린 날 오래된 순)<br/>② 아직 테스트하지 않은 단어(배운 순)의 검수 완료 문항 중 예상 정답 확률이 목표에 가장 가까운 1개
    B->>DB: user_lesson_progress 시작 기록 (출제 5문제 고정)
    B-->>F: 단어 카드 5장, 테스트 5문제 (정답 제외)
    U->>F: 응답 제출
    B->>B: 채점, 맞힌 단어는 '맞힘', 틀린 단어는 '다시 나올 예정'(다음 날부터 출제)<br/>경험치·주 5회 목표 계산
    B->>B: 챕터 레슨을 모두 완료하면 도전 유형 열림, 1·2장을 모두 완료하면 3장 열림, 1~3장 모두 완료하면 수료 처리
    B->>DB: user_lesson_progress, user_words, user_learning 저장 (로그인 사용자)
    B-->>F: 결과, 문항별 정답·해설, 다시 나올 단어, 남은 추가 학습 횟수
```

- 체험 모드는 같은 흐름을 세션 메모리로 처리하고 DB에 저장하지 않음

### 4-3. RAG 챗봇 질의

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
    B->>V: public_docs 검색 (source_type, chapter_no, corp_code, published_at)<br/>학습한 챕터 자료 가중치
    B->>B: 결과 재정렬, 유사도 기준 미만이면 거절
    B->>L: 질문 + 근거 청크
    L-->>B: 답변
    B->>B: 사실 주장의 공식 원문 인용 확인
    B-->>F: 답변 + 출처 카드 [학습 자료] [공시] [보도자료]
```

- 챗봇 답변은 다시 RAG 자료로 저장하지 않음 (순환 오염 방지)
- 사용자별 일일 요청 수 제한 (`LLM_DAILY_REQUEST_LIMIT`)

## 5. 저장 구조

| 계층 | 저장 위치 | 대상 |
|---|---|---|
| raw | PostgreSQL | `raw_corp_codes`, `raw_corp_info`, `raw_financials`, `raw_audit_opinions`, `raw_disclosures`, `raw_kind_managed`, `raw_market_actions`, `raw_delisting`, `raw_prices`, `raw_indicators`, `raw_press_releases`, `raw_news`. 모두 `source`, `collected_at` 컬럼과 기본 키 |
| mart | PostgreSQL | `corp_master`, `mart_disclosure_labels`, `mart_sector_leaders`, `mart_price_jumps` |
| 학습 콘텐츠 | PostgreSQL | `learn_chapters`, `learn_lessons`, `learn_lesson_words`(레슨별 단어 5개), `glossary`(용어 사전 = 단어, 단어 카드), `learn_questions`(단어 문제·도전 문항, 정답·해설·정답 근거·검수 여부), `learn_question_stats`(문항 점수), `reward_stock_options`, `store_items`(꾸미기 아이템, `shared/store_items.json`에서 동기화) |
| 사용자 | PostgreSQL | `users`, `user_watchlist`(관심 종목), `user_lesson_progress`, `user_words`(단어장·틀린 단어 재출제), `user_challenge_attempts`(도전 풀이), `user_skill`(사용자 점수), `user_learning`, `user_mock_holdings`, `user_wallets`·`coin_ledger`(코인 잔액·원장), `user_items`·`user_equipped`(꾸미기 보유·착용), `coin_orders`(충전 주문). 로그인 사용자만 |
| 커뮤니티 (심화) | PostgreSQL | `community_posts`, `community_comments`, `community_likes`, `community_reports`, `community_moderations`(판별 기록). 작성은 로그인 사용자만, RAG 자료로 임베딩하지 않음 |
| 공용 문서 | pgvector `public_docs` | 학습 자료·공시·보도자료 청크. 메타데이터 `source_type`, `chapter_no`, `corp_code`, `published_at`, `title`, `url`. 사용자 데이터는 임베딩하지 않음 |
| 체험 모드 | 서버 세션 | 체험 레슨 기록(1회), 체험한 단어 5개. 세션 종료·만료 시 삭제 (챗봇은 로그인 사용자만) |

- 상세 컬럼 정의는 `docs/schema.sql`에서 관리

## 6. 보안·개인정보

| 항목 | 방식 |
|---|---|
| 계정 | 닉네임 + 비밀번호 해시. 이메일·실명·전화번호 미수집 |
| 세션 | 무작위 토큰 쿠키(`HttpOnly`·`SameSite=Lax`)와 토큰 해시로 찾는 서버 세션(`sessions`). 변경 요청은 `Origin` 허용 주소만 |
| 데이터 격리 | 사용자 테이블 조회 시 세션의 `user_id`를 서버에서 필터로 강제. 클라이언트가 보낸 `user_id`는 사용하지 않음 |
| 외부 LLM 전송 범위 | 챗봇 질문과 근거 문서 청크(학습 자료·공시·보도자료), 커뮤니티 글·댓글 본문(심화)만. 닉네임·학습 기록·관심 종목 목록 미전송 |
| 회원탈퇴 | 로그인 사용자 요청 시 학습 기록·단어장·도전 기록·보상·관심 종목·계정 행을 함께 삭제 (T-23). 심화 커뮤니티 구현 후에는 내 글·댓글·좋아요·신고도 함께 삭제 |
| 비밀 값 | API 키·DB 계정은 `.env`에만 보관하고 커밋하지 않음 (`.env.example` 참고) |
| 투자 권유 차단 | 챗봇 금칙어 필터와 매매 권유 질문 거절, 매매 판단 유도 문항 금지, 화면 면책 문구. 심화 커뮤니티는 등록 시 LLM 게시물 판별과 주기 DB 스캔 재판별(신고된 글 우선) |
| 채점 무결성 | 정답·해설은 응답 제출 후에만 내려보내고, 채점은 서버에서 수행 |

## 7. 배포 구성

```mermaid
flowchart TB
    U((사용자 브라우저·PWA)) -->|HTTPS 443| FE

    subgraph EC2[AWS EC2]
        subgraph DC[Docker Compose]
            FE[frontend<br/>nginx :80·:443]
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
| 외부 노출 | frontend 포트(80·443)만 보안 그룹에서 개방. backend·db 포트는 외부 미개방 |
| HTTPS | PWA 설치와 서비스 워커는 HTTPS에서만 동작. 도메인과 TLS 인증서를 nginx에 적용 (도메인 미정) |
| 환경변수 | 각 컨테이너는 `.env`를 `env_file`로 읽음 |
| 데이터 이전 | 과거 3년치 뉴스 적재·용어 추출, 임베딩 등 고부하 작업은 로컬에서 사전 수행 후 결과를 EC2로 이전 |
| 일정 | 5주차 로컬 `docker compose` 전체 동작, 6주차 EC2 배포 |

## 8. 미확정 사항

| 항목 | 현재 상태 | 영향 범위 |
|---|---|---|
| 청킹 전략 | 학습 자료·공시·보도자료 질문으로 검색 적중률 비교 후 확정 | 검색 품질 |
| 문항 검수 운영 | 검수 담당과 주간 검수 분량 미정 | 단어별 문제 수, 도전 유형별 출제 가능 문항 수 |
| EC2 사양 | 6주차 제공 | 배치 실행 시간, 동시 접속 |
| 배포 도메인·HTTPS 인증서 | 미정 | PWA 설치, 서비스 워커 |
