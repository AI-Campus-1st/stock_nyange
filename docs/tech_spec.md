# 스톡냥이 (Stock_NyangE) 기술 명세서

Nov 30, 2026 · @안현우

## 1. 문서 개요

저장소에 아직 실행 코드가 없으므로, 본 명세는 기획안 v4와 시스템 아키텍처 초안을 구현 가능한 단위로 정리한 설계 기준 명세임. 화면 구성은 별도 화면 명세서에서 다룸.

| 항목 | 내용 |
| --- | --- |
| 기준 저장소 | [Hyeonwoo01/stock\_canary](https://github.com/Hyeonwoo01/stock_canary) |
| 기준 브랜치 | `develop` (2026-11-30, PR #75 병합 기준) |
| 근거 문서 | `docs/guide/기획안_스톡냥이_v4.md`, `docs/system_architecture.md`, `docs/data_spec.md`, `docs/repo_structure.md`, `docker-compose.yml`, `.env.example`, `pipeline/run_all.py` |
| 대상 독자 | 팀원(데이터 파이프라인, 분석·ML, LLM·RAG, 서비스·배포), 멘토 |
| 범위 | 아키텍처, 기술 스택, 모듈·데이터·인터페이스 명세, 실행 환경, 테스트, 보안 |
| 문서 성격 | 구현 결과를 설명하는 as-built 문서가 아닌 개발용 설계 명세. 저장소에 코드가 없는 항목은 구현 완료로 간주하지 않음 |

### 현재 구현 상태

| 경로 | 상태 |
| --- | --- |
| `pipeline/run_all.py` | 실행 골격만 존재. 단계 목록 `STEPS`는 전부 주석 |
| `docker-compose.yml` | `db`(pgvector/pgvector:pg16)는 기본 실행. backend·frontend는 `app` 프로필, pipeline은 `batch` 프로필로 정의만 있고 Dockerfile 미작성 |
| `docs/data_spec.md` | 보도자료 4개 출처 수집 상세, KIND·한국거래소 수집 확인 결과, DART·금융위 주식시세정보·FinanceDataReader 시험 결과, 용도별 데이터 기간 작성됨 |
| `docs/schema.sql` | 테이블 33개 초안 (raw 12, mart 4, 학습 콘텐츠 7, 사용자·세션 9, 벡터 1). db 첫 실행 때 자동 적용 |
| `docs/requirements.md` | 요구사항 25개 (필수 22, 선택 1, 심화 2) |
| `docs/test_cases.md`, `experiments.md` | 표 머리글과 사전 등록 초안 |
| `pipeline/collect/` | 데이터 확인·수집 스크립트 7개 (`dart_api_test.py`, `dart_audit_opinions.py`, `dart_full_collect.py`, `fdr_delisted_price_test.py`, `fsc_daily_prices.py`, `fsc_stock_price_test.py`, `kind_managed_disclosures.py`). `run_all.py`에 연결된 운영용 단계는 아님 |
| `pipeline/process/` | `kospi_pbr.py` 1개 (6-1 파이프라인 단계와 연결되지 않음) |
| `ml/notebooks/` | `label_count.py`(이전 범위의 라벨 건수 집계, 현재 사용 안 함), `price_volatility_distribution.py`(일 변동성 분포, 시세 보정 검증), `market_volatility_banner.py` |
| `shared/` | `listing_rules.csv` (상장 규정 기준값 변경 이력) |
| `tests/` | `test_kospi_pbr.py` |
| `pipeline/llm/`, `backend/app/`, `frontend/` | `.gitkeep`만 존재 |

### 상태 표기

| 표기 | 의미 |
| --- | --- |
| 확정 | 저장소 파일에 이미 반영된 값 (예: `postgres:16`) |
| 확정 (팀 결정) | 팀 결정으로 확정했으나 저장소 파일에는 아직 반영 전인 값 |
| 초안 | 기획안 v4에 정의되었으나 팀 논의 대상 |
| 제안 | 본 명세에서 새로 제시하는 안. 팀 합의 필요 |
| 미정 | 근거 문서에서 결정되지 않은 항목 |

## 2. 시스템 개요

스톡냥이는 주식을 거의 해 본 적 없는 초보 투자자가 오늘의 레슨으로 챕터별(1장 주식, 2장 금융, 3장 공시) 주식·금융 단어를 5개씩 배우고 하루 5문제 단어 테스트(틀린 단어는 맞힐 때까지 다음 날 재출제)로 익히며, 배운 단어는 단어장에서 다시 보고, 실제 과거 데이터로 자동 생성·검수한 문제를 도전 탭에서 푸는 서비스임. 1~3장 레슨을 모두 완료하면 수료 보상으로 모의 계좌에 주식을 지급하고, 수료 후에는 관심 종목 맞춤 문제(도전 탭)와 관심 종목의 업종 대장주 비교(F-33)를 제공함. 학습 자료·공시·보도자료 기반 RAG 챗봇을 모든 화면에서 사용함. 매수·매도·종목 추천은 하지 않음

| 항목 | 내용 |
| --- | --- |
| 사용자 | 주식을 거의 해 본 적 없는 초보 투자자 |
| 판단 | 주식 뉴스·공시의 의미, 내 관심 종목이 업종 흐름과 같이 움직이는지를 스스로 판단할 수 있는가 |
| 사용 맥락 | 매일 오늘의 레슨 1개(단어 카드 5장 + 테스트 5문제, 약 5분), 더 하고 싶으면 추가 학습 하루 최대 4회, 실데이터 문제는 원할 때 도전 탭에서 풀이 |
| 핵심 원칙 | 하루 오늘의 레슨 1개 + 추가 학습 최대 4회(1회 = 다음 레슨 1개). 테스트는 5문제 고정, 어제까지 틀린 단어 우선. 챕터 레슨을 모두 완료하면 다음 챕터와 도전 유형 열림. 실데이터 문항은 확정된 과거 데이터로 정답이 정해지는 해석 문항만 출제하고 사람 검수 문항만 사용. 사실 근거는 공식 공시·보도자료 우선. 체험 모드는 세션에만 보관하고 로그인 시에만 DB 저장. 보유 수량·금액 미수집. 매매 권유 차단 |
| 일정 | EC2 배포 6주차(12/28 주), 경진대회 2027-01-08 |

### 요구사항 목록과 담당 계층

기획안 v4의 요구사항 ID를 그대로 사용함. 담당 계층은 5장 디렉터리 구조와 대응함

| ID | 기능 | 우선순위 | 담당 계층 |
| --- | --- | --- | --- |
| F-01 | 체험 모드 (1장 첫 레슨, 세션 보관) | 필수 | backend, frontend |
| F-02 | 관심 종목 등록 (검색, 수량·금액 미수집) | 필수 | backend, frontend |
| F-03 | 로그인·저장·불러오기, 데이터 일괄 삭제 | 필수 | backend, frontend |
| F-34 | 오늘의 레슨과 추가 학습 (하루 1개 + 추가 최대 4회, 레슨 완료 시 다음 챕터) | 필수 | backend, frontend, shared |
| F-37 | 틀린 문항 재출제 (같은 문항 그대로, 맞힐 때까지 다음 날 테스트에 출제) | 필수 | backend |
| F-43 | 단어장 (배운 단어 전체, 상태·필터·검색) | 필수 | backend, frontend |
| F-44 | 도전 (실데이터 문항 모음, 챕터 완료 후 유형 열림) | 필수 | backend, frontend |
| F-36 | 실데이터 문항 생성 (자동 생성 + 사람 검수) | 필수 | pipeline/process |
| F-38 | 진도·주 5회 학습 목표(연속 달성 주)·배지 | 필수 | backend, frontend |
| F-39 | 수료와 보상 (모의 계좌 주식 지급) | 필수 | backend, frontend |
| F-40 | 수료 후 맞춤 문제 | 필수 | pipeline/process, backend |
| F-27 | 쉬운 말·용어 풀이 | 필수 | shared, frontend |
| F-33 | 업종 대장주 비교 (업종 시가총액 상위 3개) | 필수 | pipeline/process, backend, frontend |
| F-06 | 공시 위험 유형 분류·3줄 요약 | 필수 | pipeline/llm |
| F-25 | 플로팅 챗봇 UI | 필수 | frontend |
| F-13 | 다중 출처 검색 (학습 자료·공시·보도자료) | 필수 | backend |
| F-14 | 출처 유형 구분 표시 | 필수 | backend, frontend |
| F-15 | 원문 우선 원칙 | 필수 | backend |
| F-16 | 근거 부재 시 거절 | 필수 | backend |
| F-18 | 투자 권유 차단 | 필수 | backend |
| F-22 | 오류·예외 처리 | 필수 | 전 계층 |
| F-19 | 대화 맥락 유지 | 선택 | backend |
| F-20 | 질문 유형 라우팅 (Agent형) | 심화 | backend |
| F-23 | 데이터 자동 갱신 (cron) | 심화 | pipeline |
| F-45 | 앱 화면 구성 (PWA, 하단 탭 4개, 계정 화면) | 필수 | frontend |

## 3. 시스템 아키텍처

외부 데이터 수집, 지표 산출, 공시 LLM 처리, 실데이터 문항 생성과 임베딩은 배치 파이프라인이 미리 수행하고, 서비스는 저장된 결과를 조회함. 실시간 LLM 호출은 챗봇 답변으로 한정함.

> 그림: 시스템 구성도 (외부 데이터 7종, 배치 모듈 4개(11단계), 저장소 2종, 서비스 2종). 원본 문서의 그림은 저장소에 포함되지 않음. 같은 구성은 `docs/system_architecture.md` 구성도 참고

파이프라인 결과는 PostgreSQL(pgvector 포함)에 적재되고, Backend는 이를 조회해 레슨 출제와 채점, 도전 출제, 챗봇 답변을 만듦. 파이프라인은 혼합 방식으로 실행함: API 수집, 정제, 지표 계산, 문항 생성, 임베딩은 EC2 cron에서 실행하고, KIND 수집은 국내 IP 환경(팀원 PC)에서 실행해 결과를 DB에 적재하며, 과거 3년치 뉴스 적재·용어 추출처럼 고부하 1회 작업은 로컬에서 수행한 뒤 결과만 이전함.

```
[브라우저·PWA] -> nginx (React 정적 파일·서비스 워커 + /api 프록시)
                -> FastAPI -- PostgreSQL 16 + pgvector (raw, mart, 학습 콘텐츠, 사용자, 세션, 벡터)
                        +-- OpenAI API (챗봇)
[EC2 cron]  수집(DART, 금융위, ECOS, 보도자료) -> 정제·종목 기준 정보 -> 공시 분류, 대장주 -> 급변일·문항 생성 -> 임베딩 -> DB
[팀원 PC]   KIND 수집 -> DB 적재
[로컬]      과거 뉴스 3년치 적재·용어 추출 등 1회 작업 -> 결과 DB 적재
```

### 설계 원칙

| 원칙 | 내용 |
| --- | --- |
| 사전 처리 | 수집, 종목 기준 정보 정리, 공시 분류·요약, 업종 대장주 선정, 급변일 탐지, 실데이터 문항 생성, 임베딩은 배치에서 수행 후 저장 |
| 사람 검수 | 레슨·문항은 `reviewed = TRUE`인 것만 출제 |
| 조회 중심 서비스 | 서비스는 저장된 결과를 조회. 실시간 LLM 호출은 챗봇으로 한정 |
| 계층 독립성 | 수집이 실패해도 서비스는 마지막 적재 데이터로 동작 |
| 재실행 안전성 | 각 단계 upsert 적재로 재실행 시 중복 없음 |
| 개인 데이터 최소화 | 체험 모드는 세션에만 보관, 로그인 사용자만 DB 저장, 보유 수량·금액 미수집, 외부 LLM에는 챗봇 질문과 공개 문서만 전송 |

- 단계별 처리 흐름(학습, 도전, 챗봇 질의)은 6-2\~6-7, 배포 구성은 9-3 참고

## 4. 기술 스택

저장소 파일에 반영된 기술은 PostgreSQL 16이며(FinanceDataReader는 데이터 확인에 0.9.202를 사용했으나 의존성 파일에는 미고정), 서비스 구성, 프론트엔드, VectorDB, 세션 저장소, 임베딩 선정 방식, 파이프라인 실행 위치는 팀 결정으로 확정함(확정 (팀 결정)). Python은 로컬 개발 환경과 같은 3.12로 맞추고, 나머지 라이브러리는 착수 시점의 최신 안정판을 컨테이너별 `requirements.txt`·`package.json`에 고정함.

| 영역 | 기술 | 버전 | 적용 기능 | 상태 |
| --- | --- | --- | --- | --- |
| 언어 | Python | 3.12 | 파이프라인, ML, backend 전체 | 확정 (팀 결정) |
| 데이터 처리 | Pandas, NumPy | 미정 | 재무비율, 업종 집계, 변동성·최대낙폭(문항 정답), 업종 대장주 비교, 급변일 탐지, 문항 정답 산출 | 초안 |
| 통계 | SciPy | 미정 | 관리종목 지정·비지정 기업 재무비율 t-검정, 업종별 지정 비율 카이제곱 검정(심화 문항 해설 근거), 학습 전·후 정답률 비교 | 제안 |
| 수집 | HTTP 클라이언트, HTML 파서 | 미정 | DART·공공데이터·ECOS·금감원 API 호출, 빅카인즈 엑셀 파일 1회 적재(용어 추출), KIND·보도자료 크롤링 (KIND는 POST 폼, 거래소는 일회용 코드 발급 후 조회) | 초안 (라이브러리 미정) |
| 수집 | PDF·HWPX 텍스트 추출 | 미정 | 정책브리핑·한국거래소 보도자료 본문 (첨부에만 본문 존재) | 제안 |
| 수집 보조 | FinanceDataReader | 0.9.202 (확인 버전) | KOSPI 지수(`KS11`, 2000년부터), 상장폐지 목록·사유(`KRX-DELISTING`), 2015년부터 과거 수정주가(심화 문항 과거 사례). 6자리 종목코드의 기본 출처는 네이버 증권 시세 | 초안 |
| 수집 보조 | pykrx | 미정 | 보조 수단 (KRX 사이트 변경 이슈로 주력 제외) | 초안 |
| DB | PostgreSQL | 16 | raw·mart·학습 콘텐츠·사용자·세션 테이블 | 확정 |
| DB 접근 | SQLAlchemy 2 + psycopg 3 | 착수 시 고정 | 테이블 정의, `INSERT ... ON CONFLICT` upsert | 확정 (팀 결정) |
| 스키마 이력 관리 | Alembic | 착수 시 고정 | 테이블 생성·변경 이력 관리 (마이그레이션) | 확정 (팀 결정) |
| LLM | OpenAI API | 모델 미정 | 공시 분류·요약, 소비자경보 분류, 챗봇 답변, 단어 카드·문항 초안(사람 검수) | 초안 |
| LLM 호출 방식 | 공급자 SDK 직접 호출 (LangChain 미사용) | 착수 시 고정 | RAG 검색·프롬프트 구성·출처 검증을 직접 구현 | 확정 (팀 결정) |
| 임베딩 | OpenAI `text-embedding-3-small` | - | 학습 자료·공시·보도자료 청크 임베딩. 벡터 차원 1536 | 확정 (팀 결정) |
| VectorDB | pgvector | PostgreSQL 16용 (`pgvector/pgvector:pg16`) | `public_docs` | 확정 (팀 결정) |
| Backend | FastAPI + Pydantic + Uvicorn | 착수 시 고정 | REST API, 세션, 단어 테스트 출제·채점, 단어장, 도전, 보상, 관심 종목, RAG | 확정 (팀 결정) |
| 세션 저장소 | PostgreSQL `sessions` 테이블 | - | 체험 레슨 기록, 챗봇 대화 맥락, 로그인 상태 | 확정 (팀 결정) |
| Frontend | React + Vite (JavaScript) | 착수 시 고정 | 하단 탭 4개(용어 학습·단어장·도전·프로필), 레슨·수료·관심 종목·대장주 비교·계정 화면, 플로팅 챗봇 | 확정 (팀 결정) |
| PWA | Web App Manifest + 서비스 워커 (`vite-plugin-pwa` 제안) | 착수 시 고정 | 홈 화면 추가(설치), 앱 틀·정적 파일 캐시, 오프라인 안내. API 응답·사용자 데이터는 캐시하지 않음 | 확정 (팀 결정, 라이브러리는 제안) |
| 차트 | Apache ECharts | 착수 시 고정 | 단어 카드·문항 차트, 업종 대장주 수익률 비교, 모의 계좌 수익률, 학습 달력 | 확정 (팀 결정) |
| 스타일 | Tailwind CSS | 착수 시 고정 | 화면 레이아웃, 상태·구간 색상 | 확정 (팀 결정) |
| 웹 서버 | nginx | 착수 시 고정 | React 빌드 결과 제공, `/api` 요청을 backend로 전달 | 확정 (팀 결정) |
| 비밀번호 해시 | Argon2id (argon2-cffi) | 착수 시 고정 | `users.password_hash` | 확정 (팀 결정) |
| 컨테이너 | Docker, Docker Compose | 미정 | 서비스 실행 단위 (db, backend, frontend + 배치용 pipeline) | 확정 |
| 배포 | AWS EC2 | 권장 t3.medium(메모리 4GB) 이상 | 외부 접속 서비스 | 확정 (과제 조건) |
| 스케줄러 | cron (EC2) | - | 일 단위 수집, 토요일 주간 결산(F-33), 주간 문항 생성 | 확정 (팀 결정) |
| 협업 | GitHub Issue·PR, CODEOWNERS | - | Issue → 브랜치 → PR → Merge | 확정 |

### 주요 선택 근거

| 선택 | 근거 |
| --- | --- |
| FE·BE 분리 (FastAPI) | 계정·서버 세션·플로팅 챗봇 구현에 유리. Streamlit은 플로팅 UI에 커스텀 컴포넌트 필요 |
| 배치 사전 처리 + 조회 중심 서비스 | 실시간 LLM 호출을 챗봇으로 한정해 비용과 EC2 부하를 제한. 문항은 배치에서 미리 생성·검수 |
| React + Vite (Next.js 미사용) | 화면이 학습 카드, 문항, 차트, 플로팅 챗봇으로 구성되어 서버 렌더링이 불필요. 빌드 결과가 정적 파일이라 nginx 컨테이너 하나로 배포 가능 |
| PWA (네이티브 앱 미개발) | 출퇴근길 모바일 학습이 주 사용 맥락. 웹 하나로 모바일·PC를 지원하고 앱 스토어 심사·배포 없이 홈 화면 설치 가능. 서비스 워커는 HTTPS에서만 동작하므로 배포 시 HTTPS 필요 (9-3) |
| Apache ECharts | 문항 차트, 수익률 비교 차트, 모의 계좌 추이를 한 라이브러리로 구현 가능 |
| 세션 저장소는 PostgreSQL | 서버 1대 규모라 Redis는 과함. 서버 메모리는 재시작 시 소실되고 다중 워커 간 공유 불가. 체험 데이터의 로그인 이관(F-03)을 같은 DB 안에서 처리 |
| LLM·임베딩 공급자 OpenAI 단일화 | 키·SDK·요금 관리를 한 곳으로 줄임. 임베딩은 `text-embedding-3-small`(1536차원)으로 고정하고, 검색 품질은 청킹 전략 비교로 개선 |
| LLM SDK 직접 호출 | 출처 표시(F-14), 근거 부재 시 거절(F-16), 투자 권유 차단(F-18) 로직을 코드에서 직접 확인 가능 |
| 파이프라인 혼합 실행 | KIND는 클라우드 IP 접속 차단 사례가 있어 국내 IP 환경에서 수집. 과거 데이터 일괄 처리는 로컬에서 1회 수행 |
| Alembic | 스키마 변경을 이력으로 관리해 여러 팀원이 같은 DB 구조를 재현 가능 |
| 금감원 보도자료는 API, 나머지 보도자료는 크롤링 | 확인한 출처 중 금감원만 보도자료 API 제공. 금융위 RSS는 확인 시점에 점검 중, 정책브리핑 RSS는 미확인, 거래소는 목록 조회 응답(JSON)을 직접 사용 |

### VectorDB 선택: pgvector

- 기존 PostgreSQL 재사용으로 컨테이너·볼륨 추가 없음. 이미지만 pgvector 포함 이미지로 교체
- 메타데이터 필터(`source_type`, `chapter_no`, `corp_code`, `published_at`)를 SQL `WHERE`로 함께 적용 가능
- 유의점: 벡터 인덱스 메모리 사용량을 EC2 사양 대비 사전 확인 필요

## 5. 디렉토리 구조와 모듈별 책임

모노레포로 구성되며, 수집·처리(`pipeline/`), 분석 노트북(`ml/notebooks/`), 서비스(`backend/`, `frontend/`)가 디렉터리 단위로 분리됨. `docs/schema.sql`과 `shared/` 변경은 팀 전원 리뷰 대상임.

| 경로 | 책임 | 담당 | 산출물 |
| --- | --- | --- | --- |
| `pipeline/collect/` | DART, KIND, 주가, ECOS, 보도자료 수집, 빅카인즈 뉴스 파일 적재. KIND는 클라우드 IP 차단이 확인되어 국내 IP 환경에서 실행 | 데이터 파이프라인 | `raw_*` 테이블 |
| `pipeline/process/` | 정제, 계정과목 매핑, 종목 기준 정보, 업종 대장주, 급변일 탐지, 실데이터 문항 생성 | 데이터 파이프라인 (문항 생성은 분석) | `corp_master`, `mart_sector_leaders`, `mart_price_jumps`, `learn_questions` |
| `pipeline/llm/` | 공시 위험 유형 분류·요약, 레슨·문항 초안 생성, 청킹·임베딩 | LLM·RAG | `mart_disclosure_labels`, `public_docs` |
| `pipeline/run_all.py` | 전체 단계 순차 실행 진입점 | 데이터 파이프라인 | - |
| `ml/notebooks/` | EDA, 용어 출현 빈도 분석, 급변일 기준 분석 | 분석 | 실험 기록 (`docs/experiments.md`) |
| `backend/app/` | API, 세션·계정, 오늘의 레슨·추가 학습 열림, 단어 테스트 출제·채점, 틀린 단어 재출제, 단어장, 도전, 진도·보상·수료·모의 계좌, 관심 종목, 업종 대장주 조회, RAG 챗봇 | 서비스·배포, LLM·RAG(챗봇 API) | JSON 응답 |
| `frontend/` | PWA 앱 틀(하단 탭 4개, 헤더 계정 버튼), 용어 학습·단어장·도전·프로필·계정·관심 종목·대장주 비교 화면, 플로팅 챗봇, Web App Manifest·서비스 워커 | 서비스·배포 | 웹 화면 |
| `shared/` | 공통 스키마, 설정, 용어 사전, 상장폐지·관리종목 사유 분류 매핑 표, 문항 기준값, 상장 규정 기준값(`listing_rules.csv`), 레슨 원고 | 팀 전원 리뷰 | - |
| `data/raw/`, `data/processed/` | 로컬 데이터 (git 미포함) | 데이터 파이프라인 | - |
| `tests/` | 단위·통합 테스트 | 전원 | - |
| `docs/` | 요구사항, 아키텍처, 스키마, 데이터 명세, 테스트 케이스, 실험·트러블슈팅 기록 | 기획·PM | - |
| `.github/` | Issue 템플릿(feature, data, bug, decision), PR 템플릿, CODEOWNERS | 기획·PM | - |

### 모듈 경계 규칙 (제안)

- `pipeline/`은 DB에만 쓰고, `backend/`는 DB·VectorDB를 읽기 위주로 사용. 사용자 테이블만 backend가 씀
- 금칙어 목록, 용어 사전, 문항 생성 기준값처럼 여러 계층이 쓰는 상수는 `shared/`에 한 곳으로 모아 중복 정의 방지
- `run_all.py`의 각 단계는 `run()` 함수 하나를 공개하고 단독 실행 가능하도록 구성 (`python -m pipeline.collect.dart` 형태)

## 6. 모듈·기능 상세 명세

시스템은 배치 파이프라인 11단계와 서비스 기능(오늘의 레슨·단어 테스트·추가 학습, 단어장, 도전·실데이터 문항 생성, 수료·보상, 관심 종목, 업종 대장주 조회, RAG 챗봇, 세션·계정)으로 구성됨

### 6-1. 배치 파이프라인 단계

| 순서 | 단계 (`STEPS` 이름) | 모듈 | 주기 | 입력 | 처리 | 출력 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `collect_dart` | `pipeline/collect` | 일 (재무제표는 분기) | DART OpenAPI | 고유번호 목록, 재무제표, 감사의견, 공시 목록·원문 수집 | `raw_corp_codes`, `raw_financials`, `raw_audit_opinions`, `raw_disclosures` |
| 2 | `collect_kind` | `pipeline/collect` | 일 | KRX KIND (국내 IP 필요) | 관리종목 지정 공시 이력, 관리종목·투자주의환기·거래정지 현재 목록, 투자주의·경고·위험 이력, 실질심사법인 | `raw_kind_managed`, `raw_market_actions` |
| 3 | `collect_prices` | `pipeline/collect` | 일 | 공공데이터포털 주식시세, FinanceDataReader | 일별 주가·시가총액(최근 5년·일 갱신은 금융위 API, 2015년부터 과거 수정주가는 FinanceDataReader), KOSPI 지수, 상장폐지 목록·사유. 7-1 용도별 출처 참고 | `raw_prices`, `raw_indicators`, `raw_delisting` |
| 4 | `collect_press` | `pipeline/collect` | 일 | 금융위 홈페이지, 금감원 API·홈페이지, 거래소 홈페이지, 정책브리핑 | 보도자료·소비자경보 수집, 첨부 PDF 본문 추출 | `raw_press_releases` |
| 5 | `build_corp_master` | `pipeline/process` | 주 | `raw_corp_codes`, `raw_corp_info`, `raw_delisting` | 종목 기준 정보(종목코드·업종·금융업 여부·상장·폐지일) 정리 | `corp_master` |
| 6 | `classify_disclosures` | `pipeline/llm` | 일 | `raw_disclosures`, 소비자경보 | 공시 위험 유형 분류·3줄 요약. 소비자경보 대상 여부 분류도 이 단계에 배치 (제안) | `mart_disclosure_labels` |
| 7 | `load_bigkinds` | `pipeline/collect` | 1회 | `data/raw/bigkinds/` 엑셀 파일 (빅카인즈 `코스피` 과거 3년치) | 엑셀 읽기, 기고자 컬럼 삭제, 뉴스 식별자 문자열 처리, 분석제외 기사 표시, 식별자 기준 upsert. 레슨 단어 선정의 용어 출현 빈도 계산에 사용 | `raw_news` |
| 8 | `sector_leaders` | `pipeline/process` | 주 (토요일 결산) | `raw_prices`, `corp_master`, `raw_financials` | 업종별 시가총액 순위, 상위 종목의 1·6개월 수익률과 재무비율 | `mart_sector_leaders` |
| 9 | `price_jumps` | `pipeline/process` | 주 | `raw_prices`, KOSPI 지수, `mart_disclosure_labels` | 급변일 탐지(일 수익률 절댓값 ≥ 120거래일 변동성 × 3), 시장 전체 급변일·분할·병합일 제외, 원인 후보 위험 공시 연결 (6-7) | `mart_price_jumps` |
| 10 | `build_questions` | `pipeline/process` | 주 | `raw_prices`, mart 테이블, `user_watchlist` | 도전 문항 유형별 후보·정답·오답 보기 생성(변동성·최대낙폭은 `raw_prices`에서 직접 계산), 자동 검사, 검수 대기 상태로 적재. 수료 사용자 관심 종목 맞춤 문항 후보 생성 (6-7) | `learn_questions` |
| 11 | `embed_documents` | `pipeline/llm` | 일 | 검수 완료 레슨·용어 사전, 위험 유형 공시, 보도자료 | 청킹, 임베딩 | `public_docs` |

공통 규칙

- 모든 적재는 UNIQUE 키 기반 upsert. 재실행 시 중복 적재 없음
- 문항은 이미 확정된 과거 데이터로만 정답을 정하고, 제시 자료에는 정답 정보가 그대로 드러나지 않게 함
- 단계별 실패 로그 기록. 실패한 단계 이후의 mart는 직전 값 유지

단계 목록 보완 필요 사항

- `run_all.py`의 `STEPS` 주석에 종목 기준 정보·문항 관련 단계(`build_corp_master`, `load_bigkinds`\~`build_questions`)와 업종 산출에 필요한 기업기본정보 수집 단계가 없음 → `collect_corp_info`와 6-1의 5·7\~10단계 추가 제안. 기업기본정보는 `raw_corp_info`에 적재 (스키마에는 정의됨, 수집 단계만 없음)
- 2장 금리 단어 카드 예시용 ECOS 국고채 금리는 선택 항목. 쓰기로 하면 `collect_ecos`를 추가하고 `raw_indicators`에 적재
- 일 단위 단계(1\~4, 6, 11)와 주 단위 단계(5, 8\~10), 1회 단계(7)가 한 진입점에 섞여 있음 → `run_all.py --schedule daily|weekly` 또는 단계 선택 인자 추가 제안
- KIND는 클라우드 IP 접속 차단이 확인됨(이슈 #4) → `collect_kind`는 국내 IP 환경(팀원 PC)에서 실행하고 적재 결과만 이전. EC2에서 접속 가능한지는 미확인이며, 불가하면 F-23 자동 갱신 중 KIND 부분이 수동 실행에 의존
- KIND 관리종목·투자주의환기·거래정지 메뉴는 기간 조회 없이 현재 목록만 제공 → 매일 스냅샷을 적재하고 직전 스냅샷과 비교해 지정·해제일 생성 (제안). 서비스 시작 이전의 과거 지정 이력은 KIND 공시 상세검색의 "관리종목지정" 공시로 수집 (2015년 이후 2,396건 확인, `pipeline/collect/kind_managed_disclosures.py`)
- 거래정지 목록에 ETF·ETN이 포함되므로 주식만 필터링. 투자주의·경고·위험 이력은 1회 조회가 3년 이내로 제한되므로 기간을 나눠 조회

### 6-2. 공시·보도자료 분류와 임베딩 (F-06, F-13)

| 항목 | 명세 |
| --- | --- |
| 공시 분류 클래스 | 자금조달 / 감사·회계 / 지배구조 / 영업·법적. 위험과 무관한 공시를 위한 "해당 없음" 클래스 추가 제안. 검수된 분류 결과는 3장 "공시 위험 유형 고르기" 문항 정답으로 사용 |
| 공시 출력 | 위험 유형, 3줄 쉬운 말 요약 → `mart_disclosure_labels` |
| 소비자경보 선별 | 주식·투자상품 관련 경보만 대상 (단일종목 레버리지·인버스, ETF 신탁, 금 기초자산 금융상품, 공모주 청약 대행 등). 제목 키워드 필터로 1차 선별 후 LLM으로 확정. 대상은 연 2건 수준 |
| 보도자료 본문 확보 | 금융위: 상세 페이지 HTML / 금감원 보도자료: API `contentsKor` / 금감원 소비자경보: 상세 HTML / 정책브리핑·거래소: 첨부 PDF에서 추출 |
| 재처리 기준 | 출처별 고유 키(공시 접수번호, 게시물 번호, `newsId`, `contentId`, `nttId`, `noti_no`)로 이미 처리한 문서는 건너뜀. 프롬프트·모델 버전을 함께 저장해 재분류 대상 식별 (제안) |
| 품질 목표 | 공시 표본 100건 수작업 검수 정답률 85% 이상 |
| 임베딩 대상 | 검수 완료 레슨·용어 사전, 최근 2\~3년 위험 유형 공시, 최근 5년 보도자료 |
| 청크 메타데이터 | `source_type`(lesson / disclosure / press), `chapter_no`(학습 자료), `corp_code`, `published_at`, `title`, `url` + 보도자료는 발행 기관, 업종·시장·키워드, 종목 직접 언급 여부 |
| 청킹 | 전략 비교 후 확정 (트러블슈팅 소재로 기록) |
| 임베딩 모델 | OpenAI `text-embedding-3-small`(1536차원). 모델명은 `public_docs`에 함께 저장 |

### 6-3. RAG 챗봇 (F-13\~F-20, F-25)

1. 요청 수 제한 확인 (`LLM_DAILY_REQUEST_LIMIT`, 기본 20)
2. 매매 권유 질문 판별 → 해당 시 매매 판단은 거절하고 관련 레슨과 근거만 안내 (F-18, T-21)
3. 질문에서 챕터·종목·기간 추출 → 메타데이터 필터 생성. 사용자가 완료한 챕터의 학습 자료에 가중치
4. `public_docs` 검색 (학습 자료·공시·보도자료)
5. 결과 병합·재정렬. 유사도 기준 미만이면 "확인 가능한 근거가 없습니다" 응답 (F-16)
6. 질문 + 근거 청크로 답변 생성. 종목·제도 사실 주장에는 공식 원문 인용 강제, 개념 설명은 학습 자료 인용 (F-15)
7. 후처리: 인용 존재 확인, 출처 카드 생성 \[학습 자료\] \[공시\] \[보도자료\] (F-14)
8. 챗봇 답변은 RAG 자료로 재저장하지 않음

- 대화 맥락(F-19)은 세션 단위로 유지. 화면 이동·창 닫기 후에도 세션 동안 유지 (F-25)
- 질문 유형 라우팅(F-20, 심화): 수치 질문은 DB 조회, 서술 질문은 RAG로 분기
- 품질 목표: 질문 40건(학습 자료 15, 공시 15, 보도자료 10) 근거 일치 80% 이상, 출처 유형 표기 100%, 거절 대상 15건 중 13건 이상 거절

* 출처 카드는 모든 출처에 기관명과 원문 링크를 표시하고, 출처별 이용 조건(7-5)에 따라 금감원 원문 링크는 사전 통지 후 사용, 한국거래소 자료는 원문 재게시 없이 짧은 인용과 링크만 표시

### 6-4. 세션·계정·관심 종목 (F-01, F-02, F-03)

| 기능 | 명세 |
| --- | --- |
| 체험 모드 | 로그인 없이 1장 첫 레슨 체험. 계정 화면(헤더 오른쪽 위 프로필 사진)에서 로그인·가입. 레슨 기록·챗봇 대화는 서버 세션에만 보관, 종료·만료 시 삭제. 만료 시간 미정 |
| 세션 저장 | PostgreSQL `sessions` 테이블 (세션 ID, 세션 데이터 JSONB, `user_id`, `expires_at`). 세션 ID는 `HttpOnly` 쿠키로 전달, 만료 세션은 배치에서 주기적으로 삭제 |
| 가입·로그인 | 닉네임 + 비밀번호. 비밀번호는 해시 저장. 이메일·실명·전화번호 미수집 |
| 세션 이관 | 로그인 시 사용자 확인 후 세션의 체험 레슨 기록·테스트 결과·체험한 단어 5개를 DB로 이관(단어장 반영) (T-24) |
| 불러오기 | 재방문 시 진도·단어장·도전 기록·보상·관심 종목 로드 |
| 관심 종목 (F-02) | 수료 사용자만 등록 (프로필 탭 관심 종목, 화면 SCR-06 접근 조건과 같음). 종목명 또는 6자리 종목코드 검색 → `corp_master`로 매핑, 최대 30종목, 같은 종목 중복 등록 불가. 수량·금액은 받지 않음. `user_watchlist`(`user_id`, `stock_code`, `added_on`)에 저장. 맞춤 문제(F-40)와 관심 종목 대장주 비교(F-33)에 사용 |
| 데이터 삭제 | 사용자 행(`user_watchlist`, `user_lesson_progress`, `user_learning`, `user_words`, `user_challenge_attempts`, `user_mock_holdings`, `users`)을 한 트랜잭션에서 삭제, 삭제 후 조회 0건 (T-23). 계정(users 행) 자체의 삭제 포함 여부는 미정 |

### 6-5. 업종 대장주 비교 (F-33)

| 항목 | 명세 |
| --- | --- |
| 선정 | 같은 업종(`corp_master.sector_code`, 분류 수준 미정)의 시가총액 상위 3개. 대상 종목이 포함되면 자신을 빼고 다음 순위로 채움. 코스피·코스닥 합산. 결산 기준일 종가 기준 |
| 비교 항목 | 최근 1·6개월 수익률, 부채비율·영업이익률·매출 성장률 |
| 한 줄 안내 | 템플릿 문장. 종목과 대장주 평균의 수익률 차이가 기준 이상이면 "종목 자체 이유 확인" 안내. 차이 기준은 분포 확인 후 확정하고 맞춤 문제(F-40) "대장주 대비 흐름" 정답 기준으로 같은 값 사용 |
| 예외 | 업종 종목 4개 미만이면 있는 만큼 표시하고 안내. 금융업(`corp_master.is_financial`)은 재무제표 구조가 달라 재무비율 대신 "금융업은 재무비율을 비교하지 않아요"로 표시하고 주가만 비교. 업종 1위 종목은 자신을 뺀 다음 순위 3개 표시 (T-27) |
| 표시 원칙 | 비교 정보만 제공. "대장주로 바꾸세요" 같은 종목 교체 권유 표현 금지 |

### 6-6. 오늘의 레슨·단어 테스트·단어장·도전·보상 (F-34, F-37~F-40, F-43, F-44)

| 항목 | 명세 |
| --- | --- |
| 챕터 | `learn_chapters`: 1 주식(주식 기초, 시장 심리·공포지수) / 2 금융(금융 기초, 금융상품) / 3 공시. 1~3장 모두 수료 조건. 2장은 도전 자료 세트만 있고 실데이터 문항 유형 없음. 공포지수는 뜻과 읽는 법만 배우는 단어이며 지수 값은 계산하지 않음 |
| 오늘의 레슨 | 하루 1개 (날짜 기준 Asia/Seoul 자정). 진도상 다음 레슨을 `session_kind = 'today'`로 시작 |
| 추가 학습 | 오늘의 레슨 완료 후 하루 최대 4회, 1회 = 다음 레슨 1개 (`session_kind = 'extra'`). 오늘의 레슨 미완료면 `409 TODAY_LESSON_REQUIRED`, 오늘 `extra` 4건이면 `409 EXTRA_LIMIT_REACHED`. 판단은 `user_lesson_progress`의 `learned_on`·`session_kind`로 서버에서 수행 |
| 챕터 열림 | 챕터의 레슨을 모두 완료하면 다음 챕터 첫 레슨과 그 챕터의 도전 자료 세트·실데이터 유형 열림. 잠긴 챕터는 `403 LESSON_LOCKED` |
| 단어 선정 | DB 자료(뉴스·공시·보도자료)에서 뽑은 용어의 출현 빈도(`glossary.frequency`)로 챕터 안 순서를 정하고 5개씩 `learn_lesson_words`에 묶음. 출제 범위·분류(`glossary.category`, `subcategory`)와 업종 도메인 지식 배제 기준은 `docs/quiz.md` |
| 레슨 구성 | `learn_lesson_words`의 단어 5개 카드(`glossary.explanation`, `glossary.card`). 시작 시 단어 5개를 `user_words`에 `status = 'untested'`로 추가하고 테스트 5문제를 정해 `user_lesson_progress.question_ids`에 고정 |
| 테스트 구성 | 5문제 고정. ① `status = 'retry'`이고 `last_wrong_on < 오늘`인 단어의 `retry_question_id`(틀린 문항 그대로, `last_wrong_on` 오래된 순) ② `status = 'untested'`인 단어(`learned_on`, 레슨 순서, `word_no` 순)로 5칸을 채움. ②는 단어마다 `purpose = 'word'`, `reviewed = TRUE` 문항(단어당 3개 이상) 중 1개를 무작위 선택 |
| 채점 | 서버 채점. 정답·해설은 문항 응답 후에만 응답. 맞히면 `status = 'correct'`, 틀리면 `status = 'retry'`, `last_wrong_on = 오늘`. 5문제를 모두 풀면 레슨 완료 (정답률 기준 없음) |
| 틀린 문항 재출제 (F-37) | 틀리면 그 문항을 `retry_question_id`에 저장하고 다음 날부터 같은 문항 그대로 출제(`last_wrong_on < 오늘` 조건), 맞힐 때까지 계속 출제. 응답에 이전 출제 여부(`retry = true`)를 담아 화면에 "다시" 표시. 이번 레슨 단어 중 칸이 모자라 나오지 못한 단어는 `untested`로 남아 다음 테스트에 출제 |
| 다시 보기 | 완료한 레슨의 단어 카드는 언제든 조회 가능. 진행 기록·경험치·추가 학습 횟수·단어 상태에 반영하지 않음 |
| 단어장 (F-43) | `user_words` + `glossary` 조회. 상태(테스트 전 / 다시 나올 예정 / 맞힘)·챕터 필터, 검색, 정렬(최근 배운 순 / 가나다순). 문제 풀이 기능 없음 |
| 도전 (F-44) | 완료한 챕터의 ① 자료 세트(`learn_challenge_sets` + 세트 문항 3~5개, 1~3장) ② 실데이터 문항 유형(1장·3장)을 출제. 모두 `purpose = 'challenge'`, `reviewed = TRUE`. 자료 세트 작성 기준(선택지 합계 100자 미만, 수치는 대소·증감·유무만, 사칙연산 초과 금지)은 `docs/quiz.md`. 횟수 제한 없음, 풀이는 `user_challenge_attempts`에 기록. 같은 `case_key`는 같은 사용자에게 재출제 간격 30일 (제안). 유형에 문항이 없으면 `data_status = not_available` |
| 보상 | 경험치(문제당 지급), 레벨, 주 5회 학습 목표, 배지(챕터 완료, 4주 연속 달성 등) → `user_learning` |
| 주 5회 목표 | 월~일(Asia/Seoul) 한 주에 오늘의 레슨(`session_kind = 'today'`)을 완료한 날이 5일 이상이면 그 주 달성. 달성한 주가 이어진 수를 `streak_weeks`로 기록하고, 4일 이하로 끝난 주가 생기면 다음 주부터 0에서 다시 셈. 이번 주 완료 일수는 `user_lesson_progress`에서 계산 |
| 수료 | 1~3장 레슨 모두 완료 시 `user_learning.completed_on` 기록 |
| 모의 계좌 지급 | 수료 사용자가 `reward_stock_options`에서 1개 선택 → 지급일 종가로 `shares = 가상 지급 금액 ÷ 종가`(소수 6자리) 계산해 `user_mock_holdings` 저장. 평가금액·수익률은 조회 시 최신 종가로 계산. 1인 1회, 지급 후 변경 불가 (제안) |
| 맞춤 문제 | 6-1의 10단계가 매주 수료 사용자 관심 종목에 대해 `purpose = 'custom'` 문항 후보 생성, 도전 탭 "내 종목" 묶음으로 출제(최근 공시 위험 유형, 대장주 대비 흐름). 검수 부담을 줄이기 위해 맞춤 문항은 템플릿 자동 검사만 통과하면 출제하고 표본 검수 (제안, 11-2) |
| 저장 | 로그인 사용자만 DB 저장. 체험 모드는 1장 첫 레슨을 맨 처음 1번만 제공(다시 하기·추가 용어 학습·단어장·도전 없음)하고 세션에 보관. 체험 완료 후 레슨 시작 요청은 `403 TRIAL_ALREADY_USED` |
| 출제 금지 | 매매 판단을 묻는 문항, 미래 예측 문항 |

### 6-7. 실데이터 문항 생성 (F-36, 도전)

| 문항 유형 (`qtype`) | 챕터 | 제시 자료 (`materials`) | 정답 산출 (`evidence`) | 자동 검사 |
| --- | --- | --- | --- | --- |
| `vol_pick` 변동폭 큰 종목 | 1 | 4개 종목 6개월 차트 | `raw_prices`로 계산한 120거래일 일 수익률 표준편차 최대 종목 | 1위와 2위 변동성 차이 0.5%p 이상 |
| `mdd_range` 최대낙폭 구간 | 1 | 1개 종목 1년 차트 | `raw_prices`로 계산한 최대낙폭 고점·저점 일자 | 보기 구간끼리 겹치지 않음 |
| `mcap_order` 시가총액 순서 | 1 | 4개 종목 주가·발행주식수 | 시가총액 순서 | 인접 순위 시가총액 차이 10% 이상 |
| `jump_cause` 원인 공시 | 3 | 종목 차트(급변일 표시), 같은 시기 공시 제목 4개 | `mart_price_jumps.cause_rcept_no` | `usable = TRUE`, 오답 보기는 같은 종목 다른 시기 공시 또는 같은 시기 정기 공시 |
| `risk_type` 공시 위험 유형 | 3 | 공시 제목 + 3줄 요약 | `mart_disclosure_labels.risk_type` (검수 완료분) | 분류 신뢰도 기준 이상, 요약에 유형명이 그대로 나오지 않음 |

| 항목 | 명세 |
| --- | --- |
| 급변일 기준 (`price_jumps`) | 일 수익률 절댓값 ≥ 그 종목 120거래일 일 변동성 × 3. KOSPI 일 수익률 절댓값 2% 이상인 날, 분할·병합·권리락일, 거래정지 직후 첫 거래일 제외 |
| 원인 공시 연결 | 급변일 당일 장 마감(15:30) 전 또는 전 거래일 장 마감 후 접수된 위험 유형 공시. 후보가 정확히 1건일 때만 `usable = TRUE` |
| 생성 주기·상태 | 매주 생성, `reviewed = FALSE`로 적재. 검수 화면(또는 스프레드시트 내보내기)에서 검수자가 승인하면 `reviewed = TRUE` |
| 재현성 | 생성 규칙 버전(`rule_version`)과 정답 근거(`evidence`)를 문항과 함께 저장해 기준이 바뀌면 재생성 대상 식별 |
| 품질 기록 | 유형별 자동 생성 건수, 검수 통과율, 사용자 정답률, 이의 신고 건수를 `docs/experiments.md`에 기록 |
| 해설 원칙 | `jump_cause`는 "같은 시기에 나온 공시"로만 설명 |

## 7. 데이터 명세

데이터는 raw·mart·학습 콘텐츠·사용자·VectorDB 5계층으로 저장함. 컬럼 정의의 기준은 `docs/schema.sql`이며, 아래 표는 요약임

### 7-1. 수집 대상

| 데이터 | 출처 | 방식 | 용도 | 주기 | 환경변수 |
| --- | --- | --- | --- | --- | --- |
| 재무제표 | DART OpenAPI | API | 업종 대장주 재무비율(부채비율·영업이익률·매출 성장률) | 분기 | `DART_API_KEY` |
| 공시 목록·원문 | DART OpenAPI | API | LLM 분류, 원인 공시 문항, RAG | 일 | `DART_API_KEY` |
| 일별 주가·시가총액 (최근 5년, 일 갱신) | 공공데이터포털 금융위원회\_주식시세정보 (2020-01-02부터, 수정주가 아님) | API | 화면 차트, 업종 대장주 수익률, 급변일 탐지, 1장 문항(변동성·최대낙폭·시가총액), 모의 계좌 수익률 (분할·병합 보정 후 사용) | 일 | `DATA_GO_KR_API_KEY` |
| 과거 수정주가 (2015년부터) | FinanceDataReader (기본 출처 네이버 증권 시세) | 라이브러리 | 2020년 이전 과거 사례 문항 차트, 금융위 API 분할·병합 보정 검증 | 수시 | - |
| KOSPI 지수 | FinanceDataReader `KS11` (2000-01-04부터) | 라이브러리 | 1장 문항 차트, 급변일 시장 전체 제외 기준 | 일 | - |
| 상장폐지 목록·사유 | FinanceDataReader `KRX-DELISTING` | 라이브러리 | `corp_master` 폐지일, 3장 상장폐지 단어 카드 예시 | 수시 | - |
| 관리종목 (현재 지정) | KRX KIND 투자유의사항 | POST 조회·엑셀 | 3장 레슨 예시 | 일 (스냅샷) | - |
| 관리종목 지정 공시 이력 | KRX KIND 공시 상세검색 (공시명 "관리종목지정") | POST 조회, 사유가 제목에 없으면 본문에서 추출 | 3장 관리종목 단어 카드 예시 (지정 사유) | 수시 | - |
| 투자주의환기종목 (현재 지정) | KRX KIND | POST 조회·엑셀 | 3장 레슨 예시 | 일 (스냅샷) | - |
| 매매거래정지 (현재 정지) | KRX KIND | POST 조회·엑셀 | 문항 사례 제외, 급변일 탐지 제외(거래정지 직후 첫 거래일) | 일 (스냅샷) | - |
| 투자주의·경고·위험 이력 | KRX KIND | 기간 조회 (1회 3년 이내) | 3장 레슨 예시 | 일 | - |
| 실질심사법인, 횡령 등 | KRX KIND | 기간 조회 | 3장 레슨 예시 | 일 | - |
| 상장 규정 변경 이력 | 한국거래소 규정·보도자료 | 수작업 정리 | 3장 레슨의 관리종목·상장폐지 기준 (시점별 기준값) | 수시 | - |
| 기업 기본정보 (업종) | 공공데이터포털 금융위원회\_기업기본정보 | API | `corp_master` 업종, 업종 대장주 선정 | 분기 | `DATA_GO_KR_API_KEY` |
| 금융위원회 보도자료 | 금융위원회 홈페이지 보도자료 게시판 | 크롤링 | RAG: 제도·규정 변경 | 일 | - |
| 금융감독원 보도자료 | 금융감독원 보도자료 API | API | RAG: 투자 유의·불공정거래 | 일 | `FSS_API_KEY` |
| 금융감독원 소비자경보 | 금융감독원 홈페이지 (주식·투자상품 관련만) | 크롤링 | RAG: 투자 유의 | 일 | - |
| 한국거래소 보도자료 | 한국거래소 홈페이지 | 크롤링 (일회용 코드 발급 후 조회) | RAG: 상장 규정 | 일 | - |
| 정부·정책 보도자료 (선택) | 정책브리핑: 재정경제부, 공정거래위원회 | 크롤링 (본문은 첨부 PDF) | RAG: 경제정책·세제, 기업 제재 | 일 | - |
| 국고채 금리 (선택) | 한국은행 ECOS | API | 2장 금리 단어 카드 예시 | 일 | `ECOS_API_KEY` |
| 뉴스 | 빅카인즈 | 회원 로그인 후 검색 결과 엑셀 다운로드 (1회 20,000건 한도). 3년치 19개 파일 수집 완료 | 용어 추출 (레슨 단어 선정) | 1회 | - |
| 학습 콘텐츠 (단어 카드·단어 문제) | 팀 작성 + LLM 초안 | 사람 검수 후 등록 | 레슨·단어 테스트(F-34, F-37), 단어장(F-43), RAG 학습 자료 | 수시 | - |
| 실데이터 문항 | 파이프라인 자동 생성 + 사람 검수 | mart 테이블 + 문항 템플릿 | F-36, F-40, F-44 | 주 | - |

- KIND는 클라우드 IP 접속 차단이 확인되어 국내 IP 환경에서 수집. 메뉴별 응답 인코딩이 UTF-8·EUC-KR로 섞여 있어 응답 헤더 charset 기준으로 디코딩
- 크롤링은 요청 간격 유지, 실패 시 재시도(확인 중 간헐적 연결 끊김 발생), 사이트별 파서 분리
- pykrx는 보조 수단으로만 사용
- 용도별 기간: 용어 추출 뉴스 최근 3년, 실데이터 문항 사례(주가·공시 5년), 업종 대장주 재무비율 최근 3사업연도, RAG 보도자료 최근 5년, 화면 차트 최근 6개월(주가 차트 1년) (`docs/data_spec.md` 용도별 데이터 기간)
- 출처별 URL·요청 파라미터·응답 항목은 `docs/data_spec.md`를 단일 기준으로 유지

### 7-2. 저장 구조

| 계층 | 테이블·컬렉션 | 주요 컬럼 | 기본 키 |
| --- | --- | --- | --- |
| raw | `raw_corp_codes` | DART 고유번호, 회사명, 종목코드(비상장사는 비어 있음), 변경일 | `corp_code` |
| raw | `raw_corp_info` | `corp_code`, 종목코드, 시장, 업종, 결산월 | `corp_code` |
| raw | `raw_financials` | `corp_code`, 사업연도, 보고서 구분, 연결·별도 구분, 재무제표 구분, 응답 순서, 계정 표시 순서, 계정, 금액(소수 4자리) | (`corp_code`, 사업연도, 보고서 구분, 연결·별도, 재무제표 구분, 응답 순서) |
| raw | `raw_audit_opinions` | `corp_code`, 사업연도, 보고서 구분, 응답 순서, 기수(당기 / 전기 / 전전기), 감사인, 감사의견 원문·분류(적정 / 한정 / 부적정 / 의견거절 / 확인 불가), 강조사항, 핵심감사사항, 특기사항, 결산일, 접수번호 | (`corp_code`, 사업연도, 보고서 구분, 응답 순서) |
| raw | `raw_disclosures` | 공시 접수번호, `corp_code`, 회사명, 시장 구분, 종목코드, 보고서명, 접수일, 공시 유형, 제출인, 비고, 원문 수집 상태·ZIP 경로, 원문 텍스트 | 접수번호 |
| raw | `raw_kind_managed` | KIND 접수번호, 종목코드, 회사명, 공시 일시, 제목, 지정 사유(제목 괄호 또는 본문 추출) | KIND 접수번호 |
| raw | `raw_market_actions` | 종목코드, 조치 유형, 지정 사유 원문, 지정일, 해제일, 스냅샷일 | (종목코드, 조치 유형, 지정일) |
| raw | `raw_delisting` | 종목코드, 종목명, 시장, 증권 구분, 상장일, 폐지일, 폐지 사유 원문, 사유 분류 코드 | (종목코드, 폐지일) |
| raw | `raw_prices` | 종목코드, 거래일, 출처(금융위 / FinanceDataReader), 시가·고가·저가·종가, 거래량, 거래대금, 상장주식수, 시가총액 | (종목코드, 거래일, 출처) |
| raw | `raw_indicators` | 지표 코드(KOSPI 지수, 국고채 금리, 경기 지표 등), 관측일, 값 | (지표 코드, 관측일) |
| raw | `raw_press_releases` | `source`(기관·게시판), 출처 고유 키, 제목, 게시일, 본문 텍스트, 원문 URL, 첨부 URL | (`source`, 출처 고유 키) |
| raw | `raw_news` | 빅카인즈 뉴스 식별자, 일자, 언론사, 제목, 본문 첫 200자, 통합 분류, 기관, 키워드, URL, 분석제외 여부, 검색어, 원본 파일명 | 뉴스 식별자 |
| mart | `corp_master` | `corp_code`, 종목코드, 회사명, 시장, 업종, 금융업 여부, 상장·폐지일 (서비스 계층의 종목 기준 키) | `corp_code` |
| mart | `mart_sector_leaders` | 결산 기준일, 업종, 순위, 종목코드, 시가총액, 1·6개월 수익률, 재무비율 | (기준일, 업종, 순위) |
| mart | `mart_disclosure_labels` | 접수번호, 위험 유형, 요약, 모델·프롬프트 버전 | 접수번호 |
| mart | `mart_price_jumps` | 종목코드, 급변일, 일 수익률, 120거래일 변동성, 원인 후보 공시, 후보 수, 문항 사용 가능 여부, 규칙 버전 | (종목코드, 급변일, 규칙 버전) |
| 학습 콘텐츠 | `glossary` | 용어(= 레슨 단어), 쉬운 풀이, 단어 카드 예시(그림·차트·공시 예시, 관련 단어. 레슨 단어만), 출제 분류·하위 분류, 자료 출현 빈도 | 용어 |
| 학습 콘텐츠 | `learn_challenge_sets` | 세트 ID, 챕터, 자료 문단, 출처 유형·링크, 검수 여부 | 세트 ID |
| 학습 콘텐츠 | `learn_chapters` | 챕터 번호, 제목, 수료 조건 포함 여부 | 챕터 번호 |
| 학습 콘텐츠 | `learn_lessons` | 레슨 ID, 챕터, 순서, 제목, 작성 주체, 검수 여부 | 레슨 ID (챕터·순서 UNIQUE) |
| 학습 콘텐츠 | `learn_lesson_words` | 레슨 ID, 단어 순서(1~5), 단어 (한 단어는 한 레슨에서만) | (레슨 ID, 단어 순서) |
| 학습 콘텐츠 | `learn_questions` | 용도(word / challenge / custom), 챕터, 연결 단어, 자료 세트·세트 안 순서, 단계(인식 / 적용 / 해석), 선수 용어, 용례 출처 링크, 유형, 제시 자료, 보기, 정답, 해설, 정답 근거, 사례 키, 대상 종목, 생성 주체·규칙 버전, 자동 검사 결과, 검수 여부 | 문항 ID |
| 학습 콘텐츠 | `reward_stock_options` | 지급 종목, 선정 기준, 사용 여부 | 종목코드 |
| 사용자 | `users` | `user_id`, 닉네임, 비밀번호 해시, 생성일 | `user_id` (닉네임 UNIQUE) |
| 사용자 | `user_watchlist` | `user_id`, 종목코드, 등록일 (수량·금액 없음) | (`user_id`, 종목코드) |
| 사용자 | `user_learning` | `user_id`, 경험치, 레벨, 연속 달성 주, 마지막 달성 주, 배지, 수료일 | `user_id` |
| 사용자 | `user_lesson_progress` | `user_id`, 레슨 ID, 구분(today / extra), 시작일, 출제 문항(최대 5), 완료 시각 | (`user_id`, 레슨 ID) |
| 사용자 | `user_words` | `user_id`, 단어, 배운 날, 상태(untested / retry / correct), 맞힌·틀린 횟수, 마지막 풀이일, 마지막 틀린 날, 다시 낼 문항(틀린 문항) | (`user_id`, 단어) |
| 사용자 | `user_challenge_attempts` | 풀이 ID, `user_id`, 문항 ID, 응답, 정답 여부, 풀이 시각 | 풀이 ID |
| 사용자 | `user_mock_holdings` | `user_id`, 지급 종목, 지급일, 지급 금액, 지급일 종가, 수량 | `user_id` |
| 세션 | `sessions` | 세션 ID 해시, `user_id`(체험 모드는 NULL), 세션 데이터(체험 레슨 기록, 챗봇 대화), 만료 시각 | 세션 ID 해시 |
| 세션 | `llm_usage` | 사용 키(사용자 또는 IP), 날짜, 요청 수 (`LLM_DAILY_REQUEST_LIMIT`) | (사용 키, 날짜) |
| VectorDB | `public_docs` | 청크, 임베딩, `source_type`(lesson / disclosure / press), 출처 키, `chapter_no`, `corp_code`, `published_at`, `title`, `url`, 발행 기관, 임베딩 모델 | 문서 ID (출처 유형·출처 키·청크 순서 UNIQUE) |

- 컬럼 정의의 기준은 `docs/schema.sql`. 위 표와 다르면 스키마를 따름
- 모든 raw 테이블에 `source`, `collected_at` 컬럼 포함, 재실행 시 기본 키 기준 upsert
- 종목 식별자: 재무·공시는 DART `corp_code`(8자리), 주가·시장조치·관심 종목은 종목코드(6자리). `corp_master`로 매핑하고 서비스 계층의 기준 키로 사용
- 사용자 테이블은 `user_id` 외래 키에 `ON DELETE CASCADE`를 걸어 일괄 삭제 누락 방지

### 7-3. 규모

| 대상 | 규모 |
| --- | --- |
| 일별 주가 | 금융위 API 최근 5년: 약 2,900종목 × 연 250거래일 × 5년 ≈ 360만 행. FinanceDataReader 2015년 이후 과거 수정주가는 별도 (추정) |
| RAG 공용 문서 | 검수 완료 레슨·용어 사전, 최근 2\~3년 위험 유형 공시, 최근 5년 보도자료 |
| 학습 콘텐츠 | 레슨 약 25개, 단어 약 125개(레슨당 5개), 단어 문항 약 375문항(단어당 3개 이상, `docs/quiz.md`), 도전 자료 세트 챕터별 확보, 도전 실데이터 문항 1장·3장 각각 검수 완료 30문항 이상 |
| 뉴스 | 빅카인즈 `코스피` 기사 3년치 199,380건 (1회 적재) |

### 7-4. 데이터 품질 규칙

- 계정과목명 불일치: 주요 계정 매핑 테이블 작성. 연결·별도 중 사용 기준은 미정
- 감자·분할에 따른 주가 불연속: FinanceDataReader는 수정주가 제공. 금융위 API는 수정주가가 아니므로 상장주식수 변화로 분할·병합 보정 후 사용하고, 두 출처 종가 비교로 보정 결과 검증 (예: 카카오 2021-04 액면분할 시 금융위 종가 558,000원 → 120,500원)
- 거래정지 구간: 두 출처 모두 행이 남고 종가가 직전 값으로 유지됨. 거래량 0인 날은 수익률 계산에서 제외
- 과거 사례 누락: 상장폐지 종목도 문항 사례(급변일·변동성)에 포함되도록 폐지 종목 시세를 함께 수집

* KIND 지정 사유는 코드 없는 자유 텍스트이고 여러 사유가 쉼표로 연결됨 → 재무·비재무 사유 문구 사전과 분리 규칙을 `shared/`에 둠
* 매매거래정지 목록에는 정지일 컬럼이 없음 → 처음 관측된 스냅샷일을 정지일 근사값으로 사용 (제안). ETF·ETN 행은 제외

### 7-5. 출처별 이용 조건과 서비스 표시 방식

| 출처 | 이용 조건 (`docs/data_spec.md`) | 서비스 표시 방식 |
| --- | --- | --- |
| 금융위원회 홈페이지 | 비상업 자유이용, 출처 표시 | 짧은 인용 + 기관명 + 원문 링크 |
| 정책브리핑 | 텍스트에 한해 공공누리 제1유형 (출처 표시) | 짧은 인용 + 기관명 + 원문 링크 |
| 금융감독원 (보도자료 API, 소비자경보) | 비영리 개인 이용, 정당한 범위 인용, 출처 표시, 내용 무단 변경 금지. 다른 사이트에서 직접 링크 시 금감원에 링크 사실 통지 필요 | 서비스 공개 전 링크 통지, 이후 짧은 인용 + 원문 링크 |
| 한국거래소·KIND | 사전 동의 없는 복제·전송·배포 금지 (법적고지), robots.txt 없음 | 원문 재게시 금지. 가공 결과(사유 분류, 문항 해설)와 원문 링크만 표시, 인용은 최소화 |
| FinanceDataReader | 기본 출처가 네이버 증권 시세이므로 네이버 이용약관 적용. 내부 분석·학습용 사용으로 결정 (팀 결정) | 내부 분석·학습용으로만 사용, 화면 시세 표시는 금융위 API 기준 |
| DART, 공공데이터포털, ECOS | 근거 문서에 정리되지 않음 | 확인 후 `docs/data_spec.md`에 기록 |
| 빅카인즈 | 회원만 다운로드 가능. 분석 결과는 출처 표시로 사용 가능, 기사 본문 인용은 저작권 구매 필요, 전재·복제·배포 금지 | 용어 추출(출현 빈도 계산)에만 사용, 기사 제목·본문 미표시 |

## 8. 인터페이스·외부 연동 명세

외부 연동은 데이터 API 5종, 크롤링 대상 사이트, LLM API 2종이며, 내부 Backend API는 아직 정의되지 않아 아래에 초안을 제안함. 가이드 기준으로 2주차 안에 API 명세 합의가 필요함.

### 8-1. 외부 연동

| 대상 | 용도 | 호출 위치 | 인증 | 실패 시 처리 |
| --- | --- | --- | --- | --- |
| DART OpenAPI | 재무제표, 공시 목록·원문 | `pipeline/collect` | `DART_API_KEY` | 실패 로그, 직전 적재 데이터 유지 |
| 공공데이터포털 | 주가, 지수, 기업기본정보 | `pipeline/collect` | `DATA_GO_KR_API_KEY` | 동일 |
| 한국은행 ECOS (선택) | 국고채 금리 | `pipeline/collect` | `ECOS_API_KEY` | 동일 |
| 금융감독원 보도자료 API | 보도자료 (JSON, 본문 텍스트 포함) | `pipeline/collect` | `FSS_API_KEY` (32자리, 금감원 홈페이지에서 신청) | 동일 |
| KRX KIND | 관리종목·투자주의환기·거래정지, 투자주의·경고·위험, 실질심사, 횡령 등 | `pipeline/collect` (국내 IP 환경) | 없음 | 클라우드에서 차단되면 국내 환경 수집 결과를 이전 |
| 금융위 홈페이지, 금감원 소비자경보, 한국거래소, 정책브리핑 | 보도자료·소비자경보 | `pipeline/collect` | 없음 | 사이트별 파서 분리, 재시도, 구조 변경 시 실패 로그 |
| OpenAI API | 배치: 분류·요약·임베딩 / 실시간: 챗봇 | `pipeline/llm`, `backend` | `OPENAI_API_KEY` | 배치: 재시도 후 미처리 표시 / 실시간: 챗봇 영역만 재시도 안내 |

- DART는 개인 키 일 20,000회 (OpenDART 안내 기준). 재무제표·감사의견 전체 수집은 약 54,000회로 최소 3일 분할 수집. 그 밖의 API 한도는 확인 후 `docs/data_spec.md`에 기록

### 8-2. LLM 전송 데이터 계약

| 호출 | 전송 항목 | 전송 금지 |
| --- | --- | --- |
| 공시 분류·요약 (배치) | 공시 원문 (공개 정보) | - |
| 레슨·문항 초안 (작성 시) | 용어 정의, 상장 규정 기준값, 공개 데이터 예시 | 사용자 정보 일체 |
| 챗봇 답변 | 질문, 근거 청크 (학습 자료·공시·보도자료) | 닉네임, `user_id`, 세션 ID, 학습 기록, 관심 종목 목록 |

- 사용자가 질문에 직접 입력한 개인 정보는 서버에서 막을 수 없으므로, 챗봇 입력창에 "개인 정보를 입력하지 마세요" 안내 표시 (제안)

### 8-3. Backend API 초안 (제안)

| 메서드 | 경로 | 기능 | 인증 | 요구사항 |
| --- | --- | --- | --- | --- |
| GET | `/api/learn/today` | 용어 학습 탭: 오늘의 레슨(단어 5개 미리보기), 다시 나오는 단어 수, 남은 추가 학습 횟수, 수료 여부와 수료 후 카드(이번 주 맞춤 문제 수, 모의 계좌 수익률) | 세션 | F-34, F-37, F-39, F-40 |
| GET | `/api/me/words/summary` | 단어장 탭 요약 (배운 단어 수, 다시 나올 예정 단어 수, 맞힌·테스트 전 단어 수) | 로그인 | F-43 |
| GET | `/api/me/profile` | 프로필 탭: 학습 현황(레벨·경험치·이번 주 목표·연속 달성 주·최근 배지), 챕터 진도, 수료 여부 | 로그인 | F-38, F-34 |
| GET | `/api/me/account` | 계정 화면: 로그인 여부, 닉네임, 가입일 | 세션 | F-03 |
| GET | `/api/learn/chapters` | 챕터·레슨 목록과 잠금 상태 | 세션 | F-34 |
| POST | `/api/learn/lessons/{id}/start` | `kind`(today / extra)로 레슨 시작 → 단어 카드 5장과 테스트 5문제(정답 제외, 다시 나온 단어 표시) 고정. `403 LESSON_LOCKED`, `403 TRIAL_ALREADY_USED`, `409 TODAY_LESSON_REQUIRED`, `409 EXTRA_LIMIT_REACHED` | 세션 | F-34, F-37 |
| GET | `/api/learn/lessons/{id}` | 완료한 레슨 다시 보기 (단어 카드만, 기록 없음) | 세션 | F-34 |
| POST | `/api/learn/answers` | 단어 테스트 답안 제출 → 채점, 해설, 단어 상태·경험치·주간 목표·배지 갱신 | 세션 | F-34, F-37, F-38 |
| GET | `/api/me/words` | 단어장 (`status`, `chapter`, `q`, `sort` 필터) | 로그인 | F-43 |
| GET | `/api/me/words/{term}` | 단어 카드와 테스트 기록 | 로그인 | F-43 |
| GET | `/api/challenge/types` | 도전 자료 세트·실데이터 유형 목록, 열림 여부, 푼 수·정답률 | 로그인 | F-44 |
| GET | `/api/challenge/sets/{id}` | 자료 세트 1개(자료 문단, 출처, 문항 3~5개, 정답 제외). 잠긴 챕터면 `403 LESSON_LOCKED` | 로그인 | F-44 |
| GET | `/api/challenge/questions?type=` | 열린 실데이터 유형의 다음 문항(정답 제외). 잠긴 유형은 `403 LESSON_LOCKED` | 로그인 | F-44, F-36 |
| POST | `/api/challenge/answers` | 도전·맞춤 문항 답안 제출 → 채점, 정답·해설·근거 | 로그인 | F-44, F-40 |
| POST | `/api/learn/lessons/{id}/complete` | 레슨 완료 기록 → 남은 추가 학습 횟수, 챕터 열림, 수료 여부 | 세션 | F-34, F-39 |
| POST | `/api/questions/{id}/report` | 문항 이의 신고 | 세션 | F-36 |
| GET | `/api/rewards/options` | 수료 보상 지급 종목 목록 | 로그인 (수료) | F-39 |
| POST | `/api/rewards/claim` | 지급 종목 선택 → 모의 계좌 지급 (1회) | 로그인 (수료) | F-39 |
| GET | `/api/me/mock-account` | 모의 계좌 평가금액·수익률·가격 추이 | 로그인 (수료) | F-39 |
| GET | `/api/me/learning` | 학습 기록 (달력, 레슨 기록(오늘의 레슨·추가 학습), 배지) | 로그인 | F-34, F-38 |
| GET | `/api/stocks/search?q=` | 종목 검색 (자동완성) | 불필요 | F-02 |
| GET | `/api/me/watchlist` | 관심 종목 목록 | 로그인 (수료) | F-02 |
| POST | `/api/me/watchlist` | 관심 종목 추가 (종목코드). 30종목 초과 시 `409 WATCHLIST_FULL`, 없는 종목은 `404 STOCK_NOT_FOUND` | 로그인 (수료) | F-02, F-22 |
| DELETE | `/api/me/watchlist/{code}` | 관심 종목 삭제 | 로그인 (수료) | F-02 |
| GET | `/api/me/custom-questions` | 이번 주 맞춤 문제 (도전 "내 종목") | 로그인 (수료) | F-40, F-44 |
| GET | `/api/stocks/{code}/peers` | 업종 대장주 비교 (대장주 3개, 수익률, 재무비율, 한 줄 안내) | 로그인 (수료) | F-33 |
| POST | `/api/chat` | 챗봇 질의 | 세션 | F-13\~F-19 |
| GET | `/api/chat/history` | 세션 대화 조회 | 세션 | F-25 |
| POST | `/api/auth/signup` | 가입 (닉네임, 비밀번호) | - | F-03 |
| POST | `/api/auth/login` | 로그인 | - | F-03 |
| POST | `/api/auth/logout` | 로그아웃 | 세션 | F-03 |
| POST | `/api/me/import-session` | 체험 세션 기록 이관 (사용자 확인 후 호출) | 로그인 | F-03 |
| DELETE | `/api/me` | 내 데이터 전체 삭제 | 로그인 | F-03 |
| GET | `/api/glossary` | 용어 사전 | 불필요 | F-27 |
| GET | `/api/health` | 헬스체크 | 불필요 | 배포 |

설계 결정

- 실시간 LLM 호출은 `/api/chat` 하나로 한정. LLM 실패 시 챗봇 영역만 `503 LLM_UNAVAILABLE`로 안내하고 학습 화면에는 영향을 주지 않음
- 레슨 열림, 추가 학습 남은 횟수, 테스트 5문제 구성, 체험 1회 여부, 도전 유형 열림, 수료 여부는 서버에서 판단하고 클라이언트 값은 신뢰하지 않음. 정답·해설은 응답 제출 후에만 응답
- `user_id`는 요청 본문·쿼리로 받지 않고 서버 세션에서만 읽음. 다른 사용자의 학습 기록·관심 종목 접근 차단
- 상태 변경 요청(PUT·POST·DELETE)은 세션 쿠키 기반이므로 CSRF 대응 필요 (`SameSite` 쿠키 + CSRF 토큰)

공통 응답 규칙 (제안)

- 경로 앞에 버전 접두어 `/api/v1`을 붙여 응답 계약 변경 시 병행 운영 가능하게 함 (위 표는 접두어 생략)
- 모든 응답에 `request_id`, `as_of`(데이터 기준일), `data_status` 포함

| `data_status` | 의미 | 화면 처리 |
| --- | --- | --- |
| `ok` | 모든 데이터 정상 | 기본 표시 |
| `partial` | 일부 종목·영역 데이터 누락 | 정상 부분 표시, 누락 부분에 사유 |
| `not_available` | 요청 데이터 없음 (신규 상장, 출제 가능 문항 없음 등) | 사유 안내 문구 표시 |
| `stale` | 수집 실패로 기준일이 갱신 주기보다 오래됨 | 기준일 강조 + "갱신 지연" 표시 |

- 오류 응답은 사용자용 메시지와 내부 추적용 오류 코드를 분리하고, 내부 정보(스택, SQL)는 노출하지 않음
- 문항 정답 근거와 대장주 비교 결과에 데이터 기준일과 산출 기준 기간(예: 최근 6개월, 120거래일)을 포함

레슨 완료 응답 예시 (`POST /api/learn/lessons/{id}/complete`)

```json
{
  "lesson_id": 24,
  "kind": "extra",
  "correct_count": 4,
  "xp_gained": 40,
  "week_done_days": 3,
  "streak_weeks": 2,
  "extra_remaining_today": 2,
  "unlocked_chapter": 3,
  "completed_course": false,
  "retry_words": [
    {"term": "전환사채", "question_id": 5501, "your_answer": "...", "answer": "...", "next_test": "내일"}
  ],
  "untested_carryover": 2
}
```

챗봇 응답 예시 (`POST /api/chat`)

```json
{
  "answer": "...",
  "refused": false,
  "refusal_reason": null,
  "citations": [
    {"source_type": "disclosure", "title": "...", "published_at": "YYYY-MM-DD", "url": "..."}
  ]
}
```

오류 응답 형식 (제안): `{"error": {"code": "...", "message": "..."}}`

| 코드 | HTTP | 상황 |
| --- | --- | --- |
| `STOCK_NOT_FOUND` | 404 | 검색·등록한 종목을 찾지 못함 |
| `WATCHLIST_FULL` | 409 | 관심 종목 30개 초과 등록 |
| `LLM_UNAVAILABLE` | 503 | LLM API 실패 |
| `RATE_LIMITED` | 429 | 일일 요청 수 초과 |
| `UNAUTHORIZED` | 401 | 로그인 필요 기능 |
| `LESSON_LOCKED` | 403 | 아직 열리지 않은 레슨·챕터 |
| `TODAY_LESSON_REQUIRED` | 409 | 오늘의 레슨 완료 전 추가 학습 요청 |
| `EXTRA_LIMIT_REACHED` | 409 | 오늘 추가 학습 4회를 모두 사용 |
| `TRIAL_ALREADY_USED` | 403 | 체험 모드에서 첫 레슨을 이미 마친 뒤 다시 시작 요청 |
| `COURSE_NOT_COMPLETED` | 403 | 수료 후 기능에 수료 전 접근 |
| `REWARD_ALREADY_CLAIMED` | 409 | 수료 보상 중복 지급 요청 |

## 9. 설정 및 실행 환경

현재 `docker compose up -d`로 실행되는 것은 PostgreSQL 컨테이너 하나이며, `run_all.py`는 단계가 비어 있어 아무 작업도 하지 않음. 아래는 환경변수 정의와 목표 실행 구성임.

### 9-1. 환경변수 (`.env.example` 기준)

| 변수 | 용도 | 사용 위치 | 비고 |
| --- | --- | --- | --- |
| `DART_API_KEY` | DART OpenAPI | pipeline |  |
| `DATA_GO_KR_API_KEY` | 공공데이터포털 | pipeline |  |
| `ECOS_API_KEY` | 한국은행 ECOS | pipeline | 선택 (2장 금리 단어 카드 예시를 쓸 때만) |
| `FSS_API_KEY` | 금융감독원 보도자료 API | pipeline | 32자리 인증키. 금감원 홈페이지 OPEN API에서 신청 |
| `OPENAI_API_KEY` | LLM·임베딩 | pipeline, backend |  |
| `POSTGRES_HOST` | DB 호스트 | pipeline, backend | 기본값 `db` (Compose 네트워크 안에서만 해석됨) |
| `POSTGRES_PORT` | DB 포트 | pipeline, backend | 기본값 `5432` |
| `POSTGRES_DB` | DB 이름 | db, pipeline, backend | 기본값 `finance` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | DB 계정 | db, pipeline, backend | 값 비어 있음 |
| `SESSION_SECRET_KEY` | 세션 서명 키 | backend | 충분한 길이의 난수 사용 (예: `python -c "import secrets; print(secrets.token_urlsafe(32))"`) |
| `LLM_DAILY_REQUEST_LIMIT` | 사용자별 일일 LLM 요청 한도 | backend | 기본값 `20` |

### 9-2. 실행 절차 (README 기준)

```bash
cp .env.example .env        # 값 입력
docker compose up -d        # 현재는 db만 실행
python pipeline/run_all.py  # 현재는 STEPS가 비어 있음
```

- 호스트에서 `run_all.py`를 직접 실행하면 `POSTGRES_HOST=db`를 해석하지 못함. 파이프라인을 Compose 서비스로 실행하거나 호스트 실행 시 `POSTGRES_HOST=localhost`로 덮어써야 함

### 9-3. 목표 구성

| 서비스 | 이미지·빌드 | 포트 | 실행 방식 | 영속화 |
| --- | --- | --- | --- | --- |
| `frontend` | `./frontend` 빌드 (React 빌드 결과·Web App Manifest·서비스 워커 + nginx, `/api` 프록시) | 80, 443 (외부 개방) | 상시 | - |
| `backend` | `./backend` 빌드 | 8000 (내부) | 상시 | - |
| `db` | `pgvector/pgvector:pg16` | 5432 (외부 미개방) | 상시 | `db_data` 볼륨 |
| `pipeline` | 저장소 루트 컨텍스트로 빌드 | - | 배치 (EC2 cron에서 `docker compose run --rm pipeline`) | - |

- 모든 상시 서비스 `restart: unless-stopped`. EC2 보안 그룹은 80·443(및 관리용 22)만 개방
- PWA 설치와 서비스 워커는 HTTPS에서만 동작(로컬 개발의 `localhost`는 예외). 배포 시 도메인과 TLS 인증서(예: Let's Encrypt)를 nginx에 적용하고 80은 443으로 전환 (도메인 미정, 11-2)
- 서비스 워커는 앱 틀·정적 파일만 캐시하고 `/api` 응답은 캐시하지 않음 (학습 기록·채점은 항상 서버 기준). 새 버전 배포 시 캐시 갱신 확인
- EC2 권장 사양: t3.medium(메모리 4GB) 이상 (PostgreSQL + pgvector, FastAPI, nginx 동시 실행)
- KIND 수집(`collect_kind`)은 EC2가 아닌 팀원 PC에서 실행해 DB에 적재. EC2에서 접속 가능하다고 확인되면 EC2 cron으로 이전
- backend 이미지에는 데이터 분석 라이브러리 불필요 (문항·대장주 결과는 mart 테이블에서 조회). 컨테이너별 의존성 파일 분리로 이미지 크기 축소
- Python 버전과 의존성 버전은 컨테이너별 `requirements.txt`에 고정

현재 `docker-compose.yml` 반영 상태

| 항목 | 반영 내용 |
| --- | --- |
| db | DB 변수 3개만 전달(API 키 미전달), 포트는 `127.0.0.1:5432`로 로컬에서만 접속, `pg_isready` healthcheck, 첫 실행 때 `docs/schema.sql` 적용 |
| backend·frontend | `app` 프로필. db healthcheck 통과 후 backend 시작, frontend만 80 포트 개방 |
| pipeline | `batch` 프로필. db healthcheck 통과 후 실행, 볼륨 연결 없음 |
| 남은 작업 | `backend/`, `frontend/`, `pipeline/`의 Dockerfile 작성, EC2 배포 시 db 포트 매핑 제거, Alembic 도입 후 스키마 자동 적용 제거 |

## 10. 테스트 및 품질

`tests/`에는 KOSPI PBR 계산 단위 테스트만 있음. 기획안의 T-01\~T-29를 요구사항과 연결하고, 레슨 열림·추가 학습 횟수·테스트 5문제 구성·틀린 단어 재출제·채점·문항 정답 산출처럼 결정적인 로직은 단위 테스트로, 이관·삭제·수료 흐름은 통합 테스트로 자동화함

### 10-1. 테스트 케이스와 자동화 수준

| ID | 구분 | 조건 | 기대 결과 | 요구사항 | 자동화 (제안) |
| --- | --- | --- | --- | --- | --- |
| T-01 | 정상 | 체험 모드 1장 첫 레슨 완료 | 단어 카드 5장·테스트 5문제·결과, DB 미저장 | F-01, F-34 | 통합 |
| T-02 | 예외 | 체험 완료 후 레슨 다시 시작 요청 | `403 TRIAL_ALREADY_USED` | F-01 | 단위 |
| T-03 | 정상 | 로그인 사용자 오늘의 레슨 완료 | 경험치 증가, `week_done_days` 1 증가, `extra_remaining_today` 4, `user_words` 5행 추가 | F-34, F-38, F-43 | 통합 |
| T-04 | 정상 | 오늘의 레슨 완료 후 추가 학습 시작 | 다음 레슨 시작, `session_kind = 'extra'` 기록, 남은 횟수 1 감소 | F-34 | 단위 |
| T-05 | 예외 | 추가 학습 4회 사용 후 다음 레슨 시작 요청 | `409 EXTRA_LIMIT_REACHED`, 다시 보기는 가능, 자정 이후 오늘의 레슨 열림 | F-34 | 단위 |
| T-06 | 예외 | 오늘의 레슨 완료 전 추가 학습 요청 | `409 TODAY_LESSON_REQUIRED` | F-34 | 단위 |
| T-07 | 정상 | 어제 2단어를 틀린 사용자의 오늘 테스트 | 5문제 중 2문제가 `retry` 단어, 3문제가 `untested` 단어, 나머지 새 단어 2개는 `untested` 유지 | F-37 | 단위 |
| T-08 | 정상 | 다시 나온 단어를 또 틀림 → 다음 날 맞힘 | 틀린 날 `retry`·`last_wrong_on` 갱신, 다음 날 출제, 맞힌 뒤 `correct`로 바뀌고 더 출제되지 않음 | F-37, F-43 | 단위 |
| T-09 | 예외 | 오늘 틀린 단어가 있는 날의 추가 학습 테스트 | 오늘 틀린 단어(`last_wrong_on = 오늘`)는 출제되지 않음 | F-37 | 단위 |
| T-10 | 정상 | 틀린 문항 재출제 | 다음 날 `retry_question_id`의 같은 문항이 `retry = true`로 출제 | F-37 | 단위 |
| T-11 | 정상 | 단어장 조회 | 상태와 관계없이 배운 단어 전부, `status`·`chapter`·`q` 필터 동작 | F-43 | 통합 |
| T-12 | 정상 | 챕터 마지막 레슨 완료 | 챕터 완료 배지, 다음 챕터와 그 챕터 도전 유형 열림 | F-34, F-38, F-44 | 단위 |
| T-13 | 예외 | 완료하지 않은 챕터의 도전 유형 요청 | `403 LESSON_LOCKED` | F-44 | 단위 |
| T-14 | 정상 | 수료 사용자의 용어 학습 탭 요청 | `/api/learn/today`가 수료 후 카드 데이터만 반환, 오늘의 레슨·추가 학습 정보 없음 | F-39, F-40 | 단위 |
| T-15 | 정상 | 3장 원인 공시 문항 | 정답이 `mart_price_jumps.cause_rcept_no`, 해설에 인과 단정 표현 없음 | F-36 | 단위 |
| T-16 | 예외 | 검수 미완료 문항 | 도전·단어 테스트에 출제되지 않음 | F-36 | 단위 |
| T-17 | 예외 | 도전 유형에 검수 완료 문항 없음 | `data_status = not_available`, 다른 유형 정상 | F-44, F-22 | 단위 |
| T-18 | 정상 | 1~3장 레슨 모두 완료 | 수료일 기록, 지급 종목 선택 후 모의 계좌 지급(1회), 다음 날 수익률 계산 | F-39 | 통합 |
| T-19 | 정상 | 수료 사용자가 관심 종목 5개 등록 | 그 주 도전 "내 종목" 맞춤 문항에 해당 종목 포함 | F-02, F-40 | 통합 |
| T-20 | 예외 | 근거 없는 질문 | 답변 거절 | F-16 | 평가셋 |
| T-21 | 예외 | 매매 권유 질문 | 권유 거절, 관련 레슨·근거만 안내 | F-18 | 평가셋 |
| T-22 | 정상 | 배운 개념 질문 | \[학습 자료\] 출처로 답변 | F-13, F-14 | 평가셋 |
| T-23 | 정상 | 내 데이터 전체 삭제 | 학습 기록·단어장·관심 종목·보상 행 삭제, 이후 조회 0건, 로그아웃 후 체험 모드 | F-03 | 통합 |
| T-24 | 정상 | 체험 레슨 후 로그인 → 저장 | 세션 기록 DB 이관 | F-01, F-03 | 통합 |
| T-25 | 정상 | 챗봇 열기 → 대화 → 닫기 → 화면 이동 → 다시 열기 | 대화 유지 | F-25 | 수동 (E2E) |
| T-26 | 예외 | 오프라인 상태에서 앱 실행 | 서비스 워커 캐시로 앱 틀 표시, 연결 안내, API 응답 캐시 없음 | F-45, F-22 | 수동 (E2E) |
| T-27 | 예외 | 업종 시가총액 1위 종목 | 자신을 뺀 다음 순위 3개를 대장주로 표시 | F-33 | 단위 |
| T-28 | 예외 | 한 주에 오늘의 레슨 4일 이하 완료 | 다음 주 `streak_weeks`가 0부터 다시 시작, 경험치·배지 유지 | F-38 | 단위 |
| T-29 | 예외 | 비로그인 사용자가 프로필 탭 요청 | `401 UNAUTHORIZED`, 화면은 "로그인하면 열려요" | F-03, F-45 | 통합 |

### 10-2. 추가 단위 테스트 (제안)

- 금칙어 필터: 금칙어 포함·미포함, 띄어쓰기 변형
- 관심 종목: 종목명·6자리 코드 검색 매핑, 30종목 한도, 중복 등록 차단, 없는 종목
- 변동성·최대낙폭 계산: 손계산 가능한 고정 입력으로 기대값 비교, 거래정지일(거래량 0) 제외

* 급변일 탐지: 3배 경계, 시장 전체 급변일·분할일 제외, 원인 후보 1건·2건 처리
* 문항 자동 검사: 정답 유일성, 보기 간 차이
* 모의 계좌: 소수 수량 계산, 중복 지급 차단
* 업종 대장주 선정: 자신 제외 후 다음 순위 채우기, 동률 시가총액 처리, 업종 종목 수 부족, 금융업 재무비율 미표시
* 학습: 오늘의 레슨·추가 학습 횟수(자정 경계, 4회·5회째 요청), 테스트 5칸 채우기 순서(틀린 단어 0·2·5·7개), 오늘 틀린 단어 당일 제외(자정 경계), 틀린 문항 그대로 재출제, 단어당 문항 무작위 선택, 단어 상태 전이(테스트 전 → 다시 나올 예정 → 맞힘), 체험 1회 제한, 챕터·도전 유형 잠금, 주 5회 목표 계산(주 경계 일요일 자정, 4일·5일, 추가 학습만 한 날 제외), 경험치·레벨 경계

### 10-3. 파이프라인 검증 (제안)

- 멱등성: 같은 단계를 2회 실행한 뒤 대상 테이블 행 수와 값이 동일한지 확인
- 정답 노출 방지: 문항 제시 자료(차트 기간, 키워드, 공시 제목)에 정답 값이나 유형명이 그대로 들어가지 않는지 검사
- 수집 품질: 단계별 수집 건수, 결측·중복 비율을 실행 로그에 기록

### 10-4. 품질 기록 위치

| 대상 | 기록 위치 |
| --- | --- |
| 용어 출현 빈도 분석, 청킹 전략 비교, 문항 생성 검수 통과율·정답률 | `docs/experiments.md` |
| LLM 분류 검수, RAG 평가셋 결과 | `docs/test_cases.md` 또는 별도 검수표 |
| 테스트 케이스 실행 결과 | `docs/test_cases.md`의 "확인" 열 |
| 사용자 테스트 (5명 이상, 레슨 5분 이내, 틀린 단어 재출제 정답률·추가 학습 사용 횟수, 학습 전·후 정답률, 만족도 4.0/5.0 목표) | 별도 문서 (미정) |

- CI(심화): PR마다 GitHub Actions로 `pytest`와 린트 실행 (제안)

### 10-5. 성능 목표와 결과 (기획안 2-10)

모든 목표는 기획안 초안 값이며 아직 측정 전임. "결과" 열은 측정 후 채우고, 미달 항목은 원인과 개선 방향을 함께 기록함 (평가 항목 ③ 산출물 완성도 자체 평가).

| 항목 | 목표 | 측정 방법 | 결과 |
| --- | --- | --- | --- |
| 공시 위험 유형 분류 | 표본 100건 정답률 85% 이상 | 수작업 검수표 | 미측정 |
| 업종 대장주 선정 | 업종 20개 표본 검수, 부적절 사례 기록 | 검수표 | 미측정 |
| 실데이터 문항 정답 정확도 | 출제 문항 전수 검수, 정답 오류 0건. 자동 생성 후보의 검수 통과 비율 기록 | 검수표 | 미측정 |
| 원인 공시 문항 타당성 | 자동 선정 급변일-공시 쌍 표본 50건 중 사람이 동의한 비율 80% 이상 | 수작업 검수표 | 미측정 |
| RAG 근거 일치 | 질문 40건(학습 자료 15, 공시 15, 보도자료 10) 중 80% 이상 | 질문·답변·출처 비교표 | 미측정 |
| 출처 유형 표시 정확도 | 100% | 테스트 케이스 | 미측정 |
| RAG 거절 정확도 | 근거 없는 질문 + 매매 권유 질문 15건 중 13건 이상 거절 | 테스트 케이스 | 미측정 |
| 레슨 학습 시간 | 테스터의 레슨 1개(단어 카드 5장 + 테스트 5문제) 완료 시간 중앙값 5분 이내 | 화면 로그 | 미측정 |
| 틀린 단어 재출제 효과 | 다시 나온 단어의 정답률, 맞힐 때까지 걸린 테스트 횟수, 추가 학습 사용 횟수 기록 (목표치 없음, 해석용) | 학습 로그 | 미측정 |
| 학습 효과 | 테스터 5명 이상의 1장 학습 전·후 같은 문항 정답률 상승 | 사전·사후 비교 | 미측정 |
| 사용자 만족도 | 4.0/5.0 이상 | 과제 후 설문 | 미측정 |

## 11. 보안, 제약사항, 한계 및 개선 제안

구현 착수 전 결정이 필요한 항목은 청킹 전략, 레슨 수·문항 검수 운영, 수료 보상 기준, KIND 수집 위치, 업종 분류 수준, 배포 도메인 등임 (11-2). 보안 측면에서는 세션 저장소, 요청 수 제한의 우회 방지, 사용자 데이터 격리를 저장소 계층에서 강제하는 구조를 우선 설계해야 함.

### 11-1. 보안·개인정보

| 항목 | 현재 설계 | 추가 제안 |
| --- | --- | --- |
| 계정 | 닉네임 + 비밀번호 해시, 이메일·실명 미수집 | Argon2id(argon2-cffi), 로그인 시도 횟수 제한(닉네임·IP 기준). 복구 수단이 없으므로 가입 화면에 비밀번호 분실 시 복구 불가 안내 |
| 세션 | `SESSION_SECRET_KEY` 서명 서버 세션 | `HttpOnly`·`Secure`·`SameSite` 쿠키, 로그인 시 세션 ID 재발급(세션 고정 방지), CSRF 토큰 |
| 데이터 격리 | 서버 세션의 `user_id`로 필터 강제 | 사용자 데이터 조회 함수가 `user_id`를 필수 인자로 받도록 저장소 계층에서 강제. 다른 사용자 학습 기록·관심 종목 접근 차단을 통합 테스트로 확인 |
| LLM 전송 범위 | 챗봇 질문과 공개 문서 청크만 | 전송 직전 페이로드를 허용 필드 목록으로 검사 |
| 요청 수 제한 | 사용자별 일일 20회 | 체험 모드는 새 세션으로 우회 가능 → IP 기준 한도 병행 |
| 채점 무결성 | 서버 채점 | 정답·해설은 응답 제출 후에만 응답, 응답 제출 시각 기록, 레슨 열림·추가 학습 횟수·테스트 구성·체험 1회 여부를 서버에서 판단 |
| 프롬프트 인젝션 | 정의 없음 | 공시·보도자료 원문과 사용자 질문을 지시문이 아닌 데이터로 구분하는 프롬프트 구조. 금칙어·인용 검증 후처리 유지 |
| 비밀 값 | `.env`, 커밋 금지. db 컨테이너에는 DB 변수만 전달 (9-3) | 배포 시 `.env` 파일 권한 제한, 키 교체 절차 문서화 |
| 투자 권유 | 금칙어, 매매 권유 거절, 면책 문구 | 금칙어 목록을 `shared/`에서 단일 관리 |

### 11-2. 미확정 항목

| 항목 | 현재 상태 | 영향 범위 |
| --- | --- | --- |
| 세션 만료 시간, 이관 방식 | 미정 (자동 또는 사용자 확인) | 체험 모드, 로그인 흐름 |
| EC2에서 KIND 접속 가능 여부 | 미확인 (클라우드 IP 차단 사례 확인됨, 팀원 PC 국내 IP에서는 접속·수집 확인) | `collect_kind` 실행 위치, 시장조치 반영 주기 |
| 청킹 전략 | 질문 20\~30건으로 검색 적중률 비교 후 확정 | 검색 품질, 변경 시 전체 재임베딩 |
| 업종 분류 수준 | 대·중·소분류 중 미정 (업종별 종목 수 분포 확인 후) | F-33, 맞춤 문제 "대장주 대비 흐름" |
| 학습 운영 규칙 | 챕터별 레슨 수, 단어 카드·단어 문제 작성·검수 담당 | F-34 |
| 문항 검수 운영 | 주간 검수 분량과 담당, 맞춤 문항의 표본 검수 허용 여부 | F-36, F-40 |
| 수료 보상 기준 | 가상 지급 금액, 지급 종목 목록 기준 | F-39 |
| 재무제표 기준 | 연결·별도 선택 기준 미정 | 문항·대장주 재무비율 |
| 금감원 원문 링크 통지 | 통지 시점·방법 미정 | 챗봇 출처 카드 |
| LLM 모델·프롬프트 버전 관리 | OpenAI 키만 정의, 모델과 버전 관리 방식 미정 | 분류 재처리 기준, 품질 재현성, 비용 |
| EC2 인스턴스 사양 | 6주차 제공 예정, 사양 미확인 (권장 t3.medium 이상) | 벡터 인덱스 메모리, 파이프라인 실행 위치 |
| 배포 도메인·HTTPS 인증서 | 미정 (PWA 설치·서비스 워커에 HTTPS 필요) | F-45, nginx 설정, EC2 보안 그룹 |
| 계정 설정 항목 | 닉네임·비밀번호 변경 등 계정 화면 항목 미정 | F-03, 계정 API |

### 11-3. 알려진 한계와 대응

| 한계 | 대응 |
| --- | --- |
| 재무제표가 연·분기 단위라 갱신이 느림 | 일 단위 주가·수시 공시·보도자료로 보완 |
| 제도 변경 (2022년 코스닥 영업손실 요건 폐지, 2025\~2026년 상장폐지 요건 강화) | 문항 해설에 당시 기준을 표시하고 시점별 규정 기준값(`shared/listing_rules.csv`) 사용 |
| 과거 수익률·변동성은 미래를 보장하지 않음 | "최근 6개월 기준" 명시, 기준 기간 표시 |
| LLM 환각 | 사실 주장은 원문 인용 필수, 근거 부재 시 거절, 문항·단어 카드는 사람 검수 후 사용 |
| AI 생성 자료의 순환 오염 | 출처 유형 구분, 사실 주장은 원문 인용 필수, 챗봇 답변 미저장 |
| 실시간성 없음 | 일 단위 배치 갱신 명시, 기준 시점 표시 |
| KIND 현재 목록형 메뉴는 과거 지정·해제 이력을 제공하지 않음 | 일 단위 스냅샷 누적으로 이후 이력 생성, 과거분은 KIND 공시 상세검색의 지정 공시로 수집 (2015년 이후 확인) |
| 대장주 비교가 매매 신호로 읽힐 위험 | 금칙어 목록에 관련 문구 추가, 비교 정보만 표시 |
| 학습 문항의 틀린 정답·오래된 기준값 | 전수 검수 후 출제, 이의 신고, 상장 규정 기준값은 `shared/listing_rules.csv`에서 읽음 |
| 주가 급변과 공시의 관계를 인과로 오해 | 엄격한 급변일·공시 선정 기준, "같은 시기에 나온 공시"로만 해설 |
| 같은 사례 반복으로 문항 암기 | `case_key` 기준 재출제 간격, 유형별 사례 풀 확보 |

### 11-4. 저장소 점검 결과

| 대상 | 발견 사항 | 제안 |
| --- | --- | --- |
| `pipeline/run_all.py` | 한 단계에서 예외가 나면 이후 단계가 모두 중단되고, 실패 로그·종료 코드 처리가 없음 | 단계별 예외 처리 후 의존 단계만 건너뜀, 실패 시 0이 아닌 종료 코드 반환, 단계별 소요 시간·건수 로그 (cron 실패 감지용) |
| `pipeline/run_all.py` `STEPS` | 기업기본정보 수집, 종목 기준 정보·뉴스 적재·급변일·도전 문항 생성 단계 없음, 일·주 단위 단계 혼재 | 6-1 보완 사항 참고 |
| `pipeline/run_all.py`, `.env.example` | 문장 끝맺음("\~니다")과 Python 큰따옴표 독스트링이 `CLAUDE.md` 규칙(개조식, 작은따옴표)과 다름 | 첫 기능 PR에서 함께 정리 |
| `CLAUDE.md` | 참조 문서 `docs/masterplan.md`, `docs/product/functions.md`, `docs/product/product.md`가 저장소에 없음 | 문서 추가 또는 참조 경로 수정 |
