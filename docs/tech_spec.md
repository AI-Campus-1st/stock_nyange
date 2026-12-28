# 스톡냥이 (Stock_NyangE) 기술 명세서

Nov 30, 2026 · @안현우

## 1. 문서 개요

본 명세는 기획안 v4의 기능을 모듈·데이터·인터페이스 단위로 정리한 개발 기준 명세임. 구현된 항목은 코드 기준으로 적고, 구현하지 않은 항목은 "미구현" 또는 "후속"으로 표시함. 화면 구성은 `docs/screen_spec.md`에서 다룸.

| 항목 | 내용 |
| --- | --- |
| 기준 저장소 | [AI-Campus-1st/stock\_nyange](https://github.com/AI-Campus-1st/stock_nyange) |
| 기준 브랜치 | `develop` |
| 근거 문서 | `docs/guide/기획안_스톡냥이_v4.md`, `docs/system_architecture.md`, `docs/data_spec.md`, `docs/repo_structure.md`, `docker-compose.yml`, `.env.example`, `pipeline/run_all.py` |
| 대상 독자 | 팀원(데이터 파이프라인, 분석·ML, LLM·RAG, 서비스·배포), 멘토 |
| 범위 | 아키텍처, 기술 스택, 모듈·데이터·인터페이스 명세, 실행 환경, 테스트, 보안 |
| 문서 성격 | 구현된 코드와 앞으로 구현할 설계를 함께 적은 개발용 명세. 저장소에 코드가 없는 항목은 구현 완료로 간주하지 않음 |

### 현재 구현 상태

| 경로 | 상태 |
| --- | --- |
| `pipeline/run_all.py` | `--schedule` 5종(daily / weekly / community / news / local)으로 단계를 순서대로 실행. 단계가 실패하면 기록하고 다음 단계를 진행하며, 실패가 있으면 종료 코드 1. 같은 주기 중복 실행은 파일 잠금으로 막음(종료 코드 2). 실행 기록은 `pipeline_runs`와 `data/logs/run_all.log` |
| `docker-compose.yml` | `db`(pgvector/pgvector:pg16)는 기본 실행. backend·frontend는 `app` 프로필, pipeline은 `batch` 프로필, 관리자 웹은 `admin` 프로필(호스트 127.0.0.1:8502). 서비스별 `Dockerfile` 작성됨 |
| `docs/data_spec.md` | 출처별 수집 방법·요청 파라미터·이용 조건, 수집 확인 결과, 용도별 데이터 기간 |
| `docs/schema.sql` | 테이블 69개 (raw 13, mart 9, 학습 콘텐츠 12, 사용자·세션 21, 벡터 1, 커뮤니티 5(심화), 관리자 7, 파이프라인 운영 1). 설계 기준 문서, 실제 생성은 Alembic 마이그레이션(`migrations/versions/` 0001\~0029) |
| `docs/requirements.md` | 요구사항 37개 (필수 23, 선택 5, 심화 9) |
| `docs/experiments.md`, `docs/test_cases.md` | `experiments.md`는 실데이터 문항 생성, 커뮤니티 판별·머신러닝 1차 필터 실험 기록(청킹 비교는 미작성). `test_cases.md`는 표 머리글만 있음 |
| `pipeline/collect/` | 운영 수집: 주가 `krx_daily_prices.py`, 지수 `fsc_index.py`, 공시 목록·원문 `dart_disclosures_collect.py`, 고유번호 `dart_corp_codes.py`, 재무제표·감사의견 `dart_full_collect.py`, 기업기본정보 `fsc_corp_info.py`, 금리 `ecos_rates.py`, 보도자료 `fss_press.py`·`press_collect.py`(첨부 텍스트 `press_text.py`), 애널리스트 `mirae_analyst.py`, KIND `kind_managed_disclosures.py`·`kind_market_actions.py`. 원천 적재 `load_raw.py`. 수동 실행: `pykrx_collect.py`, `kind_disclosure_times.py`, `dart_audit_opinions.py`, `term_difficulty_collect.py` |
| `pipeline/process/` | 업종 대장주·트렌드 `sector_trend.py`, 보상 종목 `reward_options.py`, 공시 본문 추출 `disclosure_body.py`, 공시 규칙 라벨 `disclosure_rule_labels.py`, 급변일 `price_jumps.py`, 주가 조정 사건 `price_adjust_events.py`, 실데이터 문항 `build_questions.py`와 입력 적재 `load_realdata_inputs.py`, 레슨 묶음 `lessons.py`, 단어 문항 `word_questions.py`, 자료 세트 `challenge_sets.py`·`select_challenge_sources.py`, 용례 추출 `extract_term_examples.py`, KOSPI PBR `kospi_pbr.py`(6-1 단계와 연결되지 않음) |
| `ml/notebooks/` | `price_volatility_distribution.py`(일 변동성 분포, 시세 보정 검증) |
| `shared/` | `glossary_terms.csv`(용어 사전), `word_questions/`(단어 문항 원본), `challenge_sets/`(도전 자료 세트 원본), `listing_rules.csv`(상장 규정 기준값 변경 이력), `store_items.json`(냥이 꾸미기 아이템·슬롯·코인 적립 규칙·충전 상품), `community_moderation.json`·`community_banned_words.txt`(게시물 판별 기준·금칙어), `community_ml_phrases.json`(머신러닝 합성 데이터 문구) |
| `tests/` | pipeline·admin·마이그레이션 테스트 |
| `pipeline/llm/` | RAG 자료 적재 `rag_index.py`(용어 사전·검수 문항·공시 본문·공시 항목 표·보도자료 → `public_docs`)와 청킹 `rag_docs.py`, 애널리스트 요약 `analyst_summary.py`, 오늘의 뉴스 `news_brief.py`, 커뮤니티 재판별 `scan_community.py`. 공시 위험 유형 LLM 분류·요약은 미구현 |
| `pipeline/ml/` | 커뮤니티 머신러닝 1차 필터의 합성 데이터 생성 `synth_community.py`, 학습·비교 `train_community.py`, 특징 `ml_features.py` |
| `backend/` | FastAPI. 계정·세션·체험, 레슨·단어장·도전·수료 보상·배지, 관심 종목·업종 대장주 비교, RAG 챗봇(`app/chat/`), 커뮤니티·게시물 판별, 애널리스트 의견, 업종 관심도, 오늘의 뉴스·업종 선택, 주간 리더보드, 스토어·코인(`app/store/`, 충전은 모의 결제), 버그 제보·문항 신고·탈퇴 설문 API 구현. 개발용 헤더 인증(`AUTH_MODE=dev`) 지원. 테스트 `backend/tests/`, 챗봇·판별 평가 `backend/eval/` |
| `frontend/` | React + Vite. PWA 앱 틀(헤더·체험 모드 안내 바·하단 탭 5개·플로팅 챗봇 버튼·면책 푸터, `react-router-dom` 라우팅, `vite-plugin-pwa` Manifest·서비스 워커), 홈(오늘의 뉴스·관심 업종)·학습(오늘의 레슨·주간 리더보드)·레슨·단어장·도전·프로필·커뮤니티(게시판, 애널리스트 의견)·계정·관심 종목·대장주 비교·수료 화면, 챗봇, 냥이 꾸미기(스토어·옷장)·코인 충전 화면 구현. 업종 관심도 화면은 후속. 로그인 상태는 세션 쿠키 기준(`GET /api/me/account`로 확인, `src/auth.jsx`), 비로그인 화면은 로그아웃 상태로 확인. 마스코트 전신 그림은 `frontend/public/mascot/`, 앱 아이콘·프로필 기본 이미지는 `frontend/public/icons/`. 화면 디자인은 getdesign.md의 Figma DESIGN.md(독립 분석 자료)를 기준으로 색·간격·모서리·버튼·카드·탭 규칙을 `frontend/src/styles.css` 토큰으로 적용(흑백 바탕, 파스텔 색상 블록, 알약형 버튼, 밝은 테마만) |
| `admin/` | Streamlit 관리자 웹(F-53). 사용자 통계(활동 사용자·이용 기간·이탈 분석·탈퇴 설문), 매출, 버그 제보·문항 신고 알림과 문항 출제 중지, 용어 사전 추가·수정, 빅카인즈 뉴스 업로드, 회원 정지·임시 비밀번호, 커뮤니티 선동 의심 점수·협조 묶음·조치, 감사 기록. 회원 앱 쪽 버그 제보·문항 신고 API는 `backend/app/bug_reports.py`, 활동일 기록은 `backend/app/activity.py`, 탈퇴 설문 저장은 회원탈퇴 API(`backend/app/accounts.py`). 테스트는 `tests/test_admin_*.py` |

### 상태 표기

| 표기 | 의미 |
| --- | --- |
| 확정 | 저장소 파일에 이미 반영된 값 (예: `pgvector/pgvector:pg16`) |
| 확정 (팀 결정) | 팀 결정으로 확정했으나 저장소 파일에는 아직 반영 전인 값 |
| 초안 | 기획안 v4에 정의되었으나 팀 논의 대상 |
| 제안 | 본 명세에서 새로 제시하는 안. 팀 합의 필요 |
| 미정 | 근거 문서에서 결정되지 않은 항목 |

## 2. 시스템 개요

스톡냥이는 주식을 거의 해 본 적 없는 초보 투자자가 오늘의 레슨으로 챕터별(1장 주식, 2장 금융, 3장 공시) 주식·금융 단어를 5개씩 배우고 하루 5문제 단어 테스트(틀린 단어는 맞힐 때까지 다음 날 재출제)로 익히며, 배운 단어는 단어장에서 다시 보고, 실제 과거 데이터로 자동 생성·검수한 문제를 도전 탭에서 푸는 서비스임. 1~3장 레슨을 모두 완료하면 수료 보상으로 모의 계좌에 주식을 지급하고, 수료 후에는 학습 탭에서 도전 문제를 추천하고 관심 종목의 업종 대장주 비교(F-33)를 제공함. 학습 자료·공시·보도자료 기반 RAG 챗봇을 레슨·도전 문제 풀이 화면을 제외한 화면에서 사용함. 매수·매도·종목 추천은 하지 않음

| 항목 | 내용 |
| --- | --- |
| 사용자 | 주식을 거의 해 본 적 없는 초보 투자자 |
| 판단 | 주식 뉴스·공시의 의미, 내 관심 종목이 업종 흐름과 같이 움직이는지를 스스로 판단할 수 있는가 |
| 사용 맥락 | 매일 오늘의 레슨 1개(단어 카드 5장 + 테스트 5문제, 약 5분), 더 하고 싶으면 추가 학습 하루 최대 4회, 실데이터 문제는 원할 때 도전 탭에서 풀이 |
| 핵심 원칙 | 하루 오늘의 레슨 1개 + 추가 학습 최대 4회(1회 = 다음 레슨 1개). 테스트는 5문제 고정, 어제까지 틀린 단어 우선, 맞힌 단어 복습 최대 2개. 챕터 레슨을 모두 완료하면 그 챕터의 도전 유형 열림, 1·2장을 모두 완료하면 3장 열림. 실데이터 문항은 확정된 과거 데이터로 정답이 정해지는 해석 문항만 출제하고 사람 검수 문항만 사용. 사실 근거는 공식 공시·보도자료 우선. 체험 모드는 세션에만 보관하고 로그인 시에만 DB 저장. 보유 수량·금액 미수집. 매매 권유 차단 |
| 일정 | EC2 배포 6주차(12/28 주), 경진대회 2027-01-08 |

### 요구사항 목록과 담당 계층

기획안 v4의 요구사항 ID를 그대로 사용함. 담당 계층은 5장 디렉터리 구조와 대응함

| ID | 기능 | 우선순위 | 담당 계층 |
| --- | --- | --- | --- |
| F-01 | 체험 모드 (1장 첫 레슨, 세션 보관) | 필수 | backend, frontend |
| F-02 | 관심 종목 등록 (검색, 수량·금액 미수집) | 필수 | backend, frontend |
| F-03 | 로그인·저장·불러오기, 회원탈퇴(데이터 일괄 삭제) | 필수 | backend, frontend |
| F-34 | 오늘의 레슨과 추가 학습 (하루 1개 + 추가 최대 4회, 1·2장 완료 시 3장) | 필수 | backend, frontend, shared |
| F-37 | 틀린 문항 재출제 (같은 문항 그대로, 맞힐 때까지 다음 날 테스트에 출제)와 맞힌 단어 복습 (5일·15일·30일 간격) | 필수 | backend |
| F-43 | 단어장 (배운 단어 전체, 상태·필터·검색) | 필수 | backend, frontend |
| F-44 | 도전 (자료 세트와 실데이터 문항, 챕터 완료 후 열림) | 필수 | backend, frontend, pipeline/process |
| F-56 | 주간 리더보드 (학습·도전 탭, 학습 1\~3등 코인 지급) | 심화 | backend, frontend |
| F-36 | 실데이터 문항 생성 (자동 생성 + 사람 검수) | 필수 | pipeline/process |
| F-38 | 진도·주 5회 학습 목표(연속 달성 주)·배지 | 필수 | backend, frontend |
| F-39 | 수료와 보상 (모의 계좌 주식 지급) | 필수 | backend, frontend |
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
| F-45 | 앱 화면 구성 (PWA, 하단 탭, 계정 화면) | 필수 | frontend |
| F-46 | 커뮤니티 게시판 (하단 탭 맨 오른쪽, 글·댓글·좋아요) | 심화 | backend, frontend |
| F-47 | 종목별 게시판 | 심화 | backend, frontend |
| F-48 | 숨김 처리와 주기 DB 스캔 (신고는 기록만) | 심화 | pipeline/llm(DB 스캔 재판별 배치), backend(신고 API), frontend |
| F-49 | LLM 게시물 판별 | 심화 | backend(등록·수정 시 판별, 머신러닝 1차 필터 점수), pipeline/llm(스캔 재판별), pipeline/ml(머신러닝 1차 필터 합성 데이터·학습), shared(금칙어, 판별 프롬프트) |
| F-50 | 냥이 꾸미기 스토어·옷장 (프로필 화면 진입, 구매, 슬롯별 착용, 미리 입어 보기) | 선택 | backend, frontend, shared |
| F-51 | 학습 코인 적립 (같은 사건 1회) | 선택 | backend |
| F-52 | 코인 충전 (유료, 개발 단계 모의 결제) | 선택 | backend, frontend |
| F-53 | 관리자 웹 (사용자 통계, 매출, 버그 제보, 용어 사전, 뉴스 업로드, 회원 계정·임시 비밀번호, 커뮤니티 선동 의심 점수·조치) | 선택 | admin |
| F-54 | 애널리스트 의견 (관심 종목 5단계 막대그래프, 커뮤니티 탭 업계 분석 LLM 요약본과 비중확대/중립/비중축소 카드) | 심화 | pipeline/collect, pipeline/llm, backend, frontend |
| F-55 | 업종 관심도 (커뮤니티 탭 \[관심도\] 하위 탭, 화면은 후속) | 심화 | backend, frontend |
| F-57 | 오늘의 뉴스 (홈 탭 맨 위 일반 시황 카드, 상세 팝업 심화 내용, 오늘의 문제 자동 생성·출제) | 필수 | pipeline/llm, backend, frontend |
| F-58 | 업종 관심 시작과 개인화 추천 (가입 직후 업종 선택, 챗봇·커뮤니티 신호, 업종별 뉴스 카드) | 필수 | pipeline/llm, backend, frontend |

## 3. 시스템 아키텍처

외부 데이터 수집, 지표 산출, 공시 LLM 처리, 실데이터 문항 생성과 임베딩은 배치 파이프라인이 미리 수행하고, 서비스는 저장된 결과를 조회함. 실시간 LLM 호출은 챗봇 답변과 커뮤니티 글·댓글 판별(1건 단위)로 한정함.

> 구성도는 `docs/system_architecture.md` 2장 참고

파이프라인 결과는 PostgreSQL(pgvector 포함)에 적재되고, Backend는 이를 조회해 레슨 출제와 채점, 도전 출제, 챗봇 답변을 만듦. 파이프라인은 혼합 방식으로 실행함: API 수집, 정제, 지표 계산, 애널리스트 요약, 오늘의 뉴스 생성, 임베딩, 커뮤니티 재판별은 EC2 cron에서 실행하고, KIND·한국거래소 보도자료 수집은 국내 IP 환경(팀원 PC)에서 실행해 결과를 DB에 적재하며, 급변일·실데이터 문항 생성은 수동으로 실행함. 과거 3년치 뉴스 적재·용어 추출처럼 고부하 1회 작업은 로컬에서 수행한 뒤 결과만 이전함.

```
[브라우저·PWA] -> nginx (React 정적 파일·서비스 워커 + /api 프록시)
                -> FastAPI -- PostgreSQL 16 + pgvector (raw, mart, 학습 콘텐츠, 사용자, 세션, 벡터)
                        +-- OpenAI API (챗봇, 커뮤니티 판별)
[EC2 cron]  수집(DART, 금융위, ECOS, 보도자료, 애널리스트) -> 적재·업종 대장주 -> 애널리스트 요약·임베딩 -> DB
            오늘의 뉴스 생성(매일), 커뮤니티 재판별(30분), 주간 순위 보상(매주)
[팀원 PC]   KIND·한국거래소 보도자료 수집 -> DB 적재
[수동]      급변일·실데이터 문항 생성, 과거 뉴스 3년치 적재·용어 추출 -> 결과 DB 적재
```

### 설계 원칙

| 원칙 | 내용 |
| --- | --- |
| 사전 처리 | 수집, 업종 대장주 선정, 임베딩은 배치에서, 공시 위험 유형 규칙 판정, 급변일 탐지, 실데이터 문항 생성은 수동 실행으로 미리 처리해 저장. 종목 기준 정보 정리와 공시 LLM 분류·요약은 미구현 |
| 사람 검수 | 레슨·도전 문항은 `reviewed = TRUE`인 것만 출제. 단어 문항은 검수 완료 여부와 관계없이 출제하고, 검수 결과가 수정 필요·폐기인 문항만 제외 |
| 조회 중심 서비스 | 서비스는 저장된 결과를 조회. 실시간 LLM 호출은 챗봇과 커뮤니티 글·댓글 판별(심화, 1건 단위)로 한정 |
| 계층 독립성 | 수집이 실패해도 서비스는 마지막 적재 데이터로 동작 |
| 재실행 안전성 | 각 단계 upsert 적재로 재실행 시 중복 없음 |
| 개인 데이터 최소화 | 체험 모드는 세션에만 보관, 로그인 사용자만 DB 저장, 보유 수량·금액 미수집, 외부 LLM에는 챗봇 질문과 공개 문서, 커뮤니티 글·댓글 본문(심화)만 전송 |

- 단계별 처리 흐름(학습, 도전, 챗봇 질의)은 6-2\~6-7, 배포 구성은 9-3 참고

## 4. 기술 스택

Python은 로컬 개발 환경과 컨테이너 모두 3.12로 맞추고, 라이브러리 버전은 컨테이너별 `requirements.txt`·`package.json`에 고정함. 아래 버전은 이 파일들의 값임.

| 영역 | 기술 | 버전 | 적용 기능 | 상태 |
| --- | --- | --- | --- | --- |
| 언어 | Python | 3.12 | 파이프라인, ML, backend 전체 | 확정 (팀 결정) |
| 데이터 처리 | Pandas, NumPy | 3.1.1, 2.5.5 | 업종 집계, 업종 대장주·트렌드, 변동성·급변일 탐지, 문항 정답 산출, 관리자 통계 | 확정 |
| 통계 | SciPy | 미정 | 관리종목 지정·비지정 기업 재무비율 t-검정, 업종별 지정 비율 카이제곱 검정(심화 문항 해설 근거), 학습 전·후 정답률 비교 | 제안 (의존성 파일에 없음) |
| 수집 | requests, 표준 라이브러리 `html.parser` | requests 2.34.2 | DART·공공데이터·ECOS·금감원 API 호출, 빅카인즈 엑셀 파일 1회 적재(용어 추출), KIND·보도자료 크롤링 (KIND는 POST 폼, 거래소는 일회용 코드 발급 후 조회) | 확정 |
| 수집 | PDF·HWP·HWPX 텍스트 추출 (pypdf, olefile, 표준 라이브러리 zip·XML) | pypdf 7.2.0, olefile 0.47 | 정책브리핑·한국거래소 보도자료 본문 (첨부에만 본문 존재) | 확정 |
| 수집 | 엑셀 읽기 (openpyxl, xlrd) | 3.1.5, 2.0.2 | 빅카인즈 엑셀, KRICS 업종 .xls | 확정 |
| 수집 보조 | FinanceDataReader | 0.9.202 | 상장폐지 목록·사유(`KRX-DELISTING`) | 확정 |
| 수집 보조 | pykrx | 1.2.10 | 2015 ~ 2019년 KOSPI·KOSDAQ 지수(`get_index_ohlcv`), KOSPI 투자지표(`get_index_fundamental`, PER·PBR·배당수익률, 보류), 2015년부터 과거 수정주가(`get_market_ohlcv`, `adjusted=True`, 심화 문항 과거 사례). 수집 스크립트 `pipeline/collect/pykrx_collect.py`. pykrx는 `pandas<3.0`을 선언해 pandas 3.1.1과 충돌하므로 `pipeline/requirements-nodeps.txt`에 두고 `pip install --no-deps`로 설치 (pandas 3.1.1에서 같은 값 반환 확인). 정보데이터시스템 회원 로그인 필요(`KRX_ID`·`KRX_PW`, 수정주가는 네이버 금융 값이라 로그인 불필요). 일별 시세와 2020년 이후 지수는 공공데이터포털 금융위원회 API로 수집. 모두 수동 실행 | 확정 |
| DB | PostgreSQL | 16 | raw·mart·학습 콘텐츠·사용자·세션 테이블 | 확정 |
| DB 접근 (파이프라인) | psycopg 3 | 3.3.9 | `INSERT ... ON CONFLICT` upsert 적재 | 확정 |
| 스키마 이력 관리 | Alembic | 1.20.1 | 테이블 생성·변경 이력 관리 (마이그레이션) | 확정 (팀 결정) |
| LLM | OpenAI API | `gpt-6-luna`(`LLM_CHAT_MODEL`), 오늘의 뉴스는 `LLM_NEWS_MODEL`(비우면 같은 모델), 합성 데이터는 `gpt-6.2-sol`(`LLM_SYNTH_MODEL`) | 챗봇 답변, 커뮤니티 게시물 판별(심화), 애널리스트 업계 분석 요약, 오늘의 뉴스 카드·문제, 머신러닝 합성 데이터. 공시 분류·요약, 소비자경보 분류는 미구현 | 확정 |
| LLM 호출 방식 | 공급자 SDK 직접 호출 (LangChain 미사용) | openai 3.62.2 | RAG 검색·프롬프트 구성·출처 검증을 직접 구현 | 확정 (팀 결정) |
| 임베딩 | OpenAI `text-embedding-3-small` | - | 학습 자료·공시·보도자료 청크 임베딩. 벡터 차원 1536 | 확정 (팀 결정) |
| VectorDB | pgvector | PostgreSQL 16용 (`pgvector/pgvector:pg16`) | `public_docs` | 확정 (팀 결정) |
| Backend | FastAPI + Pydantic + Uvicorn | 0.165.0, 2.14.4, 0.55.0 (`backend/requirements.txt`) | REST API, 세션, 단어 테스트 출제·채점, 단어장, 도전, 보상, 관심 종목, RAG | 확정 (팀 결정) |
| ORM·DB 드라이버 | SQLAlchemy + psycopg | 2.1.9, 3.3.9 | 스토어·코인 테이블 접근, 트랜잭션과 행 잠금(SELECT ... FOR UPDATE). 테스트는 SQLite | 확정 (구현) |
| 결제 | 결제 공급자 인터페이스(`backend/app/payments.py`) + 개발용 모의 결제 | - | 코인 충전 승인(F-52). 실제 결제 대행사는 미정 | 제안 |
| 세션 저장소 | PostgreSQL `sessions` 테이블 | - | 체험 레슨 기록, 챗봇 대화 맥락, 로그인 상태 | 확정 (팀 결정) |
| Frontend | React + Vite (JavaScript) | React 18.3.1, Vite 6.0.7, react-router-dom 6.30.6 (`frontend/package.json`) | 하단 탭 5개(학습·단어장·홈·도전·커뮤니티), 프로필·레슨·수료·관심 종목·대장주 비교·계정·냥이 꾸미기 화면, 플로팅 챗봇 | 확정 (팀 결정) |
| PWA | Web App Manifest + 서비스 워커 (`vite-plugin-pwa`, generateSW·autoUpdate) | vite-plugin-pwa 0.21.1 | 홈 화면 추가(설치), 앱 틀·정적 파일 캐시, 오프라인 안내. API 응답·사용자 데이터는 캐시하지 않음 (`/api`는 서비스 워커 대상 제외) | 확정 (팀 결정) |
| 차트 | Recharts | 3.11.3 | 실데이터 문항 차트, 업종 대장주 수익률 비교, 모의 계좌 가격 추이 | 확정 |
| 스타일 | CSS (`frontend/src/styles.css`의 변수로 색·간격·모서리 관리) | - | 화면 레이아웃, 상태·구간 색상 | 확정 |
| 웹 서버 | nginx | 1.27 (`nginx:1.27-alpine`) | React 빌드 결과 제공, `/api` 요청을 backend로 전달 | 확정 (팀 결정) |
| 비밀번호 해시 | Argon2id (argon2-cffi) | 25.1.0 | `users.password_hash`, `admin_users.password_hash` | 확정 |
| 머신러닝 | scikit-learn, LightGBM(비교용) | 1.10.0, 4.7.0 | 커뮤니티 머신러닝 1차 필터 학습·점수 계산 (심화) | 확정 |
| 관리자 웹 | Streamlit | 1.67.0 | 관리자 웹(F-53) | 확정 |
| 컨테이너 | Docker, Docker Compose | - | 서비스 실행 단위 (db, backend, frontend, 배치용 pipeline, 관리자 웹 admin) | 확정 |
| 배포 | AWS EC2 | 권장 t3.medium(메모리 4GB) 이상 | 외부 접속 서비스 | 확정 (과제 조건) |
| 스케줄러 | cron (EC2) | - | 일 단위 수집·업종 대장주 갱신·임베딩(매일 08:30 KST), 주간 수집(일요일 03:00 KST), 오늘의 뉴스(매일 08:00 KST), 커뮤니티 재판별(30분), 주간 리더보드 보상(월요일 00:00 KST). 실데이터 문항 생성은 수동 실행. 예시 `pipeline/crontab.example`, 같은 주기 중복 실행은 `run_all.py` 파일 잠금으로 차단, 단계별 실행 기록은 `pipeline_runs` | 확정 (팀 결정) |
| 협업 | GitHub Issue·PR, CODEOWNERS | - | Issue → 브랜치 → PR → Merge | 확정 |

### 주요 선택 근거

| 선택 | 근거 |
| --- | --- |
| FE·BE 분리 (FastAPI) | 계정·서버 세션·플로팅 챗봇 구현에 유리. Streamlit은 플로팅 UI에 커스텀 컴포넌트 필요 |
| 배치 사전 처리 + 조회 중심 서비스 | 실시간 LLM 호출을 챗봇과 커뮤니티 판별로 한정해 비용과 EC2 부하를 제한. 문항은 배치에서 미리 생성·검수 |
| React + Vite (Next.js 미사용) | 화면이 학습 카드, 문항, 차트, 플로팅 챗봇으로 구성되어 서버 렌더링이 불필요. 빌드 결과가 정적 파일이라 nginx 컨테이너 하나로 배포 가능 |
| PWA (네이티브 앱 미개발) | 출퇴근길 모바일 학습이 주 사용 맥락. 웹 하나로 모바일·PC를 지원하고 앱 스토어 심사·배포 없이 홈 화면 설치 가능. 서비스 워커는 HTTPS에서만 동작하므로 배포 시 HTTPS 필요 (9-3) |
| Recharts | 문항 차트, 수익률 비교 차트, 모의 계좌 추이를 React 컴포넌트로 구현 가능 |
| 세션 저장소는 PostgreSQL | 서버 1대 규모라 Redis는 과함. 서버 메모리는 재시작 시 소실되고 다중 워커 간 공유 불가. 체험 데이터의 로그인 이관(F-03)을 같은 DB 안에서 처리 |
| LLM·임베딩 공급자 OpenAI 단일화 | 키·SDK·요금 관리를 한 곳으로 줄임. 임베딩은 `text-embedding-3-small`(1536차원)으로 고정하고, 검색 품질은 청킹과 검색 규칙(6-3)으로 개선 |
| LLM SDK 직접 호출 | 출처 표시(F-14), 근거 부재 시 거절(F-16), 투자 권유 차단(F-18) 로직을 코드에서 직접 확인 가능 |
| 파이프라인 혼합 실행 | KIND는 클라우드 IP 접속 차단 사례가 있어 국내 IP 환경에서 수집. 과거 데이터 일괄 처리는 로컬에서 1회 수행 |
| Alembic | 스키마 변경을 이력으로 관리해 여러 팀원이 같은 DB 구조를 재현 가능 |
| 금감원 보도자료는 API, 나머지 보도자료는 크롤링 | 확인한 출처 중 금감원만 보도자료 API 제공. 금융위 RSS는 확인 시점에 점검 중, 정책브리핑 RSS는 미확인, 거래소는 목록 조회 응답(JSON)을 직접 사용 |

### VectorDB 선택: pgvector

- 기존 PostgreSQL 재사용으로 컨테이너·볼륨 추가 없음. 이미지만 pgvector 포함 이미지로 교체
- 메타데이터 필터(`source_type`, `chapter_no`, `corp_code`, `published_at`)를 SQL `WHERE`로 함께 적용 가능
- 유의점: 벡터 인덱스 메모리 사용량을 EC2 사양 대비 사전 확인 필요

## 5. 디렉토리 구조와 모듈별 책임

모노레포로 구성되며, 수집·처리(`pipeline/`), 분석 노트북(`ml/notebooks/`), 서비스(`backend/`, `frontend/`)가 디렉터리 단위로 분리됨. `docs/schema.sql`과 `shared/` 변경은 팀 전원 리뷰 대상임. 담당 열은 기획안 7-1의 역할(A: 데이터 기반·화면·배포, B: 분석·학습 백엔드, C: LLM·RAG·계정) 기준임.

| 경로 | 책임 | 담당 | 산출물 |
| --- | --- | --- | --- |
| `pipeline/collect/` | DART, KIND, 주가, ECOS, 보도자료 수집, 빅카인즈 뉴스 파일 적재. KIND는 클라우드 IP 차단이 확인되어 국내 IP 환경에서 실행 | 한도윤 (보도자료 수집은 안현우) | `raw_*` 테이블 |
| `pipeline/process/` | 정제, 계정과목 매핑, 종목 기준 정보, 업종 대장주, 급변일 탐지, 실데이터 문항 생성 | 한도윤 (종목 기준 정보), 한규호 (대장주·급변일·문항 생성) | `mart_sector_leaders`, `mart_sector_trend`, `stock_sectors`, `mart_price_jumps`, `mart_price_adjust_events`, `learn_lessons`, `learn_questions`, `learn_challenge_sets` (`corp_master`는 미구현) |
| `pipeline/llm/` | 청킹·임베딩, 애널리스트 업계 분석 요약, 오늘의 뉴스 카드·문제 생성, 커뮤니티 DB 스캔 재판별(심화), 공시 위험 유형 분류·요약(미구현) | 안현우 (오늘의 뉴스는 한도윤) | `public_docs`, `mart_analyst_summaries`, `news_briefs`, `community_moderations` |
| `pipeline/ml/` | 커뮤니티 머신러닝 1차 필터의 합성 데이터 생성, 학습, 모델 비교(심화) | 한도윤 | `ml/models/community_filter.joblib` (git 미포함, GitHub Release로 공유) |
| `pipeline/run_all.py` | 주기별 단계 순차 실행 진입점 | 한도윤 | - |
| `ml/notebooks/` | EDA, 용어 출현 빈도 분석, 급변일 기준 분석 | 한규호 | 실험 기록 (`docs/experiments.md`) |
| `backend/app/` | API, 세션·계정, 오늘의 레슨·추가 학습 열림, 단어 테스트 출제·채점, 틀린 단어 재출제, 단어장, 도전, 진도·보상·수료·모의 계좌, 관심 종목, 업종 대장주 조회, 냥이 꾸미기 스토어·코인, RAG 챗봇, 커뮤니티 글·댓글·좋아요·신고와 게시물 판별(심화) | 한규호 (학습 API), 안현우 (공통 틀·계정·챗봇 API) | JSON 응답 |
| `frontend/` | PWA 앱 틀(하단 탭 5개, 헤더 프로필·계정 버튼), 홈·학습·단어장·도전·프로필·계정·관심 종목·대장주 비교·냥이 꾸미기 화면, 플로팅 챗봇, Web App Manifest·서비스 워커, 커뮤니티 탭(심화) | 한도윤 | 웹 화면 |
| `admin/` | 관리자 웹(Streamlit): 사용자 통계, 매출, 버그 제보, 용어 사전, 뉴스 업로드, 회원 계정, 비밀번호 분실 대응, 커뮤니티 관리, 감사 기록. DB 직접 조회 | 안현우 | 관리자 화면 |
| `shared/` | 용어 사전, 단어 문항·도전 자료 세트 원본, 상장 규정 기준값(`listing_rules.csv`), 꾸미기 아이템·코인 규칙(`store_items.json`), 커뮤니티 판별 기준·금칙어 | 팀 전원 리뷰 | - |
| `data/raw/`, `data/processed/` | 로컬 데이터 (git 미포함) | 한도윤 | - |
| `tests/` | 단위·통합 테스트 | 전원 | - |
| `docs/` | 요구사항, 아키텍처, 스키마, 데이터 명세, 테스트 케이스, 실험·트러블슈팅 기록 | 전원 작성, A 취합 | - |
| `.github/` | Issue 템플릿(feature, data, bug, decision), PR 템플릿, CODEOWNERS | 한도윤 | - |

### 모듈 경계 규칙 (제안)

- `pipeline/`은 DB에만 쓰고, `backend/`는 DB·VectorDB를 읽기 위주로 사용. backend가 쓰는 테이블은 사용자·세션·커뮤니티 테이블과 `store_items`(시작 시 동기화), 버그 제보·문항 신고·탈퇴 설문
- 금칙어 목록, 용어 사전, 코인 규칙처럼 여러 계층이 쓰는 상수는 `shared/`에 한 곳으로 모아 중복 정의 방지
- `run_all.py`의 각 단계는 `run()` 함수 하나를 공개하고 단독 실행 가능하도록 구성 (`python pipeline/collect/krx_daily_prices.py` 형태)

## 6. 모듈·기능 상세 명세

시스템은 배치 파이프라인(6-1)과 서비스 기능(오늘의 레슨·단어 테스트·추가 학습, 단어장, 도전·실데이터 문항 생성, 수료·보상, 관심 종목, 업종 대장주 조회, RAG 챗봇, 세션·계정, 커뮤니티, 냥이 꾸미기, 애널리스트 의견, 오늘의 뉴스)으로 구성됨

### 6-1. 배치 파이프라인 단계

실행 순서와 등록 단계의 기준은 `pipeline/run_all.py`의 `STEPS`이며, 아래 순서 번호는 단계 구분용임

| 순서 | 단계 (`STEPS` 이름) | 모듈 | 주기 | 입력 | 처리 | 출력 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `collect_disclosures`, `load_disclosures`, `extract_disclosure_body` | `pipeline/collect` (`dart_disclosures_collect.py`, `load_raw.py disclosures`), `pipeline/process` (`disclosure_body.py`) | 일 | DART OpenAPI | 공시 목록·원문 ZIP 수집, 적재, 원문 본문 텍스트 추출. 원문이 접수보다 늦게 올라오는 공시가 있어, 최근 7일 안에 접수된 공시는 원문 없음(`014`) 응답이 있어도 다음 실행 때 다시 요청 | `raw_disclosures` |
| 1-1 | `collect_corp_codes`, `load_corp_codes`, `collect_financials`, `load_financials` | `pipeline/collect` (`dart_corp_codes.py`, `dart_full_collect.py`, `load_raw.py`) | 주 | DART OpenAPI | 고유번호 목록, 재무제표, 감사의견 수집·적재 | `raw_corp_codes`, `raw_financials`, `raw_audit_opinions` |
| 1-2 | `collect_corp_info`, `load_corp_info` | `pipeline/collect` (`fsc_corp_info.py`, `load_raw.py corp_info`) | 주 | 공공데이터포털 금융위원회\_기업기본정보 | 기업기본정보 수집·적재 | `raw_corp_info` |
| 2 | `collect_kind`, `collect_kind_managed_list`, `collect_delisting_audit` | `pipeline/collect` (`kind_managed_disclosures.py`, `kind_market_actions.py`, `dart_audit_opinions.py`) | 수동 (`run_all.py --schedule local`, 팀원 PC) | KRX KIND (국내 IP 필요), DART OpenAPI | 관리종목 지정 공시 이력, 관리종목 현재 목록 스냅샷, 상장폐지 사유가 발생한 종목의 감사의견을 파일로 저장. 투자주의환기·거래정지, 투자주의·경고·위험 이력, 실질심사법인은 미수집 | `data/raw/` CSV. 관리종목 목록은 `load_realdata_inputs.py market_actions`로 `raw_market_actions`에 수동 적재, `raw_kind_managed`는 적재 기능 없음 |
| 3 | `collect_prices`, `load_prices`, `collect_index`, `load_index` | `pipeline/collect` (`krx_daily_prices.py`, `fsc_index.py`, `load_raw.py`) | 일 | 공공데이터포털 금융위원회\_주식시세정보·지수시세정보 | 일별 주가·시가총액(금융위 주식시세정보 V2, 2026-12-02까지는 KRX Open API), KOSPI·KOSDAQ 지수(금융위 지수시세정보 V2). 과거 수정주가와 2015 ~ 2019년 지수는 `pykrx_collect.py`로 수동 수집. 7-1 용도별 출처 참고 | `raw_prices`, `raw_indicators` |
| 3-1 | `collect_rates`, `load_rates` | `pipeline/collect` (`ecos_rates.py`, `load_raw.py indicators`) | 일 | 한국은행 ECOS | 국고채 금리 수집·적재 | `raw_indicators` |
| 4 | `collect_press_fss`, `load_press`, `collect_press_crawl` | `pipeline/collect` (`fss_press.py`, `load_raw.py press`, `press_collect.py`) | 일 (한국거래소는 `--schedule local`의 `collect_press_krx`로 팀원 PC에서 수동) | 금감원 API·홈페이지, 금융위 홈페이지, 정책브리핑, 거래소 홈페이지 | 보도자료·소비자경보 수집, 첨부 PDF·HWP·HWPX 본문 추출 | `raw_press_releases` |
| 4-1 | `collect_analyst`, `load_analyst` (심화) | `pipeline/collect` (`mirae_analyst.py`, `load_raw.py analyst`) | 일 | 미래에셋증권 리서치 리포트 게시판 목록 | 목록 제목 수집(첫 실행 최근 1개월, 이후 새 글만), 제목에서 종목코드·업종명·의견 추출과 매핑, 매핑된 글만 upsert (`docs/data_spec.md` 3-6) | `raw_analyst_opinions` |
| 4-2 | `summarize_analyst` (심화) | `pipeline/llm` | 일 (`load_analyst` 뒤) | `raw_analyst_opinions` (업종, 최근 1개월) | 업계 분석 요약본과 한 줄 요약 생성(6-11). 넣을 업종이 없으면 LLM을 부르지 않음 | `mart_analyst_summaries` |
| 5 | `build_corp_master` | `pipeline/process` | 미구현 (모듈 없음) | `raw_corp_codes`, `raw_corp_info`, `raw_delisting` | 종목 기준 정보(종목코드·업종·금융업 여부·상장·폐지일) 정리 | `corp_master` |
| 6 | `classify_disclosures` | `pipeline/llm` | 미구현 (LLM 분류 모듈 없음. 보고서명·본문 규칙 판정 `disclosure_rule_labels.py`의 파일 결과를 `load_realdata_inputs.py labels`로 수동 적재) | `raw_disclosures`, 소비자경보 | 공시 위험 유형 분류·3줄 요약. 소비자경보 대상 여부 분류도 이 단계에 배치 (제안) | `mart_disclosure_labels` |
| 7 | `load_raw.py news` | `pipeline/collect` | 수동 (추가분은 관리자 웹 뉴스 업로드, 6-10) | `data/raw/bigkinds/` 엑셀 파일 (빅카인즈 `코스피`) | 엑셀 읽기, 기고자 컬럼 삭제, 뉴스 식별자 문자열 처리, 분석제외 기사 표시, 식별자 기준 upsert. 레슨 단어 선정의 용어 출현 빈도 계산에 사용 | `raw_news` |
| 7-1 | `build_news_briefs` | `pipeline/llm` (`news_brief.py`) | 일 08:00 KST (`run_all.py --schedule news`) | LLM 웹 검색, `user_sector_prefs`·`user_sector_signals`(그날 생성할 업종), `glossary`, `stock_sectors` | 일반 시황 카드 1개와 사용자 관심 업종별 카드 생성, 카드마다 오늘의 문제(하수 2 + 중수 1) LLM 초안 생성과 자동 검사 (6-13) | `news_briefs`, `learn_questions`(`purpose = 'news'`), `news_brief_questions` |
| 8 | `sector_trend` | `pipeline/process` (`sector_trend.py`) | 일 (업종 구성은 KRICS 파일을 새로 받기 전까지 고정) | 거래소 KRICS 중분류 .xls(수동 다운로드), KRX 일별 시세 | 업종별 시가총액 상위 3개(대장주) 선정, 대장주 3개 시가총액 합의 1·3·6개월 변화율과 시장 대비 차이(업종 트렌드) | `mart_sector_leaders`, `mart_sector_trend`, `stock_sectors` |
| 8-1 | `reward_options` | `pipeline/process` (`reward_options.py`) | 일 (`sector_trend` 뒤) | `mart_sector_leaders` (최신 기준일) | 수료 보상 지급 종목 갱신: 업종별 시가총액 1위만 사용, 나머지는 사용 안 함으로 표시(지급 기록이 참조해 삭제하지 않음). 업종 대장주가 없으면 변경 없음 | `reward_stock_options` |
| 9 | `price_jumps` | `pipeline/process` | 수동 (`run_all.py` 미등록: `price_jumps.py`가 파일 결과를 만들고 `load_realdata_inputs.py jumps`가 `mart_price_jumps`에 수동 적재) | `raw_prices`, KOSPI 지수, `mart_disclosure_labels` | 급변일 탐지(일 수익률 절댓값 ≥ 120거래일 변동성 × 3), 시장 전체 급변일·분할·병합일 제외, 원인 후보 위험 공시 연결 (6-7) | `mart_price_jumps` |
| 10 | `build_questions` | `pipeline/process` (`build_questions.py`) | 수동 (`run_all.py` 미등록: `jump_cause`와 B형 7개 유형 구현, `--load`로 적재) | `raw_prices`, `raw_financials`, `raw_disclosures`, mart 테이블 | 도전 문항 유형별 후보·정답·오답 보기 생성, 자동 검사, 검수 대기 상태로 적재 (6-7) | `learn_questions` |
| 10-1 | `scan_term_examples` | `pipeline/process` (`extract_term_examples.py`) | 주 | `raw_news`, `raw_disclosures`(본문), `raw_press_releases`(본문·첨부 텍스트, 한국거래소 제외), `glossary` | 단어 문항 용례 후보 증분 추출. 용어·출처별 마지막 검색 날짜(겹침 7일)부터 새 자료만 검색해 완결 문장을 후보로 저장. 문항 작성·적재는 `word_questions.py`(사람 검수) | `learn_term_examples`, `learn_example_scans` |
| 11 | `embed_documents` | `pipeline/llm` (`rag_index.py`) | 일 (`run_all.py` daily 마지막 단계. 바뀐 문서만 임베딩) | 용어 사전, 검수 완료 문항, 공시 본문·항목 표, 보도자료 (6-3) | 청킹, 임베딩 | `public_docs` |
| 12 | `scan_community` (심화) | `pipeline/llm` | 30분 (`run_all.py --schedule community`, 다른 단계와 별도 cron) | `community_posts`, `community_comments` | DB 스캔으로 판별 대기·마지막 판별 이후 신고된 글·이전 프롬프트 버전 글을 골라 LLM 재판별, 게시 상태 갱신 (6-8) | `community_posts`, `community_comments`, `community_moderations` |

공통 규칙

- 모든 적재는 UNIQUE 키 기반 upsert. 재실행 시 중복 적재 없음
- 문항은 이미 확정된 과거 데이터로만 정답을 정하고, 제시 자료에는 정답 정보가 그대로 드러나지 않게 함
- 단계가 실패하면 오류를 기록하고 다음 단계를 계속 실행. 실패한 단계의 테이블은 직전 값 유지

단계 목록 보완 필요 사항

- `run_all.py`에 없는 단계: 5 `build_corp_master`, 6 `classify_disclosures`, 9 `price_jumps`, 10 `build_questions`. 9·10은 수동 실행으로 적재 가능하나 9의 파일 생성과 적재가 나뉘어 있고 10은 `vol_pick`·`mdd_range`·`mcap_order`·`risk_type`이 미구현. 5·6은 모듈을 만든 뒤 weekly·daily에 등록하고, 9·10은 수동 실행 유지 또는 weekly 등록을 EC2 배포 전에 결정
- 2장 금리 단어 카드 예시용 ECOS 국고채 금리는 `run_all.py` daily의 `collect_rates`(`ecos_rates.py`)·`load_rates`로 수집해 `raw_indicators`에 적재 (`docs/data_spec.md`)
- 7 빅카인즈 적재는 사람이 내려받은 엑셀이 필요해 cron 대상이 아님
- KIND는 클라우드 IP 접속 차단이 확인됨(이슈 #4) → `collect_kind`는 국내 IP 환경(팀원 PC)에서 실행하고 적재 결과만 이전. EC2에서 접속 가능한지는 미확인이며, 불가하면 F-23 자동 갱신 중 KIND 부분이 수동 실행에 의존
- KIND 관리종목·투자주의환기·거래정지 메뉴는 기간 조회 없이 현재 목록만 제공 → 스냅샷 파일을 날짜별로 쌓음(관리종목만 구현). 직전 스냅샷과 비교해 지정·해제일을 만드는 기능은 미구현. 서비스 시작 이전의 과거 지정 이력은 KIND 공시 상세검색의 "관리종목지정" 공시로 수집 (2015년 이후 2,396건 확인, `pipeline/collect/kind_managed_disclosures.py`)
- 거래정지·투자주의 계열을 수집할 때의 주의점: 거래정지 목록에 ETF·ETN이 포함되므로 주식만 필터링. 투자주의·경고·위험 이력은 1회 조회가 3년 이내로 제한되므로 기간을 나눠 조회

### 6-2. 공시·보도자료 분류와 임베딩 (F-06, F-13)

공시 LLM 분류·요약과 소비자경보 LLM 선별은 미구현. 현재 `mart_disclosure_labels`에는 보고서명·본문 규칙 판정(`rule:keyword`, `rule:body`)과 사람 검수 라벨만 있고 3줄 요약은 없음

| 항목 | 명세 |
| --- | --- |
| 공시 분류 클래스 | 자금조달 / 감사·회계 / 지배구조 / 영업·법적 / 해당 없음. "해당 없음"은 위험과 무관한 공시용이며 3장 `jump_cause` 문항의 오답 공시 선정에 사용. 검수된 분류 결과는 3장 "공시 위험 유형 고르기" 문항 정답으로 사용 |
| 공시 출력 | 위험 유형, 3줄 쉬운 말 요약 → `mart_disclosure_labels`. 사람 검수 결과는 `reviewed`·`reviewed_by`·`reviewed_at`에 기록 |
| 소비자경보 선별 | 주식·투자상품 관련 경보만 대상 (단일종목 레버리지·인버스, ETF 신탁, 금 기초자산 금융상품, 공모주 청약 대행 등). 제목 키워드 필터로 1차 선별 후 LLM으로 확정. 대상은 연 2건 수준 |
| 보도자료 본문 확보 | 금융위: 상세 페이지 HTML / 금감원 보도자료: API `contentsKor` / 금감원 소비자경보: 상세 HTML / 정책브리핑·거래소: 첨부 PDF에서 추출 |
| 재처리 기준 | 출처별 고유 키(공시 접수번호, 게시물 번호, `newsId`, `contentId`, `nttId`, `noti_no`)로 이미 처리한 문서는 건너뜀. 프롬프트·모델 버전을 함께 저장해 재분류 대상 식별 (제안) |
| 품질 목표 | 공시 표본 100건 수작업 검수 정답률 85% 이상 |
| 임베딩 대상 | 용어 사전, 검수 완료 문항, 최근 3년 공시의 본문과 항목 표(위험 유형과 관계없이 본문이 있는 공시), 최근 5년 보도자료 (6-3 RAG 자료 적재) |
| 청크 메타데이터 | `source_type`(lesson / disclosure / press), `chapter_no`(학습 자료), `corp_code`, `published_at`, `title`, `url` + 보도자료는 발행 기관, 업종·시장·키워드, 종목 직접 언급 여부 |
| 청킹 | 줄 단위 900자 이하, 앞 청크 끝 150자 겹침, 문서당 최대 40개 (6-3 RAG 자료 적재) |
| 임베딩 모델 | OpenAI `text-embedding-3-small`(1536차원). 모델명은 `public_docs`에 함께 저장 |

### 6-3. RAG 챗봇 (F-13\~F-20, F-25)

구현: `backend/app/chat/` (API·검색·답변), `pipeline/llm/rag_index.py` (자료 적재). 테스트 `backend/tests/test_chat.py`(가짜 LLM·가짜 검색), `tests/test_rag_docs.py`

1. 로그인 확인 (비로그인은 `401 UNAUTHORIZED`). 문제 풀이 중이면 `409 QUIZ_IN_PROGRESS`. 하루 요청 수 확인 (`LLM_DAILY_REQUEST_LIMIT`, 기본 20, `llm_usage`에 기록, 초과 시 `429 RATE_LIMITED`)
2. 용어 사전 우선 답변: 뜻만 묻는 질문이고 단어가 용어 사전에 있으면 LLM 없이 사전 뜻풀이로 답함 (`backend/app/chat/glossary.py`)
   - 오늘 배운 내용 전체를 묻는 질문("오늘 배운 내용 요약해 줘", "오늘 뭐 배웠어?")은 정규식(`guard.is_today_summary`)으로 확인해 분류·검색 없이 처리. 오늘 완료한 레슨(추가 학습·반복 레슨 포함)의 단어와 뜻풀이만 LLM에 보내 요약하고, 출처 카드는 레슨마다 1장(다시 보기 링크). LLM 요약에 실패하면 단어와 뜻풀이 목록으로 답하고, 완료한 레슨이 없으면 고정 안내문으로 응답(`answer_type`은 `app_help`)
3. 질문 분류 (LLM, JSON): 주제(금융 / 앱 사용법 / 그 밖), 매매 권유 여부, 질문 종류(개념 / 사실), 회사명(질문에 적힌 그대로), 종목코드(확실한 경우만), 최근 대화를 반영한 검색 질문(F-19)
   - 그 밖의 질문(잡담 등)은 차단 문구로 응답, 앱 사용법은 고정 안내문으로 응답 (LLM 답변 생성 없음)
   - 매매 권유는 LLM 판정 또는 정규식 규칙(사도 돼, 팔까, 추천 종목, 오를까 등) 중 하나라도 해당하면 권유로 처리
4. 종목명·종목코드를 `corp_master`로 찾으면 그 회사 문서와 학습 자료만 검색 (메타데이터 필터). `corp_master`에 없으면 공시 원문(`raw_disclosures`)에서 같은 이름·종목코드로 가장 최근 공시한 회사를 사용
   - 질문에 적힌 회사명, 별칭 표, 분류 LLM이 준 종목코드 순으로 찾음 ('네이버' 같은 별칭 대비. LLM이 준 코드는 다른 회사 것일 수 있음). 별칭 표(`backend/app/chat/guard.py`의 `STOCK_ALIASES`)에는 LLM이 코드를 빠뜨리는 이름만 넣음: '포스코'·'POSCO' → POSCO홀딩스, '엔씨'·'NC소프트' → NC, '삼성바이오' → 삼성바이오로직스, '에코프로BM' → 에코프로비엠, 'YG' → 와이지엔터테인먼트. 별칭 표의 이름으로 물으면 정식 회사명을 답변 프롬프트에 적어 자회사 공시와 구분. 회사명에 붙은 종목코드와 법인 표시(㈜ 등)는 떼고 찾음
5. 다시 쓴 검색 질문과 원래 질문을 각각 임베딩해 `public_docs`에서 코사인 유사도 상위 20개씩 검색 후 합침 (학습 자료·공시·보도자료. 분류 LLM이 핵심 단어를 빼는 경우 대비). HNSW 탐색 폭 `ef_search` 1000 (200이면 정확 검색 1위를 놓침)
   - 회사를 찾았고 질문에 연·월·일 날짜(2024년 4월 3일, 2024-04-03 등)가 있으면 그 회사의 그날 문서만 따로 20개 더 검색해 합침 (같은 종류 공시가 많은 회사에서 그날 공시가 후보에서 밀려나는 경우 대비)
   - 회사를 찾지 못한 질문은 공시를 뺀 검색을 더하고(공시 청크가 후보를 차지해 제도 보도자료가 빠지는 것 방지), 분류 단계의 핵심 단어를 2개 이상 담은 문서를 키워드 검색으로 후보에 넣음(긴 보도자료 중간의 단어는 의미 검색이 놓침)
   - 질문에 회사명이 있으면 그 이름이나 정식 회사명을 제목이나 본문에 담은 보도자료를, 회사명 없이 연·월·일 날짜만 있으면 그날 발표한 보도자료를 따로 20개 검색 (보도자료는 `corp_code`가 없어 회사 필터에서 빠지고, 거래소 발표는 제목이 같은 다른 날짜 자료가 많음). 거른 뒤 정확한 유사도 순으로 정렬하려고 HNSW 인덱스는 쓰지 않음. 종목코드로 물으면 정식 회사명으로 검색
   - 사실 질문은 용어 사전 문서를 후보에서 뺌 (DB 원문 근거 자리를 차지하지 않게)
6. 유사도 기준(`RAG_MIN_SCORE`, 기본 0.35) 미만 제거, 사용자가 모든 레슨을 완료한 챕터의 학습 자료에 +0.03, 사실 질문의 공시·보도자료·심화 문제에 +0.05, 사실 질문의 공시·보도자료에 최신 가중치(오늘 발표 +0.03에서 730일에 걸쳐 0까지 직선 감소), 발표일이 질문의 날짜와 같은 문서에 +0.1, 키워드 검색으로 찾은 문서에 +0.05 가중치를 더해 상위 6개 선택. 회사를 찾지 못한 질문은 공시를 근거에 넣지 않고, 같은 보도자료(같은 발표일·제목, 기관별 중복 게시 포함)는 2청크까지. 선택된 공시 청크가 그 공시의 첫 청크가 아니면 첫 청크(결정 요약 표)를 앞에 함께 넣음 (같은 회사의 비슷한 공시가 많을 때 반복되는 부속 조항만 근거가 되는 경우 대비)
   - 개념 질문은 질문에 든 용어 사전 단어(긴 단어 우선, 더 긴 단어에 포함된 단어 제외) 2개까지의 사전 문서를 근거 맨 앞에 넣음
   - 회사명이나 날짜로 찾은 보도자료 중 근거에 없는 청크를 6개 뒤에 3개까지 추가 (유사도 기준 적용)
   - 회사를 찾았고 날짜가 없는 질문은 핵심 단어를 본문에 담은 그 회사 공시를 담은 단어 수, 유사도 순으로 골라 근거에 없는 청크를 3개까지 추가 (유사도 기준 적용, 회사명은 단어로 세지 않음). 제목에 드러나지 않는 지정 사실이 지정 전 예고 공시에 밀리는 경우 대비
   - 회사를 찾았고 날짜가 없는 질문에 '최근', '최신', '요즘', '마지막'이 있으면 유사도가 높은 공시의 종류 2개에서 가장 늦은 공시를 근거에 추가. 가장 늦은 공시가 정정이면 정정이 아닌 최신 공시도 추가 (예전 결정의 정정을 새 결정으로 답하지 않게)
   - 질문 문장이나 핵심 단어에 공시 종류가 없으면("최근 공시 알려줘") 종류와 관계없이 최신 접수일 3일의 공시를 추가. 공시마다 본문과 항목 표의 첫 청크, 유사도가 가장 높은 청크를 넣고 접수일마다 4청크까지
   - 회사를 찾지 못한 질문의 보완 (근거 6개 뒤에 붙임)
     - 키워드 검색 최상위 문서가 근거의 어느 문서보다 핵심 단어를 많이 담으면 그 1건 추가
     - 제목에 핵심 단어를 담은 같은 주제 보도자료를 문서당 1청크, 2건까지 추가 (기간·경과 질문의 시작·연장·종료 보도)
     - 근거에 '예정' 보도자료가 있으면 그 뒤에 발표한 실제 시행·출범 보도자료 1건 추가. 제목에 예정일이 있으면 예정일 이후 자료 중 본문에 그 날짜 표기('3.4일', '3월 4일')가 있는 자료는 유사도 기준 없이 인정
7. 질문 + 번호 붙인 근거로 답변 생성 (LLM, JSON: 답변과 인용 번호). 실제로 있는 근거 번호만 인정
   - 입력에 오늘 날짜를 함께 넣고, 근거의 예정일이 오늘보다 앞이면 '예정이다'처럼 앞으로의 일로 쓰지 않고 결정 사실을 과거형으로 씀 (실제 시행 여부는 덧붙이지 않음)
   - 사실 질문: 공시·보도자료(또는 그 원문을 지문으로 담은 심화 문제) 근거를 1개 이상 인용해야 답변. 아니면 "이 앱에서는 정확한 정보를 찾아볼 수 없다냥. 대신 일반적인 정보를 찾아볼까냥?" + [일반 정보 찾아보기] 버튼 (F-15, F-16)
   - 웹 검색 답변: 버튼을 누르면 같은 질문을 `web_search: true`로 다시 요청. 서버는 직전 답변이 같은 질문의 근거 없음(`no_evidence`)일 때만 받고, 아니면 `409 WEB_SEARCH_NOT_OFFERED` (범위 밖 질문·임의 요청 차단). OpenAI Responses API의 `web_search` 도구로 답하고, 맨 앞에 "[일반 정보] 아래 내용은 스톡냥이가 확인한 자료가 아니라 웹 검색으로 찾은 정보다냥" 표시. 제도 기준값·수치는 말할 수 있음. 본문의 링크·주소·굵은 글씨 표시는 지우고 참고한 웹 페이지는 \[웹 검색\] 출처 카드로 표시 (주소의 `utm_*` 값 제거). 하루 요청 수 1회 차감
   - 개념 질문: 근거가 있으면 근거 답변, 없으면 일반 설명으로 답하고 맨 앞에 "[일반 설명] 스톡냥이 자료에서 근거를 찾지 못해 일반적인 내용으로 설명한다(냥)." 표시. 일반 설명은 특정 회사 사실·최신 수치·제도 기준값을 말하지 않음
   - 매매 권유: 거절 문구를 맨 앞에 고정하고, 근거가 있으면 판단에 참고할 개념·사실만 정리 (F-18)
8. 후처리: 100만 이상 금액·주식 수 앞에 만·억·조 단위 표기를 붙이고 원래 숫자는 괄호에 남김(예: 1,500,000,000원 → 15억 원(1,500,000,000원)), 냥체 말투 보정. 인용한 근거로 출처 카드 생성 \[학습 자료\] \[공시\] \[보도자료\] \[웹 검색\] (F-14). 원문 주소가 같은 근거(같은 문서의 여러 청크, 같은 공시의 본문과 항목 표)는 카드 1장
9. 질문·답변·출처 카드는 세션 대화(`sessions.data.chat`, 최근 20개)에만 저장. 챗봇 답변은 RAG 자료로 재저장하지 않음

| 항목 | 명세 |
| --- | --- |
| 답변 모델 | `.env`의 `LLM_CHAT_MODEL` (현재 `gpt-6-luna`). 비어 있거나 `OPENAI_API_KEY`가 없으면 `503 LLM_UNAVAILABLE`. 프롬프트 버전 `chat-v11` (`backend/app/chat/prompts.py`) |
| 설명 깊이 | 사용자 점수(`user_skill.rating`, 없으면 1000) 구간별 템플릿(1100 미만 기초 / 1100 이상 1300 미만 보통 / 1300 이상 심화)을 답변·매매 권유·일반 설명·웹 검색 답변·오늘 배운 내용 요약 프롬프트 뒤에 붙임(`prompts.with_depth`, `docs/quiz/term_difficulty.md` 5-3). 설명 방식과 용어 풀이만 달라지고 사실·날짜·수치·인용 근거·글자 수·거절 기준은 같음. 질문 분류·검색·용어 사전 직접 답변·고정 문구에는 적용하지 않음 |
| 답변 말투 | 마스코트 냥이(여자 고양이) 말투인 냥체. 적용 범위는 챗봇의 모든 답변이며 근거 부재 거절(F-16)과 투자 권유 거절(F-18) 문구도 포함. 모든 설명 문장 끝에 "냥"을 붙임: 설명 "~다냥", 질문 "~냥?", 제안 "~자냥", 격려 "잘했다냥". 단어 속 글자는 바꾸지 않음(금융 용어를 정확히 보여야 하므로). 숫자, 금융 용어, 출처 표시, 인용문에는 적용하지 않음. 표와 목록 항목에는 붙이지 않고 설명 문장에만 붙임. 명령형 금지("사라냥", "팔아라냥"처럼 투자 권유로 읽히는 형태). 거절 문구는 어미만 바꾸고 뜻은 그대로 유지(예: "확인 가능한 근거가 없다냥"). 게임 캐릭터의 이름이나 대사는 쓰지 않음 |
| 질문 임베딩 | `RAG_EMBED_MODEL`(기본 `text-embedding-3-small`). 적재와 같은 모델이어야 하며, 바꾸면 전체 재적재 |
| 출력 토큰 한도 | 질문 분류(`ROUTER_TOKENS`)와 답변(`ANSWER_TOKENS`) 각각 3000 (`backend/app/chat/service.py`). 추론 토큰을 포함한 한도라 모자라면 추론만 하고 내용이 비어 `503 LLM_UNAVAILABLE`이 됨. 비용은 한도가 아닌 실제 사용량 기준 |
| LLM 호출 수 | 질문 1개에 분류 1회 + 임베딩 1회 + 답변 1회. 개념 질문의 근거 답변이 실패하면 일반 설명 1회 추가 (최대 3회). 오늘 배운 내용 요약은 답변 1회만. 웹 검색 요청은 웹 검색 답변 1회만 (검색 결과가 입력에 들어가 입력 토큰이 큼, 약 8,500) |
| 대화 맥락 (F-19) | 세션 대화 중 최근 3개(질문·답변 문장)를 분류 단계에 함께 보냄. 대화와 문제 풀이 잠금은 요청 쿠키의 로그인 세션에 보관해 기기(브라우저)별로 따로이고, 로그아웃하거나 세션이 만료되면 사라짐. 로그인 세션이 없는 개발 모드 `X-Dev-User` 요청은 회원별 고정 개발용 세션 사용 |
| 문제 풀이 중 잠금 | 오늘의 테스트·도전 문제를 시작하면 세션에 잠금(`quiz_lock_until`, 30분 뒤 자동 해제), 끝내면 해제. 회원 레슨(오늘의 레슨·추가 학습)은 레슨 시작 API에서 잠그고 레슨 완료 API에서 해제, 도전 자료 세트는 세트 조회에서 잠그고 세트 마지막 문항 답안에서 해제, 실데이터 문항은 문항 조회에서 잠그고 그 문항 답안에서 해제(`app/chat/state.py`의 `lock_for_quiz`·`unlock_quiz`). 체험 레슨은 잠금 없음. 화면은 잠금 동안 챗봇 버튼 비활성 |
| 요청 수 차감 | 잠금·형식 오류가 아닌 요청은 LLM 실패와 관계없이 1회 차감 (실패 요청 반복으로 비용이 나가는 것 방지) |
| 품질 목표 | 질문 40건(학습 자료 15, 공시 15, 보도자료 10) 근거 일치 80% 이상, 출처 유형 표기 100%, 거절 대상 15건 중 13건 이상 거절, 잡담 차단 |
| 질문 유형 라우팅 (F-20, 심화) | 수치 질문은 DB 조회, 서술 질문은 RAG로 분기 (미구현) |

* 출처 카드는 모든 출처에 기관명과 원문 링크를 표시하고, 출처별 이용 조건(7-5)에 따라 금감원 원문 링크는 사전 통지 후 사용, 한국거래소 자료는 원문 재게시 없이 짧은 인용과 링크만 표시. 학습 자료(용어 사전·문항)의 `url`은 앱 안 경로 형식(`/glossary/<용어>`, `/questions/<문항 ID>`)이지만 연결할 화면이 없어 출처 카드에 링크를 표시하지 않음

#### RAG 자료 적재 (`pipeline/llm/rag_index.py`)

| 자료 | 대상 | `source_type` / `source_key` | 청크 |
| --- | --- | --- | --- |
| 용어 사전 | `glossary` 전체 | lesson / `glossary:<용어>:<분류>` | 1개 (용어, 영문, 분류, 풀이, 주로 나오는 자료) |
| 학습 문항 | `learn_questions` 중 검수 완료(`reviewed = TRUE`)이고 출제 중지(`paused`)가 아닌 문항 | lesson / `question:<문항 ID>` | 1개, 900자를 넘으면 여러 개 (문제, 보기, 정답, 해설. 자료 세트 문항은 세트 자료 글을 뒤에 덧붙임). 문제 풀이 중에는 챗봇이 잠기므로 정답까지 적재 |
| 공시 본문 | `raw_disclosures.body`가 있는 최근 3년 | disclosure / 접수번호 | 여러 개. 위험 유형 분류(`mart_disclosure_labels`)가 있으면 metadata에 포함 |
| 공시 항목 표 | 위 공시의 본문에서 뽑은 '항목: 값' 목록 | disclosure / `<접수번호>:table` | 1\~2개. 표가 여러 청크로 잘려 항목과 값이 떨어지는 문제 보완 |
| 보도자료 | `raw_press_releases.body`가 있는 최근 5년 | press / `<출처>:<게시물 키>` | 여러 개 |

- 청킹: 줄 단위로 900자 이하, 앞 청크 끝 150자를 겹침, 모든 청크 앞에 제목 줄. 문서당 최대 40개. 1차 값이며 품질 비교 후 확정
- 바뀐 문서만 임베딩: 내용·제목·임베딩 모델 해시를 `metadata.content_hash`에 저장해 같으면 건너뜀
- 자료에서 빠진 문서는 삭제 (관리자가 출제 중지한 문항, 기간이 지난 공시 등). `--limit` 시험 적재 때는 삭제하지 않음
- `--dry-run`으로 임베딩 호출 없이 대상 수·글자 수 확인

### 6-4. 세션·계정·관심 종목 (F-01, F-02, F-03)

| 기능 | 명세 |
| --- | --- |
| 체험 모드 | 로그인 없이 1장 첫 레슨 체험. 계정 화면(헤더 오른쪽 위 톱니바퀴 버튼)에서 로그인·가입. 레슨 기록은 서버 세션에만 보관, 종료·만료 시 삭제. 챗봇은 로그인 사용자만 사용 |
| 세션 저장 | PostgreSQL `sessions` 테이블 (세션 ID, 세션 데이터 JSONB, `user_id`, `expires_at`). 무작위 토큰(`secrets.token_urlsafe(32)`)을 `HttpOnly`·`SameSite=Lax` 쿠키 `sn_session`으로 전달하고(운영은 `Secure`), 테이블의 세션 ID는 토큰의 SHA-256 해시만 저장. 로그인·가입할 때마다 새 세션 ID 발급(세션 고정 방지). 로그인 세션 연장은 마지막 연장 후 1시간이 지난 요청에서만 기록. 정지된 계정의 세션은 삭제 후 `403 ACCOUNT_SUSPENDED`. 만료된 세션 행은 가입·로그인에 성공할 때 함께 삭제 |
| 세션 만료 | 체험: 만료 시각 없는 쿠키(창을 닫으면 브라우저가 삭제)로 전달하고, 서버의 `expires_at`은 마지막 요청 후 24시간. 로그인: 쿠키와 `expires_at` 모두 마지막 요청 후 30일, 요청할 때마다 연장. 만료된 세션 요청은 체험이면 `UI-SESSION-EXPIRED`, 로그인이면 `401`(`UI-AUTH-EXPIRED`). 만료된 세션 행(로그인·체험·개발용)은 가입·로그인에 성공할 때 함께 삭제 |
| 가입·로그인 | 닉네임 + 비밀번호. 닉네임 2~20자 한글·영문·숫자·밑줄(_)(밑줄만으로는 불가, 공백·다른 특수문자 불가), 영문 대소문자 구분 없이 중복 판정(`uq_users_nickname_lower`, 중복 `409 NICKNAME_TAKEN`), 가입 후 변경 불가. 비밀번호 8~64자, 조합 규칙 없음. 규칙 위반은 `422 INVALID_NICKNAME` / `422 INVALID_PASSWORD`. 비밀번호는 Argon2id 해시 저장(관리자 웹과 같은 방식). 이메일·실명·전화번호 미수집. 가입하면 바로 로그인. 로그인 실패는 닉네임이 없을 때와 비밀번호가 틀릴 때 같은 문구(`401 LOGIN_FAILED`). 정지 계정(`users.status = suspended`)은 비밀번호가 맞을 때만 `403 ACCOUNT_SUSPENDED`로 알림 |
| 로그인 시도 제한 | `login_attempts`에 실패 1건당 1행. 최근 15분 실패가 닉네임(소문자) 기준 5회 또는 IP 기준 20회 이상이면 `429 RATE_LIMITED` (가장 오래된 실패가 15분을 넘기면 다시 시도 가능). 없는 닉네임의 실패도 기록. 로그인에 성공하면 그 닉네임의 실패 기록 삭제. 가입·로그인에 성공할 때 15분이 지난 실패 기록 전체 삭제. IP는 접속 주소이고, 접속 주소가 신뢰 프록시(`TRUSTED_PROXIES`)면 `X-Forwarded-For`를 오른쪽부터 보며 신뢰 프록시가 아닌 첫 주소 사용(클라이언트가 넣은 왼쪽 값과 신뢰 프록시가 아닌 곳의 헤더는 무시). 프록시 설정은 9-3 |
| 요청 위조(CSRF) 방어 | `SameSite=Lax` 쿠키 + 변경 요청(POST·PUT·PATCH·DELETE)의 `Origin` 헤더 확인. `Origin`이 있으면 `ALLOWED_ORIGINS`에 있는 주소만 허용(`403 ORIGIN_NOT_ALLOWED`), 없는 요청(앱 밖 도구)은 통과. Vite 개발 서버와 nginx는 `/api`를 넘길 때 `Host` 헤더를 backend 주소로 바꾸므로 `Host` 비교 대신 허용 주소 목록 사용. 화면과 API가 같은 주소라 CSRF 토큰을 따로 주고받지 않음 |
| 비밀번호 분실 | 관리자 웹(6-10)에서 임시 비밀번호 발급(유효 24시간, 해시만 저장). 임시 비밀번호로 로그인하면 `must_change_password`가 TRUE라 새 비밀번호 설정(POP-08)을 마칠 때까지 다른 API는 `403 PASSWORD_CHANGE_REQUIRED`. 유효 시간이 지나면 로그인 불가(`401 TEMP_PASSWORD_EXPIRED`). 새 비밀번호 설정 시 두 값을 초기화 |
| 비밀번호 변경 | 계정 화면(SCR-09) POP-11. 현재 비밀번호 확인 후 새 비밀번호 저장(가입 규칙과 같고 현재 값과 같으면 거절). 현재 비밀번호가 틀리면 `400 WRONG_PASSWORD`, 실패 횟수는 로그인 시도 제한과 같이 셈. 성공하면 현재 세션은 유지하고 같은 회원의 다른 세션은 삭제 |
| 세션 이관 | 로그인 시 사용자 확인(POP-02) 후 세션의 체험 레슨 기록·테스트 결과·체험한 단어 5개를 DB로 이관(단어장 반영) (T-24). 체험한 날 같은 문제로 오늘의 레슨을 풀고 마친 것처럼 채점·레슨 완료 처리를 다시 실행하므로 경험치·코인·배지·주간 목표도 로그인 후 레슨과 같음. 계정에 같은 레슨 기록이 있으면 계정 기록 유지. 이관하거나 [저장하지 않기]를 고르면 세션의 체험 기록 삭제 |
| 불러오기 | 재방문 시 진도·단어장·도전 기록·보상·관심 종목 로드 |
| 관심 종목 (F-02) | 수료 사용자만 등록 (프로필 화면 관심 종목, 화면 SCR-06 접근 조건과 같음). 종목명 또는 6자리 종목코드 검색 → 종목→업종 대응표(`stock_sectors`) 최신 기준일 종목으로 매핑(`corp_master` 적재 전이라 대응표 사용, 우선주·스팩 등 KRICS 업종표에 없는 종목은 등록 불가), 최대 30종목, 같은 종목 중복 등록 불가. 수량·금액은 받지 않음. `user_watchlist`(`user_id`, `stock_code`, `added_on`)에 저장. 관심 종목 대장주 비교(F-33)와 애널리스트 의견(F-54)에 사용. 목록의 종목 행을 누르면 애널리스트 의견(POP-10, 심화 F-54, 6-11) |
| 활동일 기록 | 로그인 또는 로그인 상태의 첫 API 요청 시 `user_activity_days`에 (회원, 한국 시간 날짜) upsert. 같은 날 두 번째부터는 `last_seen_at`만 갱신. 관리자 웹 사용자 통계(6-10)의 기준 데이터. 별도 API 없이 현재 사용자 확인 의존성에서 기록 |
| 탈퇴 사유 설문 | 회원탈퇴 확인(POP-03)에서 선택 응답. 사유 코드(복수 선택: too_hard, too_easy, no_time, not_useful, bugs, other_service, privacy, other)와 의견 500자 이하. 응답하지 않아도 탈퇴 가능. `withdrawal_surveys`에 회원 ID 없이 저장하고, 함께 저장하는 값은 가입 후 일수·완료 레슨 수·수료 여부·마지막 장(삭제 직전 계산)뿐 |
| 버그 제보 | 계정 화면(SCR-09) [버그 제보] → POP-09. 분류(error / display / content / other), 내용 1~2000자, 화면 ID·앱 버전은 자동 첨부. 로그인 사용자만, 회원당 하루 10건. `bug_reports`에 저장하고 회원 데이터 삭제 시 제보는 남기고 회원 ID만 비움 |
| 회원탈퇴 | `users` 행을 삭제하면 `user_id`를 참조하는 회원 테이블 행(학습 기록·단어장·도전 기록·보상·모의 계좌·관심 종목·코인·꾸미기 아이템·세션·활동일, 심화 커뮤니티의 글·댓글·좋아요·신고·제한)이 외래 키 `ON DELETE CASCADE`로 같은 트랜잭션에서 함께 삭제, 삭제 후 조회 0건 (T-23). 버그 제보·문항 신고는 남고 `user_id`만 NULL(`ON DELETE SET NULL`). 설문 저장과 회원 삭제는 한 트랜잭션. 성공하면 세션 쿠키를 지워 체험 모드로 돌아감. 새 회원 테이블은 `users` 외래 키에 `ON DELETE CASCADE`를 달아야 탈퇴 때 함께 삭제됨 |

### 6-5. 업종 대장주 비교 (F-33)

| 항목 | 명세 |
| --- | --- |
| 업종 분류 | 한국거래소 KRICS 중분류 24개의 이름을 업종명으로 사용 (예: 반도체 및 디스플레이). 담당자가 정보데이터시스템에서 중분류별로 직접 내려받은 .xls 사용(자동 수집 안 함). KRICS는 두 시장 공통 분류지만 대장주·트렌드는 (시장, 업종명) 단위로 유가증권시장과 코스닥을 따로 묶음. 시장 구분은 KRX 일별 시세의 `MKT_NM` |
| 선정 | 같은 (시장, 업종)의 시가총액 상위 3개 보통주(종목코드 끝자리 0). 대상 종목이 포함되면 자신을 빼고 다음 순위로 채움(화면 비교 시) |
| 업종 트렌드 지표 | 대장주 3개 시가총액 합의 1·3·6개월(20·60·120거래일) 변화율 = 대장주 수익률. 같은 시장 전체 보통주 시가총액 합의 변화율 = 시장 수익률. 차이 = 시장 대비 초과 수익률. +3%p 이상 "시장보다 강함", -3%p 이하 "시장보다 약함", 그 사이 "시장과 비슷", 기간 데이터가 모자라면 "데이터 부족" (기준값은 분포 확인 후 조정) |
| 계산 기준 | 시가총액 합으로 계산해 시가총액 가중. 액면분할·병합은 시가총액이 그대로라 보정 불필요, 유상증자·전환사채 전환으로 늘어난 시가총액은 상승으로 잡히는 한계. 기간 시작일에 시세가 없는 종목(신규 상장 등)은 그 기간 계산에서 빼고 사용 종목 수 기록 |
| 비교 항목 | 최근 1·6개월 수익률, 부채비율·영업이익률·매출 성장률 |
| 한 줄 안내 | 템플릿 문장. 종목 수익률과 대장주 시가총액 합 변화율의 차이로 판단: ±3%p 이내면 업종 흐름과 비슷, 그보다 크면 강함·약함으로 안내 |
| 예외 | 업종 종목 4개 미만이면 있는 만큼 표시하고 안내. 금융업은 재무제표 구조가 달라 재무비율 대신 "금융업은 재무비율을 비교하지 않아요"로 표시하고 주가만 비교(`corp_master`가 비어 있어 업종명이 `금융`인지로 판단). 업종 1위 종목은 자신을 뺀 다음 순위 3개 표시 (T-27) |
| 관심 종목 적용 | 수료 후 등록한 관심 종목(F-02, 종목만, 수량·금액 없음)마다 종목→업종 대응표(`stock_sectors`)로 (시장, 업종)을 찾고, 그 업종의 트렌드(시장 대비)와 내 종목 비교를 보여 줌. 내 종목 비교 = 내 종목 시가총액 변화율 − 대장주 3개(내 종목 제외, 다음 순위로 채움) 시가총액 합 변화율. ±3%p 이내 "업종 흐름과 비슷", 그보다 높으면 "업종보다 강함", 낮으면 "업종보다 약함". KRICS 파일에 없는 종목(우선주, 스팩, 해외 기업 등)은 "업종 정보 없음" |
| 표시 원칙 | 비교 정보만 제공. "대장주로 바꾸세요" 같은 종목 교체 권유 표현 금지. 업종 트렌드는 지난 기간 흐름 요약이며 앞으로의 주가를 예측하지 않음 |

### 6-6. 오늘의 레슨·단어 테스트·단어장·도전·보상 (F-34, F-37~F-39, F-43, F-44)

| 항목 | 명세 |
| --- | --- |
| 챕터 | `learn_chapters`: 1 주식(주식 기초, 시장 심리·공포지수) / 2 금융(금융 기초, 금융상품) / 3 공시. 1~3장 모두 수료 조건. 2장은 도전 자료 세트만 있고 실데이터 문항 유형 없음. 공포지수는 뜻과 읽는 법만 배우는 단어이며 지수 값은 계산하지 않음 |
| 오늘의 레슨 | 하루 1개 (날짜 기준 Asia/Seoul 자정). 진도상 다음 레슨(모두 마쳤으면 반복 레슨)을 `session_kind = 'today'`로 시작. 오늘 시작하고 마치지 않은 오늘의 레슨·추가 학습은 다시 요청하면 같은 문제로 이어서 응답(횟수 차감 없음). 오늘의 레슨을 이미 마쳤으면 `409 TODAY_LESSON_DONE` |
| 추가 학습 | 오늘의 레슨 완료 후 하루 최대 4회, 1회 = 다음 레슨 1개 (`session_kind = 'extra'`). 오늘의 레슨 미완료면 `409 TODAY_LESSON_REQUIRED`, 오늘 `extra` 4건이면 `409 EXTRA_LIMIT_REACHED`. 판단은 `user_lesson_progress`의 `learned_on`·`session_kind`로 서버에서 수행 |
| 챕터 열림 | 1·2장은 처음부터 열리고, 1·2장의 레슨을 모두 완료하면 3장이 열림. 도전 자료 세트·실데이터 유형은 그 챕터의 레슨을 모두 완료하면 열림. 잠긴 챕터는 `403 LESSON_LOCKED` |
| 단어 선정 | DB 자료(뉴스·공시·보도자료)에서 뽑은 용어의 단어 난이도 6단계(용어 난이도 `glossary.difficulty` 하 → 중 → 상, 같은 난이도는 최고 수준 `glossary.max_level` 하수 → 중수)와 출현 빈도(`glossary.frequency`)로 챕터 안 순서를 정하고 5개씩 `learn_lesson_words`에 묶음. 출제 범위·분류(`glossary.category`, `subcategory`)와 업종 도메인 지식 배제 기준은 `docs/quiz/quiz.md`. 자동 묶음은 `pipeline/process/lessons.py`: 분류별(1장 주식·시장, 2장 금융·경제, 3장 기업·공시) 6단계 순, 같은 단계는 빈도 큰 순(같으면 가나다순)으로 5개씩, 마지막 레슨은 5개보다 적을 수 있음. 제목은 단어를 `·`로 연결, 작성자 `template:difficulty`, 검수 완료로 적재. 1·2장 레슨은 첫 단어의 순서로 섞어 `seq`를 이어서 매기고 3장은 1부터 따로 매김(배우는 순서: 1·2장 `seq` 순 → 3장 `seq` 순). 이미 레슨이 있으면 `--rebuild`를 붙일 때만 다시 묶음(`docs/quiz/term_difficulty.md` 4-2) |
| 반복 레슨 | 모든 레슨을 완료한 뒤에도 수료 여부와 관계없이 출제할 단어(틀린 단어, 복습할 단어, 테스트 전 단어)가 있으면 레슨이 하나씩 계속 나옴. 출제할 첫 단어가 든 레슨을 회차(`user_lesson_progress.round_no`)를 올린 새 행으로 기록하고 처음 기록은 유지. 하루 횟수, 출제 순서, 카드와 문항의 1:1 규칙은 같음. 학습일·주 5회 목표·정답 보상은 같게 반영하고 레슨 완료 경험치·코인은 지급하지 않음. 출제할 단어가 없으면 `409 ALL_LESSONS_DONE` |
| 맞힌 레슨 | 완료했고 카드 단어가 모두 `status = 'correct'`인 레슨. 학습 탭 맨 아래에 장별로 접어 표시(SCR-01-E07). 카드 단어 중 하나라도 틀리면 목록에서 빠지고, 다시 맞히면 돌아옴. 반복 레슨은 앞의 맞힌 레슨에 없는 단어가 있을 때만 포함 |
| 레슨 구성 | 시작 시 `learn_lesson_words`의 단어 5개를 `user_words`에 `status = 'untested'`로 추가하고 테스트 5문제를 정해 `user_lesson_progress.question_ids`에 고정. 단어 카드(`glossary.explanation`, `glossary.card`)는 고정한 문항의 단어로 문항과 1:1, 같은 순서이며 다시 나온 문항의 단어도 포함. 레슨에 정해진 단어와 다를 수 있어 레슨 제목(`title`)도 카드 단어를 `·`로 연결해 응답. 문제가 0개면 레슨에 정해진 단어의 카드만 응답 |
| 테스트 구성 | 5문제 고정. ① `status = 'retry'`이고 `last_wrong_on < 오늘`인 단어의 `retry_question_id`(틀린 문항 그대로, `last_wrong_on` 오래된 순) ② 복습할 날이 된 `status = 'correct'` 단어(복습할 날이 오래된 순, 최대 2개) ③ `status = 'untested'`인 단어(`learned_on`, 레슨 순서, `word_no` 순)로 5칸을 채움. ②와 ③은 단어마다 `purpose = 'word'`이고 출제 중지(`paused`)와 검수 결과(`review_result`) 수정 필요·폐기가 아닌 문항(검수 완료 여부(`reviewed`)는 출제 조건이 아님. 하수 단어당 3개 이상, 최고 수준이 중수 이상인 단어는 중수 3개 이상 추가) 중 사용자 점수(`user_skill.rating`)와 문항 점수(`learn_question_stats.rating`)로 계산한 예상 정답 확률이 0.75에 가장 가까운 1개 선택(차이 0.05 이내가 여럿이면 그중 무작위, `docs/quiz/term_difficulty.md` 4-4). 같은 조건이면 배운 날, 레슨 순서, 카드 순서. 낼 수 있는 단어 문항이 없는 단어는 건너뛰어 테스트 전으로 남기므로 문제가 5개보다 적을 수 있음(0개면 카드만 보고 레슨 완료) |
| 채점 | 서버 채점. 정답·해설은 문항 응답 후에만 응답. 맞히면 `status = 'correct'`, 틀리면 `status = 'retry'`, `last_wrong_on = 오늘`. 5문제를 모두 풀면 레슨 완료 (정답률 기준 없음). 같은 단어는 하루 1번만 기록에 반영하고, 다시 제출하면 기록을 바꾸지 않고 채점 결과만 응답. 반영한 답안은 `user_word_answers`에 풀이일·문항·결과로 기록. 그 문항의 첫 답안이면 사용자 점수(`user_skill`)와 문항 점수(`learn_question_stats`)를 Elo 방식으로 갱신(첫 레슨 평가를 마친 뒤부터, 도전 답안도 같음, `app/skill.py`, `docs/quiz/term_difficulty.md` 4-3). 단어를 처음 맞히면 코인 지급(단어마다 1번) |
| 틀린 문항 재출제 (F-37) | 틀리면 그 문항을 `retry_question_id`에 저장하고 다음 날부터 같은 문항 그대로 출제(`last_wrong_on < 오늘` 조건), 맞힐 때까지 계속 출제. 관리자가 출제 중지한 문항(`paused = TRUE`, 6-10)이면 같은 단어의 다른 출제 가능 문항으로 대신 출제. 응답에 이전 출제 여부(`retry = true`)를 담아 화면에 "다시" 표시. 이번 레슨 단어 중 칸이 모자라 나오지 못한 단어는 `untested`로 남아 다음 레슨에서 카드와 문항이 함께 나옴. 모든 레슨을 완료한 뒤 남은 단어는 반복 레슨으로 출제 |
| 맞힌 단어 복습 (F-37) | 복습할 날 = `last_answered_on` + 간격. 간격은 `correct_count`로 정함: 1이면 5일, 2이면 15일, 3이면 30일, 4 이상이면 출제하지 않음. 문항은 `user_word_answers`에 없는(아직 풀지 않은) 문항 중에서 선택하고, 모두 풀었으면 마지막에 푼 문항만 제외, 출제 가능 문항이 1개뿐이면 그 문항. 틀리면 `retry`로 바뀌어 틀린 문항 재출제 규칙을 따르고, `correct_count`가 늘지 않으므로 맞힐 때까지 다음 간격으로 넘어가지 않음. 출제 가능 문항이 없는 단어는 최대 2개에 세지 않음 |
| 다시 보기 | 완료한 레슨에서 출제된 단어(`question_ids`)의 카드는 언제든 조회 가능. 출제 문항 기록이 비어 있으면 레슨에 정해진 단어의 카드. 진행 기록·경험치·추가 학습 횟수·단어 상태에 반영하지 않음 |
| 단어장 (F-43) | `user_words` + `glossary` 조회. 상태(테스트 전 / 다시 나올 예정 / 맞힘)·챕터 필터, 검색, 정렬(최근 배운 순 / 가나다순). 문제 풀이 기능 없음. 단어 상세의 테스트 기록은 `user_word_answers`(채점 때 기록에 반영한 답안, 단어마다 하루 1행) |
| 도전 (F-44) | 완료한 챕터의 ① 자료 세트(`learn_challenge_sets` + 세트 문항 3~5개, 1~3장) ② 실데이터 문항 유형(1장·3장)을 출제. 모두 `purpose = 'challenge'`, `reviewed = TRUE`. 자료 세트 작성 기준(선택지 합계 150자 미만, 수치는 대소·증감·유무만, 사칙연산 초과 금지)은 `docs/quiz/quiz.md`. 횟수 제한 없음, 풀이는 `user_challenge_attempts`에 기록. 같은 `case_key`는 같은 사용자에게 재출제 간격 30일. 실데이터 문항은 유형별로 1문항씩 출제: 최근 30일 안에 푼 문항과 같은 사례 문항을 빼고 안 푼 문항 먼저, 같으면 최신 문항. 유형에 문항이 없으면 `data_status = not_available` |
| 보상 | 경험치: 기록에 반영한 정답 1문제 10(오답·건너뜀 0, 같은 단어는 하루 1번), 레슨을 처음 완료하면 20(문제 없는 레슨 포함, 반복 레슨 제외). 레벨 = 경험치 // 100 + 1, 경험치 막대는 현재 레벨 안에서 쌓인 양(경험치 % 100). 주 5회 학습 목표: 오늘의 레슨 완료로 이번 주(월~일) 완료일이 5일이 되면 연속 달성 주 갱신(지난주도 달성했으면 +1, 아니면 1), 마지막 달성 주가 지난주보다 오래되면 0으로 표시(경험치·배지 유지). 배지 19개: 첫 레슨(레슨 처음 완료), 1장·2장·3장 완료(그 장 검수 완료 레슨 모두 완료), 수료(1~3장 레슨 모두 완료), 첫 주간 목표(한 주 오늘의 레슨 5일 완료), 2주 연속(주간 목표 2주 연속 달성, 커뮤니티 해금), 4주 연속(주간 목표 4주 연속 달성), 레슨 10개(서로 다른 레슨 10개 완료), 레벨 5, 일주일 개근(한 주 7일 모두 오늘의 레슨 완료, `weekly_points`의 `week7` 기록), 단어 50개(`user_words` 맞힘 50개), 다시 도전(틀린 적 있는 단어 10개를 다시 맞힘), 첫 도전(도전 문항 첫 풀이), 도전 20문항(서로 다른 도전 문항 20개 맞힘), 첫 뉴스 문제(오늘의 문제 첫 정답), 뉴스 7일(오늘의 문제를 맞힌 날 7일, 연속 아님), 이번 주 3등 안(주간 학습 순위 보상 `weekly_rank` 기록), 첫 꾸미기(아이템 첫 구매, 장 완료 지급 아이템 제외). 배지가 바뀔 수 있는 API(레슨 완료, 단어·도전·오늘의 문제 정답, 아이템 구매, 주간 순위 보상 cron)가 기록을 커밋한 뒤 조건을 모두 확인해 아직 없는 배지를 지급하고 한 번 받으면 유지(`app/badges.py` `award_badges`, 레슨 완료 밖은 `store.service.grant_badges`). 새로 받은 배지마다 배지별 코인 1번(첫 레슨 20, 1·2·3장 완료 각 50, 수료 100, 첫 주간 목표 30, 2주 연속 50, 4주 연속 100, 레슨 10개 30, 레벨 5 30, 일주일 개근 50, 단어 50개 30, 다시 도전 30, 첫 도전 20, 도전 20문항 50, 첫 뉴스 문제 20, 뉴스 7일 50, 이번 주 3등 안 50, 첫 꾸미기 20, `shared/store_items.json`의 `badge_rewards`). 챕터 완료·수료 코인과 별도, 기능 추가 전에 받은 배지는 지급 안 함 → `user_learning` |
| 주 5회 목표 | 월~일(Asia/Seoul) 한 주에 오늘의 레슨(`session_kind = 'today'`)을 완료한 날이 5일 이상이면 그 주 달성. 달성한 주가 이어진 수를 `streak_weeks`로 기록하고, 4일 이하로 끝난 주가 생기면 다음 주부터 0에서 다시 셈. 이번 주 완료 일수는 `user_lesson_progress`에서 계산 |
| 주간 리더보드 | 학습 탭(활동 점수, `board = 'learn'`)과 도전 탭(`board = 'challenge'`)에 이번 주 순위 표시. 점수는 `weekly_points`에 1건마다 1행(기본 키 `user_id`·`board`·`week_start`·`ref_key`로 같은 문항은 한 주에 1번만). 학습: 기록에 반영한 단어 테스트 정답 1문제 1점(`ref_key = 'q:문항 ID'`), 월~일 7일 모두 오늘의 레슨을 완료하면 +10점(`week7`, 일요일 레슨 완료 때). 도전: 정답 1문제 1점(오답 0, 같은 문항을 다시 맞혀도 1번). 주는 월요일 0시~일요일 24시(Asia/Seoul)이고 주가 바뀌면 `week_start`가 달라져 0점부터 시작. 순위는 점수 합 내림차순, 같으면 마지막 점수를 먼저 얻은 사람(`earned_at` 최댓값이 이른 순), 정지 회원 제외. 응답은 상위 10명과 내 순위. 학습 보상: 매주 월요일 0시(KST) cron이 `python -m app.leaderboard`(backend 컨테이너)로 지난주 1·2·3등에게 `shared/store_items.json`의 `rank_rewards`(50·30·15코인) 지급, `coin_ledger` 사유 `weekly_rank`·참조 `learn:그 주 월요일`로 한 번만 |
| 레슨 완료 | `POST /api/learn/lessons/{id}/complete`가 레슨 시작 API가 만든 `user_lesson_progress`에 `completed_at` 기록. 시작 기록이 없으면 `409 LESSON_NOT_STARTED`, 테스트 문제(건너뛰기 포함)에 모두 답하기 전이면 `409 QUESTIONS_REMAINING`(답한 문제 = 문항 단어의 마지막 답안일이 레슨 시작일 이후, 삭제된 문항 제외. 체험 레슨도 같음), 이미 완료한 레슨은 기록을 바꾸지 않고 현재 상태만 응답. 처음 완료하는 레슨이면 정답 수로 초기 사용자 점수 설정(`docs/quiz/term_difficulty.md` 5-1). 레슨 완료·챕터 완료 코인 지급(같은 레슨·챕터는 1회) |
| 수료 | 수료 조건 챕터(`learn_chapters.required_for_completion`, 1~3장)의 검수 완료 레슨을 모두 완료하면 `user_learning.completed_on` 기록. 레슨 완료 API에서 판정. 수료 후 기능은 수료 전 `403 COURSE_NOT_COMPLETED` |
| 모의 계좌 지급 | 외부 증권사·은행 연동 없이 DB의 가상 보유 기록과 수집한 종가로 계산. 지급 종목(`reward_stock_options`)은 업종별 시가총액 1위(6-1의 8-1단계). 수료 사용자가 1개 선택 → 가상 지급 금액 1,000,000원 ÷ 지급일 종가(지급일 이전 가장 최근 거래일, KRX 일별 시세)로 `shares`(소수 6자리, 아래 버림) 계산해 `user_mock_holdings` 저장. 평가금액(원 단위 반올림)·수익률(%, 소수 2자리)은 조회 시 최신 종가로 계산. 1인 1회, 지급 후 변경 불가. 수정주가가 아니어서 지급 후 액면분할·병합 종목은 수익률이 틀어지는 한계 |
| 수료 후 추천 | 학습 탭 수료 후 카드(SCR-01-E03)가 도전 목록 API(`GET /api/challenge/types`)에서 도전 문제 1개를 골라 추천. 열린 챕터의 자료 세트·실데이터 유형(문항이 있는 것) 중 아직 한 문항도 풀지 않은 문제에서 예상 정답 확률(`expected_rate`)이 0.75에 가장 가까운 문제(같으면 장 순서, 목록 순서), 모두 풀었으면 정답률이 가장 낮은 문제. 별도 API 없이 화면이 도전 목록 응답으로 계산하고, 고를 문제가 없거나 불러오지 못하면 도전 탭으로 안내 |
| 문항 자료 | 실데이터 문항 응답에 풀이용 표(`table`, `materials.table` 그대로)와 차트(`chart`) 포함. 차트는 `materials.chart`가 있을 때 `materials.stock`(1종목) 또는 `stocks`(여러 종목)의 기준일(`base_date`)까지 `period_days`(기본 120) 거래일 KRX 종가로 계산: 1종목은 종가(원), 여러 종목은 첫날 0% 누적 수익률(%), 시세 없는 날은 null. `materials.mark_date`가 있으면 그날 표시(급변일 문항) |
| 저장 | 로그인 사용자만 DB 저장. 체험 모드는 1장 첫 레슨을 맨 처음 1번만 제공(다시 하기·추가 학습·단어장·도전 없음)하고 세션에 보관. 체험 완료 후 레슨 시작 요청은 `403 TRIAL_ALREADY_USED` |
| 체험 레슨 처리 | 레슨 시작(`today`)·답안 채점·레슨 완료 API는 비로그인이면 체험 레슨으로 처리(`app/trial.py`). 첫 시작 때 `user_id` 없는 세션을 만들고 만료 시각 없는 쿠키로 전달(서버 만료는 마지막 요청 후 24시간). 기록은 `sessions.data.trial`(레슨 ID, 시작일, 문항 ID, 문항별 처음 제출 결과, 완료 여부)에만 보관하고 학습 테이블에는 쓰지 않음. 테스트 문제는 레슨 단어마다 낼 수 있는 단어 문항 중 기본 사용자 점수(1000)로 계산한 예상 정답 확률이 0.75에 가장 가까운 1개. 체험 완료 응답은 경험치·코인·배지 0. 추가 학습·다시 보기는 비로그인이면 `401`. 로그인·가입하면 체험 기록을 새 로그인 세션으로 옮김(세션 ID는 새로 발급). 옮긴 첫 레슨 평가 결과로 초기 사용자 점수 설정(`docs/quiz/term_difficulty.md` 5-2) |
| 출제 금지 | 매매 판단을 묻는 문항, 미래 예측 문항 |

### 6-7. 실데이터 문항 생성 (F-36, 도전)

유형별 템플릿, 풀이용 표 형식, 데이터 형식, 기준값 근거, 확인 필요 사항은 `docs/quiz/quiz_pipeline_spec.md`. 표에서 (미구현)으로 표시한 유형은 설계만 있고 `build_questions.py`에 없음

| 문항 유형 (`qtype`) | 챕터 | 제시 자료 (`materials`) | 정답 산출 (`evidence`) | 자동 검사 |
| --- | --- | --- | --- | --- |
| `vol_pick` 변동폭 큰 종목 (미구현) | 1 | 4개 종목 6개월 차트 + 풀이용 표(하루 최대 상승률·최대 하락률, 등락률 절댓값 2% 초과 일수) | `raw_prices`로 계산한 120거래일 일 수익률 표준편차 최대 종목 | 1위와 2위 변동성 차이 1.0%p 이상, 표의 2% 초과 일수에서 정답 종목 단독 1위 |
| `mdd_range` 최대낙폭 구간 (미구현) | 1 | 1개 종목 1년 차트 + 풀이용 표(보기 구간별 고점·저점 종가) | `raw_prices`로 계산한 최대낙폭 고점·저점 일자 | 보기 구간끼리 겹치지 않음, 최대낙폭과 2위 하락 구간 낙폭 차이 10%p 이상, 오답 하락 구간 3개 이상 |
| `mcap_order` 시가총액 순서 (미구현) | 1 | 4개 종목 주가·발행주식수(기준일 표시) | 시가총액 순서 | 인접 순위 시가총액 차이 10% 이상 (작은 쪽 기준) |
| `jump_cause` 원인 공시 | 3 | 종목 차트(급변일 앞 40거래일 \~ 뒤 20거래일, 급변일 표시), 같은 시기 공시 제목 4개 | `mart_price_jumps.cause_rcept_no` | `usable = TRUE`, 오답 공시 3건 확보, 선택지 4개 중복 없음, 선택지 합계 150자 미만, 질문문 물음표 종결, 오답별 해설 번호 일치, 선수 용어가 3장 이하 용어 사전에 있음, 하위 분류가 용어 사전에 있음, 이모지·'~다' 종결 없음. 경고(적재하고 `auto_check.warnings`에 기록): 정답 길이가 오답 평균의 1.5배 초과, 선택지에 숫자 포함 |
| `risk_type` 공시 위험 유형 (미구현) | 3 | 공시 제목 + 3줄 요약 | `mart_disclosure_labels.risk_type` (`reviewed = TRUE`) | 요약에 유형명이 그대로 나오지 않음 |
| `limit_event` 상한가·하한가 | 1 | 종목 차트(표시일 앞 40거래일 \~ 뒤 20거래일) + 전 거래일·표시일 종가·거래량 표 | KRX 종가 일 수익률 절댓값 29.5% 이상 → 상한가 / 하한가 (보기: 상한가, 하한가, 거래정지, 서킷브레이커) | 권리락·분할·병합일 제외, 전 거래일 시세 있음, 상장주식수 변화 없음, 거래량 있음 |
| `profit_turn` 영업이익 흐름 | 3 | 2개년 매출액·영업이익 표(억 원, 연결) | `raw_financials` 사업보고서 연결 영업이익의 전기·당기 부호 → 흑자전환 / 적자전환 / 흑자 지속 / 적자 지속 | 유가·코스닥 상장사, 2023년 이후 사업연도, 두 해 영업이익 절댓값 1억 원 이상 |
| `rights_method` 유상증자 방식 | 3 | 유상증자결정 본문의 신주배정기준일, 1주당 신주배정주식수, 제3자배정 정관 근거 (증자방식 항목은 숨김) | 증자방식 → 주주배정(실권주 일반공모 포함) / 주주우선공모 / 일반공모 / 제3자배정 | 표의 세 항목으로 다시 판정한 방식이 증자방식과 같음 |
| `rights_dilution` 신주 발행 규모 | 3 | 유상증자결정 본문의 보통주 신주 수, 증자 전 발행주식총수 | 신주 수 ÷ 증자 전 주식 수 → 10% 미만 / 10\~25% / 25\~50% / 50% 이상 | 비율이 구간 경계와 2%p 이상 떨어짐 |
| `reduction_type` 감자 방식 | 3 | 감자결정 본문의 감자비율, 감자 전후 자본금, 1주당 지급 대금, 감자사유 (감자방법은 숨김) | 감자방법의 무상·유상(결손 보전 목적 주식병합은 무상) → 무상감자 / 유상감자 (보기: 주식병합, 액면분할 포함) | 자기주식 소각 제외, 자본금 감소, 유상감자는 1주당 지급 대금 있음·무상감자는 없음 |
| `split_type` 회사분할 방식 | 3 | 회사분할결정 본문의 분할설립회사 재상장신청 여부, 신주배정조건, 주주 주식수 비례여부 (분할방법은 숨김) | 분할방법의 인적·물적 → 방식과 신설회사 주식을 받는 쪽의 조합 4개 중 하나 | 인적·물적 중 하나만 나옴, 인적분할은 재상장신청 예·물적분할은 아니오 |
| `adjust_event` 주가 조정 사건 | 3 | 종목 차트(표시일 앞 40거래일 \~ 뒤 20거래일) + 전 거래일·표시일 종가·상장주식수 표 | `mart_price_adjust_events.kind` → 액면분할 / 주식병합 / 권리락 (보기: 하한가 포함) | 액면분할은 주식수 1.5배 이상·주가 하락, 주식병합은 주식수 1.5분의 1 이하·주가 상승, 권리락은 주식수 그대로·주가 -10% 이하이고 하한가 미만 |

| 항목 | 명세 |
| --- | --- |
| 급변일 기준 (`price_jumps`) | 일 수익률 절댓값 ≥ 그 종목 120거래일 일 변동성 × 3. KOSPI 일 수익률 절댓값 2% 이상인 날, 분할·병합·권리락일, 거래정지 직후 첫 거래일 제외 |
| 원인 공시 연결 | 급변일 당일 장 마감(15:30) 전 또는 전 거래일 장 마감 후 접수된 위험 유형 공시. 후보가 정확히 1건일 때만 `usable = TRUE`. 접수 시각은 `raw_disclosures`(DART)에 없어 KIND 공시 상세검색 접수 시각으로 보완(`pipeline/collect/kind_disclosure_times.py`, 원인 후보 구간만 수집. `docs/quiz/quiz_pipeline_spec.md` 5장) |
| 종목 선정 (`vol_pick`) | 생성일 직전 거래일 KOSPI 시가총액 상위 200개 종목 중 업종(`stock_sectors`, 제안. `corp_master` 업종은 비어 있음)이 서로 다른 4개를 무작위 선택. 관리종목·거래정지 종목, 120거래일 주가가 모자라는 종목, 차트 기간 안에 분할·병합이 있는 종목(수정주가가 아닌 종가 사용 시, 제안) 제외 |
| 풀이용 표 | `vol_pick`, `mdd_range`는 풀이에 필요한 값을 제시 자료에 표로 표시. 정답 값 자체(변동성, 낙폭)는 넣지 않고, 표만으로 구한 답이 정답과 같아야 함 |
| 질문문 | 자료가 보여 주는 현상은 질문문에 적지 않고 암시적으로 표현. 예: `jump_cause` "<종목> 차트에 표시한 날 발표되었을 것으로 추측되는 공시로 적절한 것은?" |
| 선택지 분량 | 4개 글자 수 합계 150자 미만 (`docs/quiz/quiz.md`) |
| 오답 구간 (`mdd_range`) | 하락 구간: 고점(그때까지의 최고 종가)부터 그 고점을 회복하기 전까지의 최저 종가(저점)까지. 1년 차트 안 하락 구간을 낙폭 순으로 정렬해 1위를 정답, 2\~4위를 오답 보기로 사용. 하락 구간은 정의상 서로 겹치지 않음 |
| 기준일·차이 계산 (`mcap_order`) | 주가·발행주식수는 생성일 직전 거래일 `raw_prices`의 종가·`listed_shares`. 기준일을 제시 자료에 표시. 차이 = (큰 값 − 작은 값) / 작은 값 |
| 오답 공시 (`jump_cause`) | 같은 종목의 급변일 전후 20거래일 안, 원인 후보 구간 밖에 접수된 공시 중 오답 가능 공시(`mart_disclosure_labels.use_type = 'distractor'`) 3건. 정정 표시(`[기재정정]` 등)와 공백을 뗀 보고서명이 같으면 하나만 쓰고 정답과 같은 보고서명은 제외. 3건 미만이면 후보 폐기 |
| 원인 공시 라벨 검수 (`jump_cause`) | 원인 공시 라벨의 검수 완료는 조건으로 두지 않고 문항 단위 검수로 대신함. `evidence.cause`에 라벨 출처(`label_model`)와 검수 여부(`label_reviewed`) 기록 |
| 제시 차트 저장 형식 | `materials`에 6-6 문항 자료 형식대로 차트 끝 날(`base_date`)과 거래일 수(`period_days`), 표시할 날(`mark_date`) 저장. `jump_cause`는 끝 날 = 급변일 뒤 20거래일째, 거래일 수 = 61(거래일 목록 처음이나 끝에 걸리면 그만큼 줄어듦) |
| 위험 유형 검수 (`risk_type`) | 사람이 검수를 마친 라벨(`mart_disclosure_labels.reviewed = TRUE`)만 정답 근거로 사용 |
| 생성 주기·상태 | 수동 실행, `question_key` 기준 upsert로 `reviewed = FALSE` 적재. 관리자 웹 문제은행(6-10)에서 검수자가 승인하면 `reviewed = TRUE`. 재생성 때 문항 내용이 같고 검수 기록(`reviewed_at`)이 있으면 검수 상태 유지(단어 문항 `word_questions.py`와 같은 규칙). 이번 생성에서 빠진 같은 유형 문항은 지우지 않고 `reviewed = FALSE`로 출제만 제외(풀이 기록 보존). 자동 검사 오류 문항은 적재하지 않고 탈락 사유 출력 |
| 재현성 | 생성 규칙 버전(`rule_version`)과 정답 근거(`evidence`)를 문항과 함께 저장해 기준이 바뀌면 재생성 대상 식별. 오답 선택과 정답 위치는 사례 키(`case_key`) + 규칙 버전으로 정한 시드로 고정해 재실행해도 같은 문항 생성 |
| 공통 틀 | 유형마다 사례 → 사실 → 정답 → 오답 → 자료 → 검사. 자료에는 정답을 정한 항목을 넣지 않고 근거 항목만 넣음. 자동 검사와 적재는 모든 유형이 같음 |
| B형(닫힌 라벨) | 선택지가 정해진 라벨 4개인 유형(`limit_event`, `profit_turn`, `rights_method`, `rights_dilution`, `reduction_type`, `split_type`, `adjust_event`). 오답은 나머지 라벨, 오답 해설은 라벨 뜻풀이. 자료 항목으로 다시 판정한 정답이 실제 값과 다르면 탈락. 정답 라벨별 최대 10문항만 적재(사례 키 + 규칙 버전 해시 순서로 고정 선택), 선택지 길이·숫자 경고는 하지 않음. 수치는 구간 라벨(경계 여유 2%p)로만 물음 |
| 구현 (`build_questions.py`) | `jump_cause`(규칙 버전 `jump-cause-1`, 입력 급변일은 `mart_price_jumps.rule_version = 'rule-v1'`)와 B형 7개 유형(규칙 버전 `<유형>-1`). `--types`로 유형 선택(생략 시 전체). `--load` 없이 실행하면 생성·검사 결과만 출력하고 `data/processed/questions_<유형>.jsonl`에 저장(DB는 읽기만), `--load`면 `learn_questions`에 적재 |
| 품질 기록 | 유형별 자동 생성 건수, 검수 통과율, 사용자 정답률, 이의 신고 건수를 `docs/experiments.md`에 기록 |
| 해설 원칙 | `jump_cause`는 "같은 시기에 나온 공시"로만 설명 |

### 6-8. 커뮤니티 (심화: F-46\~F-49)

필수 기능 구현 후 진행하는 심화 기능. 외부 커뮤니티 글은 수집하지 않고 서비스 안의 자체 커뮤니티로 운영함. 기능 정의는 기획안 2-12, 화면은 `docs/screen_spec.md` 18절(SCR-10, SCR-11, POP-05, POP-06), 테이블은 `docs/schema.sql` 6장

| 항목 | 명세 |
| --- | --- |
| 게시판 (F-46, F-47) | 전체 목록은 `status IN ('visible', 'pending', 'flagged')`인 글을 인기순(기본, `sort=popular`) 또는 최신순(`sort=latest`)으로 20개씩 커서 페이지. 인기순은 `created_at`이 조회일(KST)로부터 최근 1개월(달력 기준, 경계일 포함, 1개월 전 같은 날짜가 없으면 그 달의 마지막 날) 안인 글만 `like_count DESC, created_at DESC`. 최신순은 기간 제한 없이 `created_at DESC`. 종목별 목록은 같은 조건에 `stock_code` 필터. 종목 지정은 최신 업종표(`stock_sectors`, 종목 검색과 같은 기준)에 있는 종목코드만 허용(없으면 `404 STOCK_NOT_FOUND`). 커서는 마지막 글의 정렬 값(인기순 `좋아요 수|작성 시각|글 ID`, 최신순 `작성 시각|글 ID`)이고 응답의 `next_cursor`를 그대로 보냄(마지막 페이지면 `null`). 구현: `backend/app/community.py`. 글·댓글마다 작성자 레벨(`level`, `user_learning.level`, 학습 기록이 없으면 1)과 착용 아이템(`avatar`, 슬롯 → 아이템 ID)을 함께 응답해 닉네임 옆에 꾸민 냥이와 Lv 표시 |
| 권한 | 읽기·작성·수정·삭제·좋아요·신고 모두 커뮤니티가 열린 회원만: 수료했거나 2주 연속(`streak_2`) 또는 4주 연속(`streak_4`) 배지가 있음. 비로그인 `401 UNAUTHORIZED`, 그 밖 `403 COMMUNITY_LOCKED`. 수정·삭제는 본인 글·댓글만(`403 FORBIDDEN`). 숨긴 글은 작성자 본인 요청에만 응답하고 다른 사용자에게는 `404 POST_NOT_FOUND` |
| 작성 제한 | 사용자별 1분 1건, 하루(KST) 20건(글·댓글 합산, 초안, 수정은 세지 않음). 초과 시 `429 RATE_LIMITED`(1분 제한은 "잠시 후 다시 써 주세요", 하루 한도는 "오늘은 더 쓸 수 없어요"). 관리자 조치(`community_restrictions`)가 작성 금지면 `403 WRITE_BANNED`, 작성 횟수 제한이면 하루 한도를 그 값으로 낮춤. 제목 50자, 본문 2,000자, 댓글 500자 초과와 빈 값(앞뒤 공백 제외)은 `422` |
| 판별 구현 | 프롬프트·판별 유형·금칙어(정규식, 개인정보는 휴대전화·일반 전화·주민등록번호·계좌번호 형태)·프롬프트 버전은 `shared/community_moderation.json` 한 파일에 두고, 욕설·음란 단어 목록은 `shared/community_banned_words.txt`(한 줄에 한 단어, 영문은 단어 단위로 매칭)에 둠. 프롬프트·판별 유형·버전은 backend(`backend/app/moderation.py`, 등록·수정 판별)와 스캔 배치(`pipeline/llm/scan_community.py`)가 함께 읽고, 금칙어는 backend만 등록·수정 전에 검사. 모델은 챗봇과 같은 `LLM_CHAT_MODEL`. 등록·수정 판별은 재시도 없이 `LLM_MODERATION_TIMEOUT_SECONDS`(기본 5초)만 기다리고, LLM 호출을 DB 쓰기 전에 끝내 트랜잭션을 열어 둔 채 기다리지 않음. 숨긴 댓글은 `comment_count`에서 빠지고 수정·재판별로 상태가 바뀌면 그만큼 조정. 판별 품질은 `backend/eval/moderation_eval.py`로 측정(`docs/experiments.md`) |
| 머신러닝 1차 필터 (F-49) | 금칙어를 통과한 글·댓글에 문제 글 점수(0~1)를 매겨 LLM 판별 대상을 고름. 게시 상태는 바꾸지 않고(숨김·보류·알림은 금칙어와 LLM 판별로만), LLM 호출과 등록 대기를 줄이는 용도. 모델 입력은 글이면 제목 + 줄바꿈 + 본문, 댓글이면 본문(종목명·닉네임 제외). 모델은 글자 2~5-gram TF-IDF + LinearSVC(시그모이드 확률 보정 5겹), 기준선은 검증 세트에서 문제 글 재현율 99% 이상을 만족하는 가장 높은 점수(현재 0.132, 버전 `cf-20261217-svc-r99`). 학습은 LLM 합성 글(생성 `LLM_SYNTH_MODEL`, 정답은 서비스 판별 모델)로 `pipeline/ml/synth_community.py`·`train_community.py`, 서비스 점수 계산은 `backend/app/ml_filter.py`. 모델 파일 `ml/models/community_filter.joblib`(모델·기준선·버전, git 미포함)은 GitHub Release(태그 `ml-<버전>`)로 공유하고 backend가 처음 쓸 때 한 번 불러옴(바꾸면 backend 재시작). 기준선 아래 글 중 `COMMUNITY_ML_RANDOM_RATE`(기본 5%)는 무작위로 LLM 판별(실서비스 성능 측정용 편향 없는 표본 겸 놓친 글 보완). 모델 비교·기준선 결정 기록은 `docs/experiments.md` |
| 판별 흐름 (F-49) | ① 등록·수정 요청 → ② 금칙어 검사(제목·본문, 댓글은 본문): 욕설·개인정보 금칙어면 저장하지 않고 `422 BANNED_WORD`("부적절한 표현이 있어 올릴 수 없어요"), 작성 창은 열린 채로 남아 고쳐서 다시 올림, 작성 횟수에도 세지 않음. 홍보 금칙어면 LLM 없이 `status = 'held'`(`method = 'keyword'`, `verdict = 'spam'`, 사유 "금칙어: 걸린 문구") → ③ 금칙어가 없으면 머신러닝 점수 계산: 기준선 이상(`ml_route = 'llm'`)·기준선 아래 무작위 확인(`random`)·머신러닝 실패(`error`, 모델 파일 없음·계산 오류)는 다음 단계로, 그 밖(`skip`)은 LLM 없이 `status = 'visible'`(`method = 'ml'`, `verdict = 'ok'`, 사유 "머신러닝 점수 x < 기준선 y", `model`은 머신러닝 모델 버전, `prompt_version`은 현재 버전) 후 ⑤로 → ③-1 본문(제목 포함, 닉네임 제외)을 LLM에 전송, 응답을 JSON(`verdict`, `reason`, `mask`)으로 받음 → ④ `ok`·`advice`면 `status = 'visible'`(투자 권유는 판별 기록만 남겨 관리자 이상탐지로 모니터링), `spam`이면 `held`, `abuse`·`privacy`면 `mask`(가릴 문구 목록) 중 제목·본문에 그대로 있는 문구를 `masked_spans`에 저장하고 `flagged`(해당 문구를 가려 게시 + 관리자 알림), 가릴 문구를 하나도 찾지 못하면 `held`. `held`·`flagged`면 `hidden_reason = verdict` → ⑤ 글·댓글의 `masked_spans`(다시 판별하면 새 결과로 바꿈), `moderated_at`, `prompt_version` 갱신, `community_moderations`에 1행 기록(`trigger_type`, `method`, 모델·프롬프트 버전, 금칙어를 통과했으면 `ml_score`·`ml_threshold`·`ml_model_version`·`ml_route`) → ⑥ 응답에 게시 상태와 사유 포함. `held`·`flagged`는 응답에 `status = 'visible'`, `hidden_reason = null`로 보냄. `masked_spans`가 있으면 작성자 본인을 포함한 모든 응답에서 해당 문구를 같은 글자 수의 `*`로 바꿔 보냄(원문은 DB에 그대로) |
| 관리자 확인 (F-49) | `held`(보류): 작성자 본인의 목록·상세·내 글에는 게시된 것처럼 보이고, 다른 회원의 목록·상세에서는 빠지며(`404 POST_NOT_FOUND`), 보류 댓글은 `comment_count`에 세지 않음. `flagged`(알림): 가릴 문구를 `*`로 바꿔 모든 회원에게 게시 중이고 댓글 수에도 셈. 관리자 화면에는 원문과 가린 문구를 함께 표시. 관리자 웹 커뮤니티 관리 화면 위에 확인 대기 건수를 알리고 \[관리자 확인\] 탭에서 오래된 순으로 처리: 보류는 승인(`visible`)·숨김·숨김과 작성 금지, 알림은 문제없음(`visible`, `masked_spans`도 지워 원문대로 게시)·삭제(숨김)·삭제와 작성 금지. 숨김은 `status = 'hidden'`으로 작성자에게 "숨김 처리됨: 사유" 표시, 작성 금지는 `community_restrictions`에 `write_ban`(기간 1·3·7·30일 또는 해제할 때까지). 처리하지 않으면 그대로 남음. 처리는 모두 감사 기록에 남김. 그 사이 작성자가 고쳐 다시 판별됐거나 지운 건은 처리하지 않음 |
| 투자 권유 모니터링 (F-49) | 마지막 판별이 `advice`인 게시 중 글·댓글을 관리자 웹 \[투자 권유 판별\] 탭에 최신순으로 표시하고 계정별 건수와 선동 의심 점수·단계를 함께 보여 줌. 권유 판별 건수는 선동 의심 점수의 판별·신고 신호에 반영. 계정 조치는 \[선동 의심 사용자\] 탭에서 |
| 판별 유형 | `ok` 정상 / `advice` 투자 권유·종목 추천(매수·매도 권유, 목표가 단정, 수익 보장) / `spam` 홍보·스팸(유료 리딩방·외부 채팅방 유도, 광고) / `abuse` 욕설·비방 / `privacy` 개인정보 노출(전화번호·계좌번호·주민등록번호 등). 유형 정의와 예시 문장은 프롬프트와 함께 `shared/`에서 버전 관리 |
| LLM 실패 대응 | 시간 초과(5초)·오류·판별 유형이 아닌 응답 시 `pending`으로 게시(`method = 'keyword'`, `verdict = 'pending'`, 금칙어는 등록 전에 이미 통과), 원인은 `reason`에 "LLM 실패: 원인"으로 기록. 예: `APITimeoutError`(시간 초과), `RateLimitError`(호출 한도), `JSON이 아닌 응답`, 설정 없음. `prompt_version`을 비워 다음 DB 스캔 ①·③에서 LLM으로 다시 판별. 머신러닝 1차 필터가 실패하면(모델 파일 없음·불러오기·계산 오류) 그 글은 LLM 판별로 보내고 `ml_route = 'error'`로 기록 |
| 주기 DB 스캔 (F-48) | `pipeline/llm`의 스캔 배치(EC2 cron, 30분 간격)가 글·댓글 테이블을 스캔해 재판별 대상을 고름. 대상과 처리 순서: ① `status = 'pending'` ② `last_reported_at > moderated_at`(마지막 판별 이후 신고 접수) ③ `prompt_version IS DISTINCT FROM 현재 버전`(판별 기준 변경 시 전체 재판별, 금칙어로만 판단해 버전이 비어 있는 글 포함, 최근 글부터). 머신러닝 점수가 기준선 아래라 LLM 없이 게시한 글(`method = 'ml'`)은 현재 버전을 기록해 두므로 ②(신고) 또는 프롬프트 버전 변경 때만 대상. 1회 실행 처리 한도는 글·댓글 각각 250건(합계 500건)이고 남은 대상은 다음 실행으로 넘김. 판별하는 동안 작성자가 고치거나 지운 글·댓글(`updated_at` 변경)은 반영하지 않음(수정 때 이미 재판별). LLM 실패 건은 건너뛰고 다음 실행에서 다시 판별하며, 실패가 있으면 `pipeline_runs`에 실패로 기록. 판별 결과로 `status`·`hidden_reason`·`masked_spans`·`moderated_at`·`prompt_version`을 갱신하고 `community_moderations`에 `trigger_type = 'scan'`으로 기록. 상태 규칙은 등록·수정 판별과 같음(`advice`는 `visible`, `spam`은 `held`, `abuse`·`privacy`는 가릴 문구가 있으면 `flagged`, 없으면 `held`). 게시 중(`visible`, `pending`)인 행만 대상으로 하고 관리자 확인 대기(`held`, `flagged`)와 숨김(`hidden`)은 관리자 결정을 덮어쓰지 않도록 제외 |
| 신고 | 요청 본문 `{"post_id": 1, "reason": "advice"}` 또는 `{"comment_id": 1, ...}`(둘 중 하나만, 아니면 `422`), 사유는 `advice` / `spam` / `abuse` / `privacy` / `other`. 성공 `201 {"reported": true}`. 같은 사용자는 같은 대상을 1회만 신고(`409 ALREADY_REPORTED` "이미 신고했어요"), 본인 글·댓글 신고 불가(`409 ALREADY_REPORTED`). 읽을 수 없는 대상(없거나 다른 사용자의 숨긴 글·댓글, 숨긴 글의 댓글)은 `404 POST_NOT_FOUND`·`COMMENT_NOT_FOUND`. 신고는 `community_reports`에 기록하고 대상의 `report_count`, `last_reported_at`만 갱신하며 게시 상태는 바꾸지 않음. 다음 DB 스캔의 ② 대상이 됨. 글 상세 응답의 `reported`(글)와 댓글별 `reported`는 요청한 사용자가 신고했는지만 표시하고 신고자는 작성자에게 보이지 않음 |
| 숨김 이후 | 작성자는 "숨김 처리됨: 사유"를 보고 글을 수정할 수 있으며, 수정하면 금칙어 검사와 판별을 다시 거침(`trigger_type = 'edit'`) |
| 집계 값 | `like_count`, `comment_count`, `report_count`는 해당 행 추가·삭제와 같은 트랜잭션에서 갱신 |
| 챗봇과의 관계 | 커뮤니티 글은 `public_docs`에 임베딩하지 않음. 챗봇은 커뮤니티 글을 근거로 쓰지 않음 |
| 애널리스트 의견 탭 (F-54) | 커뮤니티 탭 상단 하위 탭 \[게시판\] \[애널리스트 의견\]. \[게시판\]은 위 게시판 기능, \[애널리스트 의견\]은 업계 분석 표시 (6-11). 사용자 글이 아니라 판별(F-49) 대상 아님 |
| 품질 기록 | 판별 정확도(기획안 2-10), 유형별 숨김 건수, DB 스캔 실행별 재판별 건수와 결과가 바뀐 건수(신고된 글 중 숨김으로 바뀐 비율 포함)를 `docs/experiments.md`에 기록. 머신러닝 1차 필터는 `ml_route`별 건수(LLM 호출 비율)와 무작위 확인(`random`) 글의 LLM 판별 결과로 실서비스 재현율·오탐률을 측정하고, 신고로 재판별된 `skip` 글 수를 놓친 글 지표로 기록. 실제 글이 쌓이면 무작위 확인 글을 평가 세트로 기존 모델과 새 모델을 같은 재현율에서 비교한 뒤 교체 |

### 6-9. 냥이 꾸미기 스토어와 코인 (F-50~F-52)

| 항목 | 명세 |
| --- | --- |
| 진입 | 프로필 화면(SCR-08)의 [냥이 꾸미기] 버튼 또는 탭 화면 헤더의 보유 코인(SCR-00-E08) → SCR-12. 코인 잔액(학습 코인 · 충전 코인)·충전 버튼은 SCR-12 위쪽에 표시. 보유 코인 합계는 모든 화면 헤더(SCR-00-E08)에도 표시하고, 레슨 결과에서 코인을 받거나 도전·오늘의 문제를 채점하면 헤더 값 갱신 (`GET /api/me/wallet`) |
| 카탈로그 | `shared/store_items.json`: 슬롯(이름·그림 순서), 아이템(ID, 슬롯, 이름, 가격, SVG 그림, 장 완료 해금 아이템이면 `unlock_chapter`), 코인 적립 규칙, 충전 상품. backend는 시작 시 `store_items`에 동기화(빠진 아이템은 판매 중지, 보유자는 유지), frontend는 같은 JSON의 그림 사용 |
| 그림 합성 | SVG 한 장에 아래부터 배경 → 냥이 전신(`mascot_full.webp`, 배경 투명 처리) → 옷 → 목 → 안경 → 모자 → 소품. 좌표계는 원본 그림 크기(1060 × 1484) |
| 코인 종류 | 학습 코인(`free`)과 충전 코인(`paid`)을 `user_wallets`에 나눠 보관. 구매 시 학습 코인부터 차감 |
| 적립 (F-51) | `award_coins(user_id, reason, ref_key)`를 서버 내부에서만 호출(레슨 완료 API 등). 사유별 금액은 카탈로그 `earn_rules`. 같은 사유·참조는 `coin_ledger` UNIQUE 키로 1회만 지급. 배지 코인은 사유 `badge`, 참조 `badge:배지 코드:받은 곳`(`lesson:레슨 번호`, `word:문항 ID`, `challenge:문항 ID`, `news:문항 ID`, `item:아이템 ID`, `rank:주 월요일`. 레슨 완료 응답의 코인 내역은 `lesson:` 참조로 찾음), 금액은 카탈로그 `badge_rewards`이며 같은 배지의 기록이 있으면 지급하지 않음(`award_badge_coins`). 클라이언트가 직접 적립하는 API 없음 |
| 구매 (F-50) | 판매 중 아이템 확인 → 보유 여부 확인 → 지갑 행 잠금(SELECT ... FOR UPDATE) → 잔액 확인 → 원장(음수) 기록·잔액 차감·보유 추가를 한 트랜잭션에서 처리. 동시 구매는 `user_items` 기본 키로 1회만 성공 |
| 장 완료 해금 아이템 | 카탈로그에 `unlock_chapter`가 있는 아이템(1장 빨간 목도리 `neck_scarf`, 2장 경제 신문 `hand_newspaper`, 3장 선글라스 `eye_sunglasses`)은 구매 불가(`403 ITEM_NOT_FOR_SALE`). 그 장의 검수 완료 레슨을 모두 끝내면 `user_items`에 무료 지급(코인 원장 기록 없음). 레슨 완료 API가 장을 끝낼 때 지급하고, `GET /api/store/items`가 완료한 장을 확인해 빠진 아이템도 지급(기능 전에 장을 끝낸 회원, 수료한 회원 포함). 이미 코인으로 산 회원은 그대로 보유 |
| 착용 | 보유한 아이템만, 아이템의 슬롯과 요청 슬롯이 같을 때만 착용. 슬롯마다 1개(`user_equipped` 기본 키), 같은 슬롯에 다른 아이템을 입히면 교체 |
| 충전 (F-52) | ① 주문 생성: 상품 ID만 받고 코인 수·금액은 서버 카탈로그 값으로 `coin_orders`에 저장(pending) ② 결제 대행사 결제창 ③ 승인: 서버에 저장된 금액으로 결제 대행사 승인 요청, 성공 시 paid로 바꾸고 충전 코인 지급. 금액이 다르면 `400 AMOUNT_MISMATCH`, 승인 실패는 failed로 닫음. 이미 paid인 주문은 다시 지급하지 않고 현재 잔액만 응답 |
| 결제 공급자 | `PaymentProvider.confirm(order_id, payment_key, amount_krw)` 인터페이스. 현재는 `MockPaymentProvider`(키가 `mock_`로 시작하면 승인)만 있고, `APP_ENV=production`에서는 모의 결제를 막음. 실제 결제 대행사 구현체는 후속 |
| 인증 | `get_current_user_id` 의존성(`app/auth.py`). 세션 쿠키로 사용자 식별(6-4). `AUTH_MODE=dev`이고 `APP_ENV`가 production이 아닐 때만 `X-Dev-User` 헤더 닉네임으로도 식별(없으면 생성, 헤더가 없으면 세션 쿠키). 화면(frontend)은 헤더를 보내지 않고 세션 쿠키만 사용, 헤더는 curl·테스트용 |
| 화면 로그인 상태 | 앱을 열 때 `GET /api/me/account`로 확인하고 확인 전에는 화면을 그리지 않음. API가 `401 UNAUTHORIZED`(세션 만료) 또는 `403 PASSWORD_CHANGE_REQUIRED`를 돌려주면 다시 조회해 체험 모드 전환 또는 계정 화면 POP-08로 이동. 새로고침 등으로 임시 비밀번호를 모르는 POP-08은 임시 비밀번호 입력란 표시 |
| 코인 용도 제한 | 꾸미기 아이템 전용. 주식·모의 계좌·현금 전환 없음, 무작위 뽑기(확률형) 아이템 없음 |

### 6-10. 관리자 웹 (F-53)

운영 관리자만 쓰는 별도 웹. 일반 회원 계정으로는 로그인할 수 없고, 서비스 화면(frontend)과 포트·컨테이너를 분리함

| 항목 | 명세 |
| --- | --- |
| 구성 | `admin/` Streamlit 앱. `docker compose --profile admin up -d admin`. 컨테이너 8501 → 호스트 `${ADMIN_BIND}:${ADMIN_PORT}`(기본 127.0.0.1:8502). 외부에 열지 않고 SSH 터널·VPN으로 접속. 컨테이너에는 DB 변수만 전달 |
| 관리자 계정 | `admin_users`(일반 회원 `users`와 분리). 관리자마다 본인 계정으로 로그인, Argon2id 해시, 10자 이상·영문+숫자. 계정 생성은 서버에서 `admin/create_admin.py`로만 (화면에 생성 기능 없음) |
| 로그인 보호 | 같은 아이디로 15분 안에 5회 실패하면 5번째 실패 시각부터 15분 잠금(가장 오래된 실패가 15분을 넘겨도 잠금 유지, 잠긴 동안의 시도는 기록하지 않음, 남은 분 안내). 마지막 성공 로그인 이전 실패는 세지 않음. 실패 기록은 감사 기록 사용(`admin_core/security.py` `lock_remaining`). 30분 동안 조작이 없으면 자동 로그아웃 |
| 감사 기록 | `admin_audit_logs`: 로그인·실패, 단어 추가·수정(변경 전후), 회원 조회·정지·임시 비밀번호 발급(사유·만료 시각), 커뮤니티 사용자 조회·조치·재판별 요청, 문항·자료 세트 검수 결과·메모 기록, 뉴스 업로드(파일 이름, 새 기사·갱신 기사 수, 기간). 임시 비밀번호 원문은 저장하지 않음 |
| 용어 사전 | 분류·출제 대상·출처별 목록과 검색, 단어 추가(같은 (용어, 분류)면 거절)·수정(기본 키 변경 불가). 출처·출제 대상(T/F)·용어 난이도(하 / 중 / 상)·최고 수준(하수 / 중수)도 수정 가능. 고수 여부(`has_challenge`)는 목록에서 보기만 하고 CSV에는 넣지 않음. 출제 대상이면 용어 난이도와 최고 수준 필수, 출제 대상이 아니면 용어 난이도는 비움. 여러 분류에 있는 용어는 출제 대상 여부와 용어 난이도가 모든 분류에서 같아야 저장되므로, 함께 바꿀 때는 원본 CSV에서 수정. 그 밖의 검증 규칙은 `load_raw.py glossary`와 같음. `shared/glossary_terms.csv` 형식으로 CSV 내려받기. 원본 CSV로 다시 적재하면 덮어쓰므로 웹 수정 내용은 CSV에도 반영 |
| 뉴스 업로드 | 빅카인즈에서 검색어 `코스피`로 내려받은 엑셀(.xlsx, 파일당 50MB 이하, 여러 개 가능)을 올리면 확인 단계 없이 검사 후 `raw_news`에 적재. 행을 만드는 규칙은 `load_raw.py news`와 같음(`admin/admin_core/news.py`, 두 결과를 비교하는 테스트 `tests/test_admin_news.py`). 필수 칼럼이 없거나 뉴스 식별자(숫자 8자리.17자리)·일자가 잘못된 행이 하나라도 있으면 파일 전체를 거절하고 사유 표시. 파일마다 한 트랜잭션으로 저장하고 식별자 기준 upsert라 기간이 겹쳐도 중복 없음. 20,000건 이상이면 다운로드 한도로 기사가 빠졌을 수 있다고 안내. 수집 기사 수·마지막 기사 날짜·마지막 적재 시각과 최근 업로드 20건(감사 기록 `news_upload`) 표시. 원본 파일은 서버에 보관하지 않음 |
| 회원 계정 | 닉네임 검색, 상태·완료 레슨·커뮤니티 글 수 조회, 정지·해제(사유 필수), 임시 비밀번호 발급(본인 확인 체크·사유 필수, 원문은 화면에 1회만 표시, 24시간 유효, 6-4 비밀번호 분실 흐름) |
| 커뮤니티: 선동 의심 점수 | 최근 7·30일 활동 사용자별 신호 5개(0~1)의 가중합: 종목 집중 0.28(종목 지정 글 중 최다 종목 비율), 반복·도배 0.22(같은 종목 하루 최다 글 수, 본인 글끼리 글자 3개 단위 유사도), 판별·신고 0.28(투자 권유·홍보 판정 비율, 신고한 서로 다른 사용자 수), 주가 시점 0.17(글 작성 후 3거래일 수익률이 직전 60거래일 평균+2표준편차를 넘은 비율, 인과 아님), 해금 후 학습 중단 0.05(커뮤니티가 열린 날(수료일·2주 연속 배지일 중 이른 날) 다음 날부터 레슨 완료·도전 풀이·단어 복습을 한 날이 없는데 커뮤니티 글·댓글 5건 이상이면 1.0. 커뮤니티는 2주 연속 배지·수료로만 열려 가입일·누적 학습량은 보지 않음. 학습하지 않는 정상 사용자와 겹쳐 보조 근거로만 씀). 협조 묶음에 속하면 +0.15. 강한 신호(0.5 이상)가 1개 이하면 상한 0.4. 본인 글·댓글 중 같은 문구(유사도 0.8 이상, 공백 제외 20자 이상)가 3개 이상이면 최소 0.4(도배 하한, 종목 없는 도배 대비), 5개 이상이면 도배 계정으로 관리자 화면 상단에 알림과 목록 표시(자동 조치 없음). 높음 0.6 이상 / 주의 0.4 이상. 사유 문장과 신호별 근거 값 표시 |
| 커뮤니티: 협조 의심 묶음 | 계정 쌍별로 글 등록 후 10분 안 좋아요(빠른 좋아요), 같은 종목 30분 안 동시 작성, 같은 문구 복사를 집계. 서로 빠른 좋아요(양방향 각 1회 이상)는 합계 6회 이상(동시 작성이나 같은 문구가 함께 있으면 3회 이상), 한쪽 빠른 좋아요 4회 이상, 동시 작성 2회 이상, 같은 문구 묶음 1회 이상인 쌍을 이어 붙여 묶음으로 표시. 같은 문구 묶음 = 72시간 안에 이어지는 유사도 0.8 이상 글(공백 제외 20자 이상) 중 서로 다른 계정이 3개 이상이고 같은 종목을 지정한 글이 절반 이상인 묶음. 수집한 뉴스와 겹치는 부분은 빼고 비교하고, 기사를 퍼 온 글이 절반 이상이면 "뉴스 기사 포함"으로 표시 |
| 커뮤니티: 조치 | 점수로 자동 조치하지 않음. 관리자가 경고·작성 횟수 제한(하루 N개)·작성 금지를 기간·사유와 함께 저장(`community_restrictions`), 해제 가능. 재판별 요청은 `last_reported_at`을 갱신해 주기 DB 스캔(6-8)이 먼저 다시 판별하게 함. 글 숨김은 \[관리자 확인\] 탭의 처리로만 |
| 계산 위치 | `admin/admin_core/signals.py` (DB 없이 계산하는 순수 함수, 가상 시나리오 테스트 `tests/test_admin_signals.py`). 화면 진입 시 계산하고 2분 동안 결과 재사용 |
| 사용자 통계: 활동 사용자 | `user_activity_days` 기준. 기간 7·30·90일의 날짜별 DAU, WAU(그날 포함 최근 7일), MAU(최근 30일), 고착도(DAU/MAU), 신규 가입자 수. 날짜는 한국 시간 |
| 사용자 통계: 이용 기간·잔존율 | 회원별 첫 활동일~마지막 활동일(이용 기간), 활동 일수, 미접속 일수. 이탈 = 가입 14일 이상이고 14일 넘게 활동 없음. 이용 기간 구간(1일 / 2~7일 / 8~30일 / 31~90일 / 91일 이상)별 회원 수(이탈·유지 구분), 이탈률, 이탈 회원 이용 기간 중앙값. 가입 주별 0~7주차 잔존율(그 주에 하루라도 활동한 비율) |
| 사용자 통계: 이탈 분석 | 이탈 회원의 이탈 직전 행동(복수 해당): 완료 레슨 없음, 이용 기간 3일 이하, 마지막 레슨 시작 후 미완료, 단어 테스트 정답률 50% 미만(10문제 이상), 다시 나올 단어 10개 이상, 수료 후 이탈. 멈춘 지점 = 마지막으로 완료한 레슨. 원인 단정이 아닌 참고 지표 |
| 사용자 통계: 탈퇴 사유 설문 | `withdrawal_surveys` 사유별 응답 수·비율, 이용 기간 구간별 사유, 직접 쓴 의견(텍스트로만 표시) |
| 매출 | `coin_orders` 결제 완료(`paid`) 주문 기준. 기간 7·30·90·365일의 매출, 결제 건수, 결제 회원, ARPPU(결제 회원당 매출), 결제 회원 비율(기간 결제 회원 / 전체 회원), 가입 후 첫 결제까지 일수 중앙값, 일별·월별·상품별 매출. 모의 결제(`provider = mock`)는 기본 제외. 환불은 아직 없음. 현재 `coin_orders`는 회원 삭제 시 함께 삭제(ON DELETE CASCADE)되어 탈퇴 회원 매출이 빠짐 |
| 버그 제보 | [앱 버그] [문항 신고] 두 종류를 한 화면에서 전환. 목록(상태 필터), 상세, 상태(new / in_progress / resolved / wontfix)·담당 관리자·관리자 메모 저장(감사 기록 `bug_report_update`·`question_report_update`, 해결·처리 안 함으로 바꾸면 `resolved_at` 기록). 두 종류의 새 제보(`new`) 합계를 사이드바 메뉴 이름에, 종류별 수를 홈과 로그인 직후 알림에 표시 |
| 문항 신고 | `question_reports`(문항 카드 "문제가 이상해요")를 문항 원문·보기·정답·해설·출처·출제 여부와 함께 표시, 같은 문항에 들어온 신고 수 표시. [출제 중지]는 `learn_questions.paused = TRUE`(사유 필수, 감사 기록 `question_pause`)로 바꿔 재개 전까지 레슨·도전·다시 나올 문제에서 제외. 검수 여부(`reviewed`)와 별개라 문항 재적재가 바꾸지 않음. 출제 상태는 중지 / 출제 중 / 출제 안 함(도전 문항은 검수 완료가 아님, 단어 문항은 검수 결과가 수정 필요·폐기)으로 표시. 문항 내용은 원본 문항 데이터에서 고친 뒤 [출제 재개](`paused = FALSE`만 바꿔 중지 전 상태로 되돌림, 검수 기록은 그대로, 감사 기록 `question_resume`). 출제 안 함에 해당하는 문항은 재개해도 출제되지 않음 |
| 문제은행 | 작성자(AI 모델 / `admin:` / `template:`)·작성 방식·출처와 관계없이 `learn_questions` 전체 조회. 종류(단어 / 자료 세트 / 실데이터)별 검수 결과 문항 수, 필터(종류, 챕터, 작성 방식, 작성자, 출제 상태, 검수 결과, 검색어), 검수 결과(`review_result`: 통과 `pass` / 수정 필요 `revise` / 폐기 `discard`)와 검수 메모(`review_note`, 1칸, 덮어씀) 기록. 표에서 여러 문항을 골라 결과만 한 번에, 고른 문항 1개는 결과와 메모를 함께 저장. 검수 완료 여부(`reviewed`)는 통과일 때만 TRUE(도전 문항의 출제 조건, 단어 문항은 수정 필요·폐기만 출제 제외), `reviewed_by`(관리자 아이디)·`reviewed_at`을 함께 기록(감사 기록 `question_review`·`set_review`, 상세에 결과·메모). 통과가 아니어도 `reviewed_at`을 기록해 원본 재적재(내용이 같으면 DB 검수 기록 유지)가 되돌리지 않음. 재적재로 내용이 바뀌거나 원본에서 빠지면 결과는 NULL(다시 검수), 메모는 유지. 원본에서 빠진 단어 문항은 출제 중지(`paused = TRUE`). 결과가 NULL이면 `reviewed`로 통과(원본) / 미검수 표시. 자료 세트도 같은 방식(`learn_challenge_sets`), 출제 중지·재개(문항 신고와 같음). 고른 문항은 회원 앱 문항 컴포넌트를 그대로 쓴 미리보기(`frontend/src/preview`, `npm run build:preview` → `admin/question_preview`, Streamlit 커스텀 컴포넌트)로 표시하고 화면 안에서 채점(풀이 기록 없음), 옆에 정답·AI 검수 결과(단어 문항 원본의 `review_notes`: 출제 의도·변별력·풀이 소감·작성 모델, `evidence`에서 분리해 표시)·정답 근거·자동 검사 결과·검수 기록. AI 검수 결과와 정답 근거는 기본값으로 접어 둠 |
| 홈: 데이터 갱신 상태 | 앱 데이터 기준일(KRX 시세 마지막 거래일)과 `pipeline_runs`의 단계별 마지막 실행·마지막 성공·오류. 상태는 정상 / 실행 중 / 최근 실행 실패 / 갱신 지연(daily 36시간, weekly 8일 넘게 성공 없음) / 수동 실행(local). 지연·실패 단계는 경고 표시 |
| 통계 계산 위치 | `admin/admin_core/analytics.py` (순수 함수, 테스트 `tests/test_admin_analytics.py`). 화면에서 5분 동안 결과 재사용 |

### 6-11. 애널리스트 의견 (심화: F-54)

필수 기능 구현 후 진행하는 심화 기능. 증권사 리포트의 투자의견을 종목은 5단계, 업계는 3단계로 바꿔 표시하고, 업계 분석은 LLM 요약본을 함께 표시. 화면은 `docs/screen_spec.md` 20절(POP-10)과 18절(SCR-10 \[애널리스트 의견\] 하위 탭), 출처·수집 규칙은 `docs/data_spec.md` 3-6

| 항목 | 명세 |
| --- | --- |
| 종목별 의견 | 대상은 관심 종목(F-02)만. 프로필 화면 관심 종목 목록(SCR-08-E07)의 종목 행을 누르면(\[대장주 비교\] 버튼 제외) POP-10. 종목명·기준일, 의견 분포 막대그래프, 증권사별 최신 의견(증권사명, 5단계 의견, 발표일), 안내 문구와 출처 표시 |
| 의견 분포 막대그래프 | 가로축은 매우부정·부정·중립·긍정·매우긍정 5칸 고정 순서, 막대 값은 그 단계 의견을 낸 증권사 수(표시 기간 규칙을 적용한 증권사별 최신 의견 기준). 0인 단계도 칸을 표시 |
| 업계 분석 | 커뮤니티 탭(SCR-10)의 \[애널리스트 의견\] 하위 탭. 이용 조건은 커뮤니티와 같음(수료 또는 2주 연속 배지). 맨 위에 LLM 요약본, 그 아래 업종별 카드. 업종별로 증권사별 최신 의견(증권사명, 비중확대/중립/비중축소, 발표일)과 의견 수 요약 표시. 업종명은 미래에셋증권 리포트의 업종명 그대로 사용. 비중확대 업종을 위에 표시하고 같은 의견끼리는 발표일 최신순 |
| 의견 단계 | 원문 표현을 표시 단계로 바꿔 표시 (매핑은 `docs/data_spec.md` 3-6). 종목: 매우부정 / 부정 / 중립 / 긍정 / 매우긍정 5단계(저장 열 `opinion`은 바이 / 홀드 / 셀 그대로 두고 5단계는 의견 원문 `opinion_raw`로 조회 때 계산), 업계: 비중확대 / 중립 / 비중축소. 매핑에 없는 표현과 Not Rated는 수집하지 않음 |
| 최신 의견 | 증권사별로 발표일이 가장 늦은 의견 1개만 표시하고 의견 수 요약도 이 기준으로 계산 |
| 업계 분석 요약본 (LLM) | 매일 배치(`summarize_analyst`, 6-1)로 하루 1개 생성해 `mart_analyst_summaries`에 저장하고 API는 저장된 요약본만 읽음. 모든 사용자에게 같은 저장본을 보여 주고 조회 때 LLM을 다시 부르지 않음. 입력은 업종별 카드와 같은 기준(최근 1개월 안의 업종별 증권사별 최신 의견)의 업종명·증권사명·의견·발표일·리포트 제목(PDF 미수집). 최근 1개월 안에 의견이 없는 업종은 요약본에 넣지 않음. 구성은 전체 흐름 1문장과 같은 의견 업종 묶음마다 1문장. 묶음은 증권사별 의견 조합이 같은 업종끼리 코드에서 미리 나누고(비중확대가 있는 묶음 먼저, 그다음 중립, 비중축소), 묶음 문장에는 그 묶음의 업종명을 모두 넣음(예: "미래에셋증권은 반도체, 통신장비, 방산을 비중확대로 봤어요"). 넣을 업종이 없으면 LLM을 부르지 않고 요약본을 만들지 않음. 같은 날 다시 실행하면 그날 요약본을 덮어씀. 모델은 `LLM_CHAT_MODEL`, 프롬프트 버전 `analyst-v3` |
| 한 줄 요약 (LLM) | 같은 배치에서 요약본과 함께 1문장(60자 이하, 초안)을 생성해 `mart_analyst_summaries.headline`에 저장. 입력은 요약본과 같음. 전체 흐름을 한 문장으로 전하고 업종명은 비중확대 쪽 대표 업종 위주로 넣음(예: "미래에셋증권은 반도체·방산 등을 비중확대로 봤어요"). 문장 규칙은 요약본과 같음. 커뮤니티 \[게시판\] \[전체\] 맨 위 카드(SCR-10-E11)에 표시하고 누르면 \[애널리스트 의견\] 하위 탭으로 이동 |
| 요약본 문장 규칙 | 증권사 의견을 옮겨 전하는 문장만 허용(예: "미래에셋증권은 반도체를 비중확대로 봤어요"). 매수·매도 권유, 목표주가, 주가·업황 전망 단정, 입력에 없는 업종·증권사·사실 금지. 생성 결과에 권유 표현이 있거나, 묶음 문장에 그 묶음의 업종명이 빠졌거나, 묶음 수가 맞지 않으면 저장하지 않음 |
| 요약본 생성 실패 | LLM 오류나 문장 규칙 위반이면 저장하지 않고 직전 요약본을 그 생성일과 함께 표시. 요약본이 하나도 없으면 요약 영역을 숨기고 카드만 표시. 한 줄 요약만 규칙 위반·60자 초과면 요약본은 저장하고 `headline`은 NULL로 저장, 화면은 한 줄 요약 카드를 숨김 |
| 표시 기간 | 발표일이 기준일(조회일)로부터 표시 기간 안인 의견만 표시. 업계 분석은 최근 1개월(달력 기준, 관심 산업이 빨리 바뀜), 종목별 의견은 최근 1주일(7일). 경계일 포함(업계 분석: 발표일 >= 조회일 - 1개월, 종목별 의견: 발표일 >= 조회일 - 7일). 1개월 전 같은 날짜가 없으면 그 달의 마지막 날로 맞춤(예: 조회일 2026-03-31 → 2026-02-28). 증권사별 최신 의견이 표시 기간보다 오래된 증권사는 목록과 의견 수 요약에서 제외. 종목별 의견은 1주일 안의 의견이 하나도 없으면 기간과 관계없이 그 종목의 가장 최신 의견 1건만 표시(막대그래프도 그 1건 기준)하고 "최근 1주일 의견이 없어 가장 최근 의견을 보여 줘요" 안내. 표시 기간 밖 의견은 DB에서 지우지 않고 표시만 제외 |
| 표시하지 않는 항목 | 목표주가 |
| 투자 권유 차단과의 관계 | 증권사(제3자) 의견을 출처와 함께 보여 주는 것이라 POP-10과 SCR-10 \[애널리스트 의견\] 탭에 한해 F-18·F-49의 예외. LLM 요약본도 증권사 의견을 옮겨 전하는 범위에서만 예외(요약본 문장 규칙). 챗봇(F-18)은 지금처럼 매매 권유 질문에 의견을 답하지 않고, 커뮤니티 사용자 글·댓글의 종목 추천은 게시하되 관리자가 모니터링(F-49). 두 화면 모두 "증권사 의견이며 투자 권유가 아니에요" 안내 고정 |
| 빈 상태 | 수집된 의견이 없으면 "아직 수집된 의견이 없어요" |
| 저장 구조·API | 저장 구조는 7-2 `raw_analyst_opinions`, `mart_analyst_summaries`. API는 `GET /api/analyst/sectors`, `GET /api/analyst/stocks/{code}` (8-3, `backend/app/analyst.py`) |

### 6-12. 업종 관심도 (심화: F-55)

필수 기능 구현 후 진행하는 심화 기능. 업종별로 시장 규모 변화, 뉴스, 애널리스트 리포트가 얼마나 몰리는지를 숫자로 보여 줌. 화면은 후속 (커뮤니티 화면 담당)

| 항목 | 명세 |
| --- | --- |
| 위치 | 커뮤니티 탭(SCR-10) \[게시판\]·\[애널리스트 의견\] 옆 \[관심도\] 하위 탭 (화면은 후속). API는 로그인 사용자면 호출 가능 |
| 업종 | 종목→업종 대응표(`stock_sectors`) 최신 기준일의 KRICS 중분류 24개. 시장(코스피·코스닥) 구분 없이 업종명 단위로 합침 |
| 시가총액 변화율 | 시세(`raw_prices`, `krx`) 최신 거래일과 1개월·3개월 전(달력 기준, 그 날짜 이전 가장 가까운 거래일)의 업종 시가총액 비교. 두 날짜 모두 시가총액이 있는 종목만 합산(신규 상장 종목 제외). 비교할 시세가 없으면 표시하지 않음 |
| 최근 뉴스 수 | 수집 뉴스(`raw_news`) 최신 날짜부터 1개월 안의 기사 중 기관명(`orgs`)에 그 업종 종목명이 정확히 나온 기사 수. 한 기사에 같은 업종 종목이 여러 개여도 1건. 중복·예외로 표시된 기사(`excluded` 값 있음) 제외. 수집 검색어가 `코스피`라 코스닥 업종은 적게 잡힘 |
| 애널리스트 글 수 | 발표일이 조회일(KST)로부터 최근 1개월 안인 리포트 수(6-11 업계 분석과 같은 기간). 종목 리포트는 종목코드의 업종, 업종 리포트는 아래 대응표의 KRICS 중분류(여러 업종이면 각 1건). 대응표에 없는 업종명(해외 산업 등)은 세지 않음 |
| KRICS 업종 대응표 | 증권사 업종명 → KRICS 중분류. 업종마다 대표 종목들이 `stock_sectors`에서 속한 중분류로 정함 (`backend/app/interest.py`의 `ANALYST_SECTOR_MAP`) |
| 정렬 | 업종 시가총액 큰 순 |
| 기준 시점 표시 | 시가총액 기준 거래일, 뉴스 기간, 애널리스트 기간을 함께 응답해 화면에 표시 |
| 빈 상태 | 업종 대응표나 시세가 없으면 빈 목록 |
| 저장 구조·API | 새 테이블 없음 (조회 때 집계). API는 `GET /api/community/interest` (8-3, `backend/app/interest.py`) |

KRICS 업종 대응표 (KRICS 기준일 2026-12-02)

| 증권사 업종명 | KRICS 중분류 | 대표 종목 |
| --- | --- | --- |
| 방산 | 자본재 | 한화에어로스페이스, 한국항공우주, 현대로템 |
| 반도체 | 반도체 및 디스플레이 | 삼성전자, SK하이닉스, DB하이텍, 한미반도체 |
| 항공업 | 모빌리티 서비스 | 대한항공, 제주항공, 진에어 |
| 화장품 | 필수소비재 | 아모레퍼시픽, LG생활건강, 코스맥스, 에이피알 |
| 기초소재 | 소재, 기초 화학 | POSCO홀딩스, 고려아연, 현대제철 / LG화학, 롯데케미칼 |
| 전기전자 | IT 하드웨어 | 삼성전기, LG이노텍 |
| 통신장비 | IT 하드웨어 | 케이엠더블유, 쏠리드, RFHIC, 에이스테크 |
| 의료기기/디지털헬스 | 헬스케어 제품 및 서비스 | 클래시스, 덴티움, 루닛, 뷰노, 레이 |
| 자동차/모빌리티 | 자동차 및 부품 | 현대차, 기아, 현대모비스, HL만도 |
| 한국 태양광 | 에너지 | 한화솔루션, HD현대에너지솔루션 |
| AI인프라 | 배터리 및 전기 장비 | HD현대일렉트릭, LS ELECTRIC, 효성중공업, 산일전기 |

### 6-13. 오늘의 뉴스와 업종 개인화 (F-57, F-58)

홈 탭(SCR-14) 맨 위에 그날 시황 카드를 두고, 카드를 누르면 팝업에서 심화 내용을 보여 주고 버튼으로 오늘의 문제 풀이 화면에 들어감. 업종 1개 선택으로 시작해 챗봇·커뮤니티 활동으로 업종 관심 신호를 쌓아 업종별 카드를 함께 보여 줌

| 항목 | 명세 |
| --- | --- |
| 생성 방식 | 매일 배치(`build_news_briefs`)가 LLM 웹 검색으로 카드 내용을 작성. 헤드라인(1줄, 60자 이하), 요약(3줄 이하), 줄글 심화 내용은 LLM이 새로 쓴 문장. 검색 결과 출처(제목, URL, 발행처, 일자)는 `news_briefs.sources`에 보관하고 상세 팝업(POP-13-E05)에 링크 목록으로 표시. 웹 검색은 OpenAI Responses API의 `web_search` 도구, 모델은 `.env`의 `LLM_NEWS_MODEL`(없으면 `LLM_CHAT_MODEL`)이며 오늘의 문제 초안도 같은 모델(웹 검색 없음). 매일 08:00 KST에 실행(`run_all.py --schedule news`, 실행 기록 `pipeline_runs.schedule = 'news'`)해 장 시작 전에 카드를 준비. 오늘의 문제는 카드 문장에 나온 사전 용어로만 만들 수 있어 카드 작성 요청에 출제 대상 용어 목록을 참고용으로 붙임. 사실에 맞고 자연스러운 곳에만 최대 4개, 용어를 넣으려고 문장을 늘리지 않고, 맞는 용어가 없으면 쓰지 않음 |
| 일반 시황 카드 | 하루 1개(`news_briefs.kind = 'market'`). 국내 주식시장 전반의 그날 시황 |
| 업종별 카드 | 그날 생성 대상 업종마다 1개(`kind = 'sector'`). 대상 = 로그인 사용자의 선택 업종(`user_sector_prefs`)과 개인화 업종(아래)의 합집합. 아무도 고르지 않은 업종은 만들지 않음 |
| 생성 검사 | 형식(JSON 항목, 헤드라인 길이, 요약 3줄 이하), 매수·매도 권유·미래 단정 표현 금지(F-18과 같은 기준). 실패하면 1회 다시 생성하고, 그래도 실패하면 그 카드는 만들지 않음 |
| 오늘의 문제 생성 | 카드마다(일반 시황·업종) 요약·심화 내용에 나온 출제 대상 용어(`glossary.quiz_target`)를 용어 난이도 낮은 순으로 골라 하수 2개 + 중수 1개 초안을 LLM이 작성. 중수에 쓸 용어(최고 수준 중수 이상)가 없으면 하수 3개. 형식은 단어 문항과 같음(하수 `meaning`·`blank`, 중수 `result`, `docs/quiz/quiz.md`). 지문은 카드 문장으로 만든 예문 |
| 자동 검사·적재 | `pipeline/process/word_questions.py`의 검사 규칙을 문항 1개 단위로 적용(형식, 정답 노출, 선택지, 비율·가격 문항 규칙, 문체). 오류가 있으면 그 문항만 1회 다시 생성하고, 그래도 오류면 버림. 경고는 `auto_check`에 기록. 통과한 문항을 `learn_questions`에 `purpose = 'news'`, 문항 키 `N<카드 날짜 YYYYMMDD>-<카드 ID>-<번호>`, 챕터는 용어 분류의 챕터로 적재하고 `news_brief_questions`로 카드에 연결. 사람 검수 없이 출제(`reviewed`는 FALSE 유지), 관리자 출제 중지(`paused`)와 문항 신고(F-53)는 단어 문항과 같음. 통과 문항이 없으면 카드만 표시 |
| 카드 날짜 | 배치 실행일(KST)이 `brief_date`. 화면은 `brief_date`가 오늘 이하인 가장 최근 카드를 보여 주고 카드 날짜를 함께 표시. 같은 날 다시 실행하면 카드를 덮어쓰고, 이미 풀이 기록이 있는 문항은 지우지 않음 |
| 화면 흐름 | 카드를 누르면 상세 팝업(POP-13: 헤드라인, 요약, 심화 내용, \[오늘의 문제 풀기\]) → 풀이 화면(SCR-13: 레슨 테스트처럼 한 문제씩 풀고 결과 표시). 풀이 화면에서는 하단 탭과 플로팅 챗봇 버튼을 숨김 |
| 오늘의 문제 풀이 | 문항마다 서버 채점, 정답·해설은 제출 후에만 응답. 로그인 사용자는 `user_news_answers`에 문항별 첫 제출만 기록하고 다시 제출하면 채점 결과만 응답. 비로그인은 체험 세션(`sessions.data.news`)에 문항별 첫 결과를 보관하고, 로그인·가입하면 계정의 `user_news_answers`로 옮김(계정에 같은 문항 기록이 있으면 계정 기록 유지, 옮긴 답안은 보상 없음). 단어장·레슨 진도·주간 목표에는 반영하지 않음 |
| 보상 | 로그인 사용자가 홈 탭에 보이는 두 카드(일반 시황, 개인화 업종)의 출제 중인 문항을 모두 푼 순간 경험치 10(`app/xp.py` `XP_NEWS`)과 학습 코인 10(카탈로그 `earn_rules.news_quiz`, 사유 `news_quiz`, 참조 `news:카드 날짜`). 맞힌 수와 관계없이 같은 양. 카드가 없거나 문항이 없는 카드(생성 실패, 모두 출제 중지)는 푼 것으로 처리. 지난 카드의 문항은 보상 대상이 아님. 카드 날짜마다 1회, `coin_ledger` UNIQUE 키로 중복 방지. 답안을 제출할 때만 판단하므로 제출 없이 조건이 채워지면(업종 변경, 로그인 때 답안 이관) 지급하지 않음. 비로그인은 보상 없음 |
| 업종 선택 (cold start) | 업종 목록은 `stock_sectors` 최신 기준일의 KRICS 중분류. 가입 직후 1개 선택 필수, 선택 전 기존 회원은 다음 로그인 때 1번 표시. 선택하면 `user_sector_prefs`에 저장하고 프로필 화면에서 변경. 선택 전이면 계정 API가 `sector_required = true`를 응답하고 화면이 선택 창을 띄움 |
| 신호 적립 (챗봇) | 답변 출처 문서(`public_docs`)의 `corp_code` → 종목코드(`raw_corp_codes`) → 업종(`stock_sectors` 최신 기준일). 학습 자료처럼 종목이 없는 출처는 적립하지 않음. 답변 1개에서 같은 업종은 1건, 참조 키는 답변 식별자 |
| 신호 적립 (커뮤니티) | 글 등록 때 지정한 종목의 업종 1건(참조 키 글 ID). 종목을 지정하지 않았거나 업종이 없는 종목(KRICS 미포함)이면 적립하지 않음. 수정·삭제는 신호를 바꾸지 않음 |
| 개인화 업종 | 최근 30일(KST 기준, 오늘 포함) 신호 수가 가장 많은 업종. 같으면 마지막 신호가 최근인 업종. 신호가 없으면 선택한 업종. 배치가 생성 대상 업종을 정할 때와 화면이 카드를 고를 때 같은 규칙을 씀. 그날 그 업종 카드가 없으면(당일 업종 변경, 생성 실패) 개인화 카드 미표시 |
| 이용 조건 | 일반 시황 카드·팝업·오늘의 문제는 비로그인 포함 전체. 업종별 카드·업종 선택·보상은 로그인 사용자 |
| 회원탈퇴 | `user_news_answers`, `user_sector_prefs`, `user_sector_signals`는 `user_id` 외래 키 `ON DELETE CASCADE`로 함께 삭제 |

## 7. 데이터 명세

데이터는 raw, mart, 학습 콘텐츠, 사용자·세션, 커뮤니티, 관리자, 파이프라인 운영, VectorDB로 나눠 저장함. 컬럼 정의의 기준은 `docs/schema.sql`이며, 아래 표는 요약임

### 7-1. 수집 대상

| 데이터 | 출처 | 방식 | 용도 | 주기 | 환경변수 |
| --- | --- | --- | --- | --- | --- |
| 재무제표 | DART OpenAPI | API | 업종 대장주 재무비율(부채비율·영업이익률·매출 성장률), 영업이익 흐름 문항 | 주 (보고서는 분기 단위) | `DART_API_KEY_1` |
| 공시 목록·원문 | DART OpenAPI | API | 규칙 라벨, 원인 공시·공시 해석 문항, RAG | 일 | `DART_API_KEY_1`, `DART_API_KEY_2` |
| 일별 주가·시가총액 (최근 5년, 일 갱신) | 공공데이터포털 금융위원회\_주식시세정보 (2020-01-02부터, 수정주가 아님) | API | 화면 차트, 업종 대장주 수익률, 급변일 탐지, 1장 문항(상한가·하한가), 모의 계좌 수익률 (분할·병합 보정 후 사용) | 일 | `DATA_GO_KR_API_KEY` |
| 과거 수정주가 (2015년부터) | pykrx `get_market_ohlcv` (`adjusted=True`) | 라이브러리 | 2020년 이전 과거 사례 문항 차트, 금융위 API 분할·병합 보정 검증 | 수시 | - |
| KOSPI·KOSDAQ 지수 | 공공데이터포털 금융위원회\_지수시세정보 (2020-01-02부터), 2015 ~ 2019년은 pykrx `get_index_ohlcv` (`1001`, `2001`) | API | 급변일 시장 전체 제외 기준 | 일 | `DATA_GO_KR_API_KEY` |
| KOSPI 투자지표 (보류) | pykrx `get_index_fundamental` (`1001`, PER·PBR·배당수익률, 2015년부터) | 라이브러리 | 2장 투자지표 단어 카드 예시 (사용하는 코드 없음) | 보류 (수동 실행만) | `KRX_ID`, `KRX_PW` |
| 상장폐지 목록·사유 | FinanceDataReader `KRX-DELISTING` | 라이브러리 | 과거 수정주가 수집 대상(상장폐지 종목), `corp_master` 폐지일(미구현) | 수시 | - |
| 관리종목 (현재 지정) | KRX KIND 투자유의사항 | POST 조회·엑셀 | 실데이터 문항 출제 대상 제외 | 수동 (스냅샷) | - |
| 관리종목 지정 공시 이력 | KRX KIND 공시 상세검색 (공시명 "관리종목지정") | POST 조회, 사유가 제목에 없으면 본문에서 추출 | 3장 관리종목 단어 카드 예시 (지정 사유) | 수시 | - |
| 투자주의환기종목 (현재 지정) | KRX KIND | POST 조회·엑셀 | 3장 레슨 예시 | 미수집 | - |
| 매매거래정지 (현재 정지) | KRX KIND | POST 조회·엑셀 | 문항 사례 제외 (거래정지 직후 첫 거래일 제외는 시세의 거래량 0으로 판단) | 미수집 | - |
| 투자주의·경고·위험 이력 | KRX KIND | 기간 조회 (1회 3년 이내) | 3장 레슨 예시 | 미수집 | - |
| 실질심사법인, 횡령 등 | KRX KIND | 기간 조회 | 3장 레슨 예시 | 미수집 | - |
| 상장 규정 변경 이력 | 한국거래소 규정·보도자료 | 수작업 정리 | 3장 레슨의 관리종목·상장폐지 기준 (시점별 기준값) | 수시 | - |
| 기업 기본정보 | 공공데이터포털 금융위원회\_기업기본정보 | API | `corp_master` 회사 정보(미구현). 업종 대장주 선정에는 쓰지 않음 | 주 | `DATA_GO_KR_API_KEY` |
| 업종 분류 (KRICS 중분류) | 한국거래소 정보데이터시스템 | 중분류별 .xls 수동 다운로드 | 종목→업종 대응표(`stock_sectors`), 업종 대장주·트렌드(F-33), 업종 선택(F-58), 업종 관심도(F-55) | 수시 | - |
| 공시 접수 시각 | KRX KIND 공시 상세검색 | POST 조회 (원인 후보 구간만) | 원인 공시 문항(`jump_cause`)의 장 마감 전후 판단 | 수동 | - |
| 네이버 검색량 | 네이버 데이터랩 (NAVER API HUB) | API | 용어 난이도 초안 (`docs/quiz/term_difficulty.md`) | 수동 | `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` |
| 금융위원회 보도자료 | 금융위원회 홈페이지 보도자료 게시판 | 크롤링 | RAG: 제도·규정 변경 | 일 | - |
| 금융감독원 보도자료 | 금융감독원 보도자료 API | API | RAG: 투자 유의·불공정거래 | 일 | `FSS_API_KEY` |
| 금융감독원 소비자경보 | 금융감독원 홈페이지 (주식·투자상품 관련만) | 크롤링 | RAG: 투자 유의 | 일 | - |
| 한국거래소 보도자료 | 한국거래소 홈페이지 | 크롤링 (일회용 코드 발급 후 조회) | RAG: 상장 규정 | 수동 (국내 IP) | - |
| 정부·정책 보도자료 (선택) | 정책브리핑: 재정경제부, 공정거래위원회 | 크롤링 (본문은 첨부 PDF) | RAG: 경제정책·세제, 기업 제재 | 일 | - |
| 국고채 금리 (선택) | 한국은행 ECOS | API | 2장 금리 단어 카드 예시 | 일 | `ECOS_API_KEY` |
| 뉴스 | 빅카인즈 | 회원 로그인 후 검색 결과 엑셀 다운로드 (1회 20,000건 한도). 2023-11-27 ~ 2026-12-23 20개 파일 수집 완료 | 용어 추출 (레슨 단어 선정) | 수시 (관리자 웹 업로드) | - |
| 학습 콘텐츠 (단어 카드·단어 문제) | 팀 작성 + LLM 초안 | 사람 검수 후 등록 | 레슨·단어 테스트(F-34, F-37), 단어장(F-43), RAG 학습 자료 | 수시 | - |
| 실데이터 문항 | 파이프라인 자동 생성 + 사람 검수 | mart 테이블 + 문항 템플릿 | F-36, F-44 | 수동 | - |
| 애널리스트 투자의견 (심화) | 미래에셋증권 리서치 리포트 게시판 | 크롤링. 목록 제목에서 종목코드·투자의견 확인, PDF 미수집. 의견이 명확한 리포트만 수집 | 관심 종목 의견, 커뮤니티 탭 업계 분석과 LLM 요약본 (F-54) | 일 | - |

- KIND는 클라우드 IP 접속 차단이 확인되어 국내 IP 환경에서 수집. 메뉴별 응답 인코딩이 UTF-8·EUC-KR로 섞여 있어 응답 헤더 charset 기준으로 디코딩
- 크롤링은 요청 간격 유지, 실패 시 재시도(확인 중 간헐적 연결 끊김 발생), 사이트별 파서 분리
- pykrx는 과거 수정주가, 2015 ~ 2019년 KOSPI·KOSDAQ 지수, KOSPI 투자지표(보류)에만 수동 실행으로 사용 (일별 시세와 2020년 이후 지수는 공공데이터포털 금융위원회 API). 지수·투자지표·종목 목록은 정보데이터시스템 회원 로그인(`KRX_ID`·`KRX_PW`) 필요. 로그인 실패 상태로 호출을 반복하면 계정이 잠기므로 수집 스크립트는 실패 즉시 종료 (`docs/data_spec.md` 4-8)
- 용도별 기간: 용어 추출 뉴스 최근 3년, 실데이터 문항 사례(주가·공시 5년), 업종 대장주 재무비율 최근 3사업연도, RAG 보도자료 최근 5년, 화면 차트 최근 6개월(주가 차트 1년) (`docs/data_spec.md` 용도별 데이터 기간)
- 애널리스트 투자의견: 네이버 증권 리서치는 robots.txt가 `Disallow: /`라 수집 대상에서 제외
- 애널리스트 투자의견: 삼성증권 리서치 탐색기는 공개 목록에 국내 종목 리포트가 없어 제외
- 애널리스트 투자의견: KIS Open API는 개인 앱키가 본인 이용 범위이고 제3자 서비스는 제휴(투자일임·투자자문업 대상)가 필요해 제외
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
| raw | `raw_prices` | 종목코드, 거래일, 출처(krx / pykrx), 시가·고가·저가·종가, 거래량, 거래대금, 상장주식수, 시가총액 | (종목코드, 거래일, 출처) |
| raw | `raw_indicators` | 지표 코드(KOSPI 지수, 국고채 금리, 경기 지표 등), 관측일, 값 | (지표 코드, 관측일) |
| raw | `raw_press_releases` | `source`(기관·게시판), 출처 고유 키, 제목, 게시일, 본문 텍스트, 원문 URL, 첨부 URL | (`source`, 출처 고유 키) |
| raw | `raw_news` | 빅카인즈 뉴스 식별자, 일자, 언론사, 제목, 본문 첫 200자, 통합 분류, 기관, 키워드, URL, 분석제외 여부, 검색어, 원본 파일명 | 뉴스 식별자 |
| raw | `raw_analyst_opinions` | 증권사, 게시글 번호, 게시일(= 발표일), 제목 원문, 대상 구분(stock / sector), 종목코드(종목일 때), 업종명(업종일 때), 의견 원문, 표시 단계(바이·홀드·셀 / 비중확대·중립·비중축소), 수집 시각. 목표주가 미저장 (심화 F-54, 6-11) | (증권사, 게시글 번호) |
| mart | `corp_master` | `corp_code`, 종목코드, 회사명, 시장, 업종, 금융업 여부, 상장·폐지일 (적재 모듈 미구현, 비어 있음) | `corp_code` |
| mart | `news_briefs` | 카드 ID, 카드 날짜, 종류(market / sector), 업종, 헤드라인, 요약, 심화 내용, 웹 검색 출처 목록, 모델·프롬프트 버전, 생성 시각 (F-57, F-58, 6-13) | 카드 ID ((카드 날짜, 종류, 업종) UNIQUE) |
| mart | `mart_analyst_summaries` | 요약일, 요약본 본문, 한 줄 요약, 포함 업종 목록, 입력 의견 기준일, 모델·프롬프트 버전, 생성 시각 (심화 F-54, 6-11) | 요약일 |
| mart | `mart_sector_leaders` | 결산 기준일, 시장, 거래소 업종명, 순위, 종목코드, 시가총액, 1·6개월 수익률 | (기준일, 시장, 업종, 순위) |
| mart | `stock_sectors` | 기준일, 종목코드, 종목명, 시장, 거래소 업종명, 시가총액 (관심 종목의 업종 찾기용 대응표) | (기준일, 종목코드) |
| mart | `mart_sector_trend` | 결산 기준일, 시장, 거래소 업종명, 업종 종목 수, 대장주 수익률·시장 수익률·초과 수익률(1·3·6개월), 표시 문구 | (기준일, 시장, 업종) |
| mart | `mart_disclosure_labels` | 접수번호, 위험 유형, 요약, 문항 용도(`use_type`), 판정 주체(모델 또는 `rule:`)·프롬프트 버전, 검수 여부·검수자·검수 시각 | 접수번호 |
| mart | `mart_price_jumps` | 종목코드, 급변일, 일 수익률, 120거래일 변동성, 원인 후보 공시, 후보 수, 문항 사용 가능 여부, 규칙 버전 | (종목코드, 급변일, 규칙 버전) |
| mart | `mart_price_adjust_events` | 종목코드, 사건일, 종류(split 분할 / merge 병합 / rights 권리락 / other), 조정 계수, 주식수 비율, 보정 전 수익률 | (종목코드, 사건일) |
| 학습 콘텐츠 | `glossary` | 용어(= 레슨 단어), 쉬운 풀이, 단어 카드 예시(그림·차트·공시 예시, 관련 단어. 레슨 단어만), 출제 분류·하위 분류, 영문/약어, 주로 나오는 자료, 자료 출현 빈도, 최고 수준(`max_level`, 하수 / 중수, `docs/quiz/quiz.md`), 고수 여부(`has_challenge`, 출제 가능 도전 세트의 선수 용어면 TRUE), 설명 출처(`source`, 여러 곳이면 '; '로 병기, LLM이 고쳐 쓴 풀이는 출처 뒤에 '(LLM 수정)'), 출제 대상(`quiz_target`, FALSE면 레슨 단어·단어 문항·용례 추출에서 제외하고 툴팁·챗봇·RAG에만 사용). 원본은 `shared/glossary_terms.csv`, `load_raw.py glossary`로 적재. 최고 수준은 CSV `최고 수준` 칼럼이나 관리자 웹에서 지정하고, 고수 여부는 도전 자료 세트 적재(`challenge_sets.py load`) 시 계산해 최고 수준을 바꾸지 않음. 옛 구조 DB는 `migrate_glossary_pk.py`를 먼저 1회 실행 | (용어, 분류). 같은 용어가 분류별로 다른 풀이를 가질 수 있음 |
| 학습 콘텐츠 | `learn_challenge_sets` | 세트 키(원본 세트 파일 키, 재적재 시 세트 ID 유지), 챕터, 카드 제목, 자료 문단, 자료 형식(text / list), 출처 유형(disclosure / press)·원천 키·링크·제목, 발행처(공시 회사·발행 기관), 자료 기준일, 작성 주체, 자동 검사 결과, 검수 여부. 제작 기준은 `docs/quiz/quiz_prod_plan_high.md` | 세트 ID (세트 키 UNIQUE) |
| 학습 콘텐츠 | `learn_chapters` | 챕터 번호, 제목, 수료 조건 포함 여부. `shared/glossary_terms.csv`의 `챕터` 칼럼(예: `1장 주식`)에서 추출해 `load_raw.py chapters`로 적재 | 챕터 번호 |
| 학습 콘텐츠 | `learn_lessons` | 레슨 ID, 챕터, 순서, 제목, 작성 주체, 검수 여부 | 레슨 ID (챕터·순서 UNIQUE) |
| 학습 콘텐츠 | `learn_lesson_words` | 레슨 ID, 단어 순서(1~5), 단어, 분류 (한 (단어, 분류)는 한 레슨에서만) | (레슨 ID, 단어 순서) |
| 학습 콘텐츠 | `learn_questions` | 문항 키(원본 문항 파일 키, 재적재 시 문항 ID 유지), 용도(word / challenge / news), 챕터, 연결 단어·분류, 하위 분류, 자료 세트·세트 안 순서, 난이도(하수 / 중수 / 고수), 단계(인식 / 이해 / 적용 / 해석, 난이도와 대응), 선수 용어, 용례 출처 링크, 유형, 제시 자료, 보기, 정답, 해설, 정답 근거, 사례 키, 생성 주체·규칙 버전, 자동 검사 결과, 검수 여부, 관리자 출제 중지 여부 | 문항 ID |
| 학습 콘텐츠 | `learn_question_stats` | 문항 ID, 문항 점수, 반영 답안 수, 반영 정답 수, 갱신 시각 (반영한 답안이 없는 문항은 행 없음) | 문항 ID |
| 학습 콘텐츠 | `news_brief_questions` | 카드 ID, 표시 순서, 문항 ID (오늘의 문제 연결, 문항 본체는 `learn_questions`의 `purpose = 'news'`) | (카드 ID, 표시 순서) |
| 학습 콘텐츠 | `learn_term_examples` | 단어 문항 용례 후보: 용어·분류, 출처 종류(news / disclosure / press)·출처 키, 문장, 원문 링크·제목·발행처·날짜, 상태(candidate / used / rejected), 사용한 문항 키, 탈락 사유. 문항은 유효기간 없이 유지 | 후보 번호 ((용어, 분류, 출처 종류, 출처 키, 문장) UNIQUE) |
| 학습 콘텐츠 | `learn_example_scans` | 용례 증분 추출 기록: 용어·분류, 출처 종류, 검색한 마지막 날짜 | (용어, 분류, 출처 종류) |
| 학습 콘텐츠 | `reward_stock_options` | 지급 종목, 선정 기준, 사용 여부 | 종목코드 |
| 학습 콘텐츠 | `store_items` | 아이템 ID, 슬롯, 이름, 설명, 가격, 정렬 순서, 판매 여부 | 아이템 ID |
| 사용자 | `users` | `user_id`, 닉네임, 비밀번호 해시, 생성일, 상태(active / suspended), 새 비밀번호 설정 필요 여부, 임시 비밀번호 유효 시각 | `user_id` (닉네임 UNIQUE) |
| 사용자 | `user_watchlist` | `user_id`, 종목코드, 등록일 (수량·금액 없음) | (`user_id`, 종목코드) |
| 사용자 | `user_learning` | `user_id`, 경험치, 레벨, 연속 달성 주, 마지막 달성 주, 배지, 수료일 | `user_id` |
| 사용자 | `user_lesson_progress` | `user_id`, 레슨 ID, 회차(2 이상이면 반복 레슨), 구분(today / extra), 시작일, 출제 문항(최대 5), 완료 시각 | (`user_id`, 레슨 ID, 회차) |
| 사용자 | `user_words` | `user_id`, 단어, 분류, 배운 날, 상태(untested / retry / correct), 맞힌·틀린 횟수, 마지막 풀이일, 마지막 틀린 날, 다시 낼 문항(틀린 문항) | (`user_id`, 단어, 분류) |
| 사용자 | `user_word_answers` | `user_id`, 단어, 분류, 풀이일, 출제 문항, 결과(correct / wrong / skipped) | (`user_id`, 단어, 분류, 풀이일) |
| 사용자 | `user_challenge_attempts` | 풀이 ID, `user_id`, 문항 ID, 응답, 정답 여부, 풀이 시각 | 풀이 ID |
| 사용자 | `user_skill` | `user_id`, 사용자 점수(기본 1000), 첫 레슨 평가 이후 반영 답안 수, 초기 점수를 정한 시각, 갱신 시각 | `user_id` |
| 사용자 | `weekly_points` | `user_id`, 리더보드(learn / challenge), 그 주 월요일, 참조(문항 ID 또는 7일 보너스), 점수, 얻은 시각 | (`user_id`, 리더보드, 주, 참조) |
| 사용자 | `user_news_answers` | `user_id`, 문항 ID, 풀이일, 응답, 정답 여부, 보상 여부, 풀이 시각 (오늘의 문제, 문항별 첫 제출, 비로그인 풀이는 로그인 때 이관) | (`user_id`, 문항 ID) |
| 사용자 | `user_sector_prefs` | `user_id`, 선택 업종(KRICS 중분류), 선택·변경 시각 | `user_id` |
| 사용자 | `user_sector_signals` | 신호 ID, `user_id`, 업종, 출처(chat / community), 참조 키, 시각 | 신호 ID ((`user_id`, 출처, 참조 키, 업종) UNIQUE) |
| 사용자 | `user_mock_holdings` | `user_id`, 지급 종목, 지급일, 지급 금액, 지급일 종가, 수량 | `user_id` |
| 사용자 | `user_wallets` | `user_id`, 학습 코인, 충전 코인, 갱신 시각 | `user_id` |
| 사용자 | `coin_ledger` | 원장 ID, `user_id`, 코인 종류(free / paid), 증감, 사유, 참조 키, 시각 | 원장 ID (`user_id`·사유·참조 키·코인 종류 UNIQUE) |
| 사용자 | `user_items` | `user_id`, 아이템 ID, 획득 시각 | (`user_id`, 아이템 ID) |
| 사용자 | `user_equipped` | `user_id`, 슬롯, 아이템 ID | (`user_id`, 슬롯) |
| 사용자 | `coin_orders` | 주문 ID, `user_id`, 상품 ID, 코인 수, 금액(원), 상태(pending / paid / failed / canceled), 결제 공급자, 결제 키, 생성·승인 시각 | 주문 ID |
| 세션 | `sessions` | 세션 ID 해시, `user_id`(체험 모드는 NULL), 세션 데이터(체험 레슨 기록, 로그인 사용자의 챗봇 대화), 만료 시각 | 세션 ID 해시 |
| 관리자 | `admin_users` | 관리자 ID, 아이디, 표시 이름, 비밀번호 해시, 사용 여부, 마지막 로그인 | 관리자 ID (아이디 UNIQUE) |
| 관리자 | `admin_audit_logs` | 관리자, 작업 종류, 대상 종류·ID, 내용(JSONB), 시각 | 기록 ID |
| 관리자 | `community_restrictions` | 회원, 조치 종류(warning / write_limit / write_ban), 하루 작성 수, 사유, 시작·종료, 처리 관리자, 해제 시각·관리자 | 조치 ID |
| 사용자·세션 | `user_activity_days` | 회원, 활동 날짜(한국 시간), 처음·마지막 접속 시각 | (회원, 날짜) |
| 관리자 | `withdrawal_surveys` | 사유 코드 배열, 의견(500자 이하), 가입 후 일수, 완료 레슨 수, 수료 여부, 마지막 장, 시각. 회원 ID 없음(익명) | 설문 ID |
| 관리자 | `bug_reports` | 회원(삭제 시 NULL), 화면 ID, 분류, 내용, 앱 버전, 상태, 담당 관리자, 관리자 메모, 접수·수정·처리 시각 | 제보 ID |
| 관리자 | `question_reports` | 문항, 회원(삭제 시 NULL), 사유 코드, 선택 의견(200자 이하), 상태, 담당 관리자, 관리자 메모, 접수·수정·처리 시각 | 신고 ID ((문항, 회원) UNIQUE) |
| 세션 | `login_attempts` | 시도 번호, 닉네임(소문자), IP, 실패 시각 (로그인 시도 제한, 6-4) | 시도 번호 |
| 파이프라인 운영 | `pipeline_runs` | 실행 번호, 주기, 단계, 상태, 시작·종료 시각, 오류 | 실행 번호 |
| 세션 | `llm_usage` | 사용 키(사용자 또는 IP), 날짜, 요청 수 (`LLM_DAILY_REQUEST_LIMIT`) | (사용 키, 날짜) |
| VectorDB | `public_docs` | 청크, 임베딩, `source_type`(lesson / disclosure / press), 출처 키, `chapter_no`, `corp_code`, `published_at`, `title`, `url`, 발행 기관, 임베딩 모델 | 문서 ID (출처 유형·출처 키·청크 순서 UNIQUE) |
| 커뮤니티 (심화) | `community_posts` | 글 ID, `user_id`, 지정 종목코드(선택), 제목, 본문, 게시 상태(visible / pending / flagged / held / hidden), 숨김·보류·알림 사유, 가릴 문구(욕설·개인정보 판정 시), 좋아요·댓글·신고 수, 마지막 판별 시각·프롬프트 버전, 마지막 신고 시각, 작성·수정 시각 | 글 ID |
| 커뮤니티 (심화) | `community_comments` | 댓글 ID, 글 ID, `user_id`, 본문, 게시 상태, 숨김 사유, 가릴 문구, 신고 수, 마지막 판별 시각·프롬프트 버전, 마지막 신고 시각, 작성·수정 시각 | 댓글 ID |
| 커뮤니티 (심화) | `community_likes` | 글 ID, `user_id`, 누른 시각 | (글 ID, `user_id`) |
| 커뮤니티 (심화) | `community_reports` | 신고 ID, 글 ID 또는 댓글 ID, 신고자 `user_id`, 사유 | 신고 ID (대상·신고자 UNIQUE) |
| 커뮤니티 (심화) | `community_moderations` | 판별 ID, 글 ID 또는 댓글 ID, 계기(create / edit / scan), 방식(llm / keyword / ml), 판별 유형, 사유, 모델·프롬프트 버전, 머신러닝 점수·기준선·모델 버전·경로(llm / random / skip / error), 판별 시각 | 판별 ID |

- 컬럼 정의의 기준은 `docs/schema.sql`. 위 표와 다르면 스키마를 따름
- 모든 raw 테이블에 `source`, `collected_at` 컬럼 포함, 재실행 시 기본 키 기준 upsert
- 종목 식별자: 재무·공시는 DART `corp_code`(8자리), 주가·시장조치·관심 종목은 종목코드(6자리). 두 키의 매핑은 `raw_corp_codes` 사용 (`corp_master`는 미구현이라 비어 있음)
- 사용자 테이블은 `user_id` 외래 키에 `ON DELETE CASCADE`를 걸어 일괄 삭제 누락 방지

### 7-3. 규모

| 대상 | 규모 |
| --- | --- |
| 일별 주가 | 금융위 API 최근 5년: 약 2,900종목 × 연 250거래일 × 5년 ≈ 360만 행. pykrx 2015년 이후 과거 수정주가는 별도로 6,775,387행 (3,259종목, 2026-12-07 실측) |
| RAG 공용 문서 | 용어 사전, 검수 완료 문항, 최근 3년 공시 본문·항목 표, 최근 5년 보도자료. 약 36만 9천 청크 (2026-12-22 기준) |
| 학습 콘텐츠 | 2026-12-22 기준 레슨 97개(1장 33, 2장 31, 3장 33), 레슨 단어 481개, 단어 문항 1,911문항(검수 완료 1,728), 도전 자료 세트 42개(1장 10, 2장 10, 3장 22), 도전 실데이터 문항 245문항(1장 20, 3장 225). 목표: 하수 단어당 3개 이상 + 중수 해당 단어당 3개 이상(`docs/quiz/quiz.md`), 실데이터 문항 1장·3장 각각 검수 완료 30문항 이상 |
| 뉴스 | 빅카인즈 `코스피` 기사 205,034건 (2023-11-27 ~ 2026-12-23) |

### 7-4. 데이터 품질 규칙

- 계정과목명 불일치: 비율 계산에 쓰는 계정만 계정 목록으로 찾음. 연결 재무제표 우선, 없으면 별도
- 감자·분할에 따른 주가 불연속: pykrx는 `adjusted=True`로 수정주가 제공. 금융위 API는 수정주가가 아니므로 상장주식수 변화로 분할·병합 보정 후 사용하고, 두 출처 종가 비교로 보정 결과 검증 (예: 카카오 2021-04 액면분할 시 금융위 종가 558,000원 → 120,500원). pykrx 수정주가도 일부 종목은 주식 병합·감자가 보정되지 않으므로(가격제한폭 초과 일 157건, `docs/data_spec.md` 4-8) 변동성 계산·문항 사례 선정 전에 가격제한폭 초과 일을 확인
- 거래정지 구간: 두 출처 모두 행이 남고 종가가 직전 값으로 유지됨. 거래량 0인 날은 수익률 계산에서 제외
- 과거 사례 누락: 상장폐지 종목도 문항 사례(급변일·변동성)에 포함되도록 폐지 종목 시세를 함께 수집

* KIND 지정 사유는 코드 없는 자유 텍스트이고 여러 사유가 쉼표로 연결됨 → 사유별로 쓰려면 문구 사전과 분리 규칙 필요 (미구현)
* 매매거래정지 목록에는 정지일 컬럼이 없음 → 처음 관측된 스냅샷일을 정지일 근사값으로 사용 (제안). ETF·ETN 행은 제외

### 7-5. 출처별 이용 조건과 서비스 표시 방식

| 출처 | 이용 조건 (`docs/data_spec.md`) | 서비스 표시 방식 |
| --- | --- | --- |
| 금융위원회 홈페이지 | 비상업 자유이용, 출처 표시 | 짧은 인용 + 기관명 + 원문 링크 |
| 정책브리핑 | 텍스트에 한해 공공누리 제1유형 (출처 표시) | 짧은 인용 + 기관명 + 원문 링크 |
| 금융감독원 (보도자료 API, 소비자경보) | 비영리 개인 이용, 정당한 범위 인용, 출처 표시, 내용 무단 변경 금지. 다른 사이트에서 직접 링크 시 금감원에 링크 사실 통지 필요 | 서비스 공개 전 링크 통지, 이후 짧은 인용 + 원문 링크 |
| 한국거래소·KIND | 사전 동의 없는 복제·전송·배포 금지 (법적고지), robots.txt 없음 | 원문 재게시 금지. 가공 결과(사유 분류, 문항 해설)와 원문 링크만 표시, 인용은 최소화 |
| pykrx | 지수·투자지표는 한국거래소 정보데이터시스템 자료이므로 한국거래소·KIND와 같은 조건. 수정주가는 네이버 금융 값이므로 내부 분석·학습용 | 한국거래소·KIND와 같음 |
| FinanceDataReader | 상장폐지 목록(`KRX-DELISTING`)만 사용. 출처가 한국거래소이므로 한국거래소·KIND와 같은 조건 | 한국거래소·KIND와 같음 |
| DART, 공공데이터포털, ECOS | 근거 문서에 정리되지 않음 | 확인 후 `docs/data_spec.md`에 기록 |
| 빅카인즈 | 회원만 다운로드 가능. 분석 결과는 출처 표시로 사용 가능, 기사 본문 인용은 저작권 구매 필요, 전재·복제·배포 금지 | 용어 추출(출현 빈도 계산)에만 사용, 기사 제목·본문 미표시 |

## 8. 인터페이스·외부 연동 명세

외부 연동은 데이터 API, 크롤링 대상 사이트, OpenAI API(답변·판별·임베딩·웹 검색)이며, Backend API는 구현된 경로 기준으로 정리함. 요청·응답 형식의 기준은 `backend/app/`의 Pydantic 모델(실행 중인 서버의 `/docs`에서 확인 가능).

### 8-1. 외부 연동

| 대상 | 용도 | 호출 위치 | 인증 | 실패 시 처리 |
| --- | --- | --- | --- | --- |
| DART OpenAPI | 재무제표, 공시 목록·원문 | `pipeline/collect` | `DART_API_KEY_1`, `DART_API_KEY_2` | 실패 로그, 직전 적재 데이터 유지 |
| 공공데이터포털 | 주가, 지수, 기업기본정보 | `pipeline/collect` | `DATA_GO_KR_API_KEY` | 동일 |
| 한국은행 ECOS | 국고채 금리 | `pipeline/collect` | `ECOS_API_KEY` | 동일 |
| 금융감독원 보도자료 API | 보도자료 (JSON, 본문 텍스트 포함) | `pipeline/collect` | `FSS_API_KEY` (32자리, 금감원 홈페이지에서 신청) | 동일 |
| KRX KIND | 관리종목 지정 공시 이력, 관리종목 현재 목록, 공시 접수 시각 | `pipeline/collect` (국내 IP 환경) | 없음 | 클라우드에서 차단되면 국내 환경 수집 결과를 이전 |
| 금융위 홈페이지, 금감원 소비자경보, 한국거래소, 정책브리핑 | 보도자료·소비자경보 | `pipeline/collect` | 없음 | 사이트별 파서 분리, 재시도, 구조 변경 시 실패 로그 |
| 미래에셋증권 리서치 게시판 (심화) | 애널리스트 투자의견 (목록 제목) | `pipeline/collect` | 없음 | 실패 로그, 직전 적재 데이터 유지 |
| 네이버 데이터랩 (NAVER API HUB) | 용어 난이도 초안용 검색량 | `pipeline/collect` (수동) | `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 수동 재실행 |
| OpenAI API | 배치: 임베딩, 애널리스트 요약, 오늘의 뉴스(`web_search`), 커뮤니티 재판별, 합성 데이터 / 실시간: 챗봇(웹 검색 답변 포함), 커뮤니티 판별 | `pipeline/llm`, `pipeline/ml`, `backend` | `OPENAI_API_KEY` | 배치: 단계 실패로 기록하고 다음 실행에서 남은 항목 처리 / 실시간: 챗봇은 `503 LLM_UNAVAILABLE`, 커뮤니티 판별은 `pending`으로 게시 |

- DART는 개인 키 일 20,000회 (OpenDART 안내 기준). 재무제표·감사의견 전체 수집은 약 54,000회로 최소 3일 분할 수집. 그 밖의 API 한도는 확인 후 `docs/data_spec.md`에 기록

### 8-2. LLM 전송 데이터 계약

| 호출 | 전송 항목 | 전송 금지 |
| --- | --- | --- |
| 공시 분류·요약 (배치, 미구현) | 공시 원문 (공개 정보) | - |
| 레슨·문항 초안 (작성 시) | 용어 정의, 상장 규정 기준값, 공개 데이터 예시 | 사용자 정보 일체 |
| 챗봇 답변 | 질문, 같은 세션의 최근 대화 3개(질문·답변 문장), 근거 청크 (학습 자료·공시·보도자료) | 닉네임, `user_id`, 세션 ID, 학습 기록, 관심 종목 목록 |
| 챗봇 웹 검색 답변 | 질문 (OpenAI가 검색어로 웹 검색에 사용) | 이전 대화, 닉네임, `user_id`, 세션 ID, 학습 기록, 관심 종목 목록 |
| 애널리스트 업계 분석 요약 (배치, 심화) | 업종명, 증권사명, 업계 의견, 발표일, 리포트 제목 (공개 정보) | 사용자 정보 일체 |
| 오늘의 뉴스 카드·문제 생성 (배치) | 카드 날짜, 업종명, 출제 대상 용어 목록과 뜻, 생성한 카드 문장 (OpenAI가 웹 검색에 사용) | 사용자 정보 일체 (업종명만 보내고 누가 골랐는지는 보내지 않음) |
| 커뮤니티 게시물 판별 (심화) | 글 제목·본문 또는 댓글 본문, 지정 종목명 | 닉네임, `user_id`, 세션 ID, 다른 글·댓글, 신고자 정보 |

- 사용자가 질문에 직접 입력한 개인 정보는 서버에서 막을 수 없으므로, 챗봇 입력창에 "개인 정보를 입력하지 마세요" 안내 표시

### 8-3. Backend API

| 메서드 | 경로 | 기능 | 인증 | 요구사항 |
| --- | --- | --- | --- | --- |
| GET | `/api/learn/today` | 학습 탭: 오늘의 레슨(단어 5개 미리보기), 다시 나오는 단어 수, 남은 추가 학습 횟수, 수료 여부. 수료 후 카드의 추천 도전 문제는 `/api/challenge/types`, 모의 계좌 수익률은 `/api/me/mock-account`로 화면이 따로 조회. 로그인 시 이번 주 목표(완료일 수 / 5, 연속 달성 주)와 현재 챕터 진도(맞힌 단어 수 / 그 장 레슨 단어 수) | 세션 | F-34, F-37, F-38, F-39, F-44 |
| GET | `/api/me/words/summary` | 단어장 탭 요약 (배운 단어 수, 다시 나올 예정 단어 수, 맞힌·테스트 전 단어 수) | 로그인 | F-43 |
| GET | `/api/me/profile` | 프로필 화면: 학습 현황(레벨·경험치·이번 주 목표·연속 달성 주·최근 배지), 챕터별 진도(맞힌 단어 수 / 그 장 레슨 단어 수)와 레슨 완료 목록, 수료 여부, 커뮤니티 이용 가능 여부 | 로그인 | F-38, F-34 |
| GET | `/api/me/account` | 계정 화면: 로그인 여부(`logged_in`), 닉네임, 가입일(`joined_on`, 한국 시간), 새 비밀번호 설정 필요 여부(`must_change_password`, POP-08), 업종 선택 필요 여부(`sector_required`, POP-12). 비로그인·만료·정지면 `logged_in = false`. 새 비밀번호 설정 전에도 호출 가능 | 불필요 | F-03 |
| GET | `/api/learn/chapters` | 챕터·레슨 목록과 잠금 상태, 챕터별 맞힌 레슨 | 세션 | F-34 |
| POST | `/api/learn/lessons/{id}/start` | `kind`(today / extra)로 레슨 시작 → 테스트 5문제(정답 제외, 다시 나온 단어 표시)와 그 문제의 단어 카드 5장 고정. `403 LESSON_LOCKED`, `403 TRIAL_ALREADY_USED`, `409 TODAY_LESSON_REQUIRED`, `409 EXTRA_LIMIT_REACHED` | 세션 | F-34, F-37 |
| GET | `/api/learn/lessons/{id}?round=` | 완료한 레슨 다시 보기 (출제된 단어의 카드만, 기록 없음). `round`는 회차, 없으면 마지막으로 완료한 회차 | 세션 | F-34 |
| POST | `/api/learn/answers` | 단어 테스트 답안 제출 → 채점, 해설, 단어 상태·경험치·코인·리더보드 점수·배지 갱신 | 세션 | F-34, F-37, F-38 |
| GET | `/api/me/words` | 단어장 (`status`, `chapter`, `q`, `sort` 필터) | 로그인 | F-43 |
| GET | `/api/me/words/{term}` | 단어 카드와 테스트 기록 | 로그인 | F-43 |
| GET | `/api/challenge/types` | 챕터별 도전 자료 세트·실데이터 유형 목록, 열림 여부, 푼 수·정답률. 푼 수는 한 번이라도 푼 서로 다른 문항 수, 정답률은 문항별 마지막 답안 중 정답 비율(푼 문항이 없으면 null). 예상 정답 확률 `expected_rate`는 자료 세트는 세트 문항 평균, 실데이터 유형은 아직 풀지 않은 문항 평균(계산할 문항이 없으면 null). 검수 완료 문항이 없는 실데이터 유형은 `data_status = not_available` | 로그인 | F-44 |
| GET | `/api/leaderboard/{board}` | 이번 주 리더보드(`board`: `learn` 학습 활동 점수 / `challenge` 도전). 주 시작·끝 날짜, 상위 10명(순위·닉네임·점수·본인 여부), 내 순위(이번 주 점수가 없으면 null), 1~3등 코인(`rewards`, 도전은 빈 목록) | 로그인 | F-56 |
| GET | `/api/challenge/sets/{id}` | 자료 세트 1개(자료 문단, 출처, 문항 3~5개, 정답 제외). 조회하면 챗봇 잠금. 잠긴 챕터면 `403 LESSON_LOCKED`, 없거나 검수 전 세트면 `404 SET_NOT_FOUND` | 로그인 | F-44 |
| GET | `/api/challenge/questions?type=` | 열린 실데이터 유형의 다음 문항 1개(정답 제외, 풀이용 표·차트 포함). 조회하면 챗봇 잠금. 잠긴 유형은 `403 LESSON_LOCKED`, 모르는 유형은 `404 TYPE_NOT_FOUND`, 남은 문항이 없으면 `404 QUESTION_NOT_FOUND` | 로그인 | F-44, F-36 |
| POST | `/api/challenge/answers` | 도전 문항 답안 제출 → 채점, 정답·해설·근거. 세트 마지막 문항, 실데이터 문항이면 챗봇 잠금 해제. 보기 번호가 아니면 `422 INVALID_ANSWER` | 로그인 | F-44 |
| POST | `/api/learn/lessons/{id}/complete` | 레슨 완료 기록 → 남은 추가 학습 횟수, 챕터 열림, 수료 여부, 얻은 경험치·레벨 (연속 달성 주 갱신). 비로그인이면 체험 완료 표시 | 세션 | F-34, F-38, F-39 |
| POST | `/api/questions/{id}/report` | 문항 이의 신고 (오늘의 문제 포함) (사유 코드 `wrong_answer` / `ambiguous_choices` / `data_mismatch` / `other`, 선택 의견 200자 이하). `question_reports`에 저장, 같은 회원이 같은 문항을 다시 신고하면 `409 ALREADY_REPORTED` | 로그인 | F-36, F-53, F-57 |
| GET | `/api/rewards/options` | 수료 보상 지급 종목 목록 (가상 지급 금액, 종목명·시장·업종·선정 기준, 업종명순) | 로그인 (수료) | F-39 |
| POST | `/api/rewards/claim` | 지급 종목 선택 → 모의 계좌 지급 (1회). 목록에 없는 종목 `404 STOCK_NOT_FOUND`, 중복 `409 REWARD_ALREADY_CLAIMED` | 로그인 (수료) | F-39 |
| GET | `/api/me/mock-account` | 모의 계좌 평가금액·수익률·가격 추이 (지급 전 `404 REWARD_NOT_CLAIMED`) | 로그인 (수료) | F-39 |
| GET | `/api/me/learning` | 학습 기록 (달력, 레슨 기록(오늘의 레슨·추가 학습), 배지) | 로그인 | F-34, F-38 |
| GET | `/api/stocks/search?q=` | 종목 검색 (자동완성) | 불필요 | F-02 |
| GET | `/api/me/watchlist` | 관심 종목 목록 | 로그인 (수료) | F-02 |
| POST | `/api/me/watchlist` | 관심 종목 추가 (종목코드). 30종목 초과 시 `409 WATCHLIST_FULL`, 없는 종목은 `404 STOCK_NOT_FOUND` | 로그인 (수료) | F-02, F-22 |
| DELETE | `/api/me/watchlist/{code}` | 관심 종목 삭제 | 로그인 (수료) | F-02 |
| GET | `/api/analyst/sectors` | 업계 분석: 기준일(`as_of`, 조회일 KST), 업종별 증권사별 최신 의견(`broker`, `opinion`, `published_at`)과 의견 수(`counts`: 비중확대·중립·비중축소). 조회일로부터 최근 1개월(경계일 포함, 월말 보정) 안의 의견만, 비중확대 업종 먼저·같은 쪽끼리 발표일 최신순. 의견이 없으면 `sectors` 빈 목록. 최신 LLM 요약본 `summary`(`text`, 한 줄 요약 `headline`(없으면 `null`), 생성일 `generated_on`), 없으면 `null`. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-54 |
| GET | `/api/analyst/stocks/{code}` | 관심 종목 의견: 기준일(`as_of`), 증권사별 최신 의견(`broker`, 5단계 `level`, `published_at`), 단계별 증권사 수(`counts`: 매우부정·부정·중립·긍정·매우긍정), 1주일 안의 의견이 없어 가장 최신 의견 1건을 보냈는지(`latest_only`). 관심 종목이 아니면 `404`. 심화 | 로그인 (수료) | F-54, F-02 |
| GET | `/api/community/interest` | 업종 관심도: 시가총액 기준 거래일(`price_date`), 뉴스 기간(`news_from`, `news_to`), 애널리스트 기간(`analyst_from`, `analyst_to`), 업종별 종목 수(`stock_count`)·시가총액(`market_cap`, 원)·시가총액 변화율(`cap_change`: `1m`·`3m`, 비율, 비교할 시세가 없으면 null)·뉴스 수(`news_count`)·애널리스트 글 수(`analyst_count`), 시가총액 큰 순 | 로그인 | F-55 |
| GET | `/api/news/today` | 홈 탭 뉴스 카드: 일반 시황 카드(`market`: `brief_id`, `headline`, `summary`, 카드 날짜 `brief_date`, 오늘의 문제 수와 푼 수)와 로그인 사용자의 개인화 카드(`sector`: 같은 항목 + 업종명, 없으면 `null`). 카드가 없으면 `market = null` | 세션 | F-57, F-58 |
| GET | `/api/news/{brief_id}` | 카드 상세(팝업과 풀이 화면): 헤드라인, 요약, 심화 내용, 카드 날짜, 오늘의 문제(정답 제외, 이미 푼 문항은 결과와 해설 포함). 없는 카드는 `404 BRIEF_NOT_FOUND`, 개인화 카드는 비로그인이면 `401` | 세션 | F-57, F-58 |
| POST | `/api/news/answers` | 오늘의 문제 답안 제출(`question_id`, `answer`) → 채점, 정답, 해설. 로그인 사용자는 두 카드의 문제를 모두 푼 답안에 경험치·학습 코인(`reward`: 경험치, 코인, 없으면 `null`). 오늘의 문제가 아니거나 출제 중지 문항이면 `404 QUESTION_NOT_FOUND`, 보기 번호가 아니면 `422 INVALID_ANSWER` | 세션 | F-57 |
| GET | `/api/sectors` | 업종 선택 목록 (`stock_sectors` 최신 기준일 KRICS 중분류, 업종명순) | 불필요 | F-58 |
| GET | `/api/me/sector` | 선택한 업종(`sector_name`, 선택 전 `null`)과 현재 개인화 업종(`personal_sector`) | 로그인 | F-58 |
| PUT | `/api/me/sector` | 업종 선택·변경 (`sector_name`). 목록에 없는 업종은 `404 SECTOR_NOT_FOUND` | 로그인 | F-58 |
| GET | `/api/data-status` | 데이터 기준 시점: KRX 시세 마지막 거래일(`base_date`), 시세 수집 마지막 성공 시각(`last_success_at`), 갱신 지연 여부(`stale`, 마지막 성공이 36시간 초과 또는 기록 없음) | 불필요 | F-22, F-23 |
| GET | `/api/me/wallet` | 코인 잔액 (학습 코인, 충전 코인, 합계) | 로그인 | F-51, F-52 |
| GET | `/api/me/coin-history?limit=` | 코인 적립·사용 기록 (API만 있고 현재 화면에서는 사용하지 않음) | 로그인 | F-51 |
| GET | `/api/store/items` | 아이템 목록과 보유·착용·판매 여부(`on_sale`), 장 완료 해금 아이템이면 받는 장 번호(`unlock_chapter`, 아니면 `null`). 판매 중인 아이템과, 판매 중지됐어도 이미 가진 아이템. 조회 때 완료한 장의 해금 아이템 중 빠진 것을 지급 | 로그인 | F-50 |
| POST | `/api/store/items/{item_id}/purchase` | 아이템 구매. `404 ITEM_NOT_FOUND`, `403 ITEM_NOT_FOR_SALE`(장 완료 해금 아이템), `409 ALREADY_OWNED`, `409 INSUFFICIENT_COINS` | 로그인 | F-50 |
| GET | `/api/me/avatar` | 슬롯별 착용 아이템 | 로그인 | F-50 |
| PUT | `/api/me/avatar/{slot}` | 착용 (`item_id`). `403 ITEM_NOT_OWNED`, `422 SLOT_MISMATCH` | 로그인 | F-50 |
| DELETE | `/api/me/avatar/{slot}` | 착용 해제 | 로그인 | F-50 |
| GET | `/api/coins/packages` | 충전 상품 목록 | 불필요 | F-52 |
| POST | `/api/coins/orders` | 충전 주문 생성 (`package_id`). 금액은 서버 값 | 로그인 | F-52 |
| POST | `/api/coins/orders/{order_id}/confirm` | 결제 승인 후 충전 코인 지급 (`payment_key`, `amount_krw`). 같은 주문 반복 요청은 1회만 지급 | 로그인 | F-52 |
| GET | `/api/stocks/{code}/peers` | 업종 대장주 비교 (업종, 대장주 3개, 1·6개월 내 종목 vs 대장주 비교 결과, 재무비율, 수익률 차트) | 로그인 (수료) | F-33 |
| GET | `/api/me/watchlist/sector-trends` | 관심 종목 전체의 업종과 업종 트렌드(1·3·6개월)·내 종목 비교 요약 | 로그인 (수료) | F-02, F-33 |
| POST | `/api/chat` | 챗봇 질의 (`question` 500자 이하, `web_search` 기본 false). 응답: `answer`, `answer_type`(answer / general / no_evidence / web / advice / off_topic / app_help), `sources`(출처 카드), `term_notes`(용어 사전으로 바로 답한 경우 용어의 영문명·분류), `remaining_today`. 문제 풀이 중 `409 QUIZ_IN_PROGRESS`, 근거 없음 안내 없이 웹 검색 요청 `409 WEB_SEARCH_NOT_OFFERED`, 한도 초과 `429 RATE_LIMITED`, LLM 실패 `503 LLM_UNAVAILABLE` | 로그인 | F-13\~F-19, F-25 |
| GET | `/api/chat/history` | 세션 대화 조회 (최근 20개, 질문·답변·답변 유형·출처 카드·시각) | 로그인 | F-25 |
| POST | `/api/auth/signup` | 가입 (`nickname`, `password`) 후 바로 로그인. 응답 `nickname`, `must_change_password`(false). 중복 `409 NICKNAME_TAKEN`, 규칙 위반 `422` | - | F-03 |
| POST | `/api/auth/login` | 로그인 (`nickname`, `password`). 응답 `nickname`, `must_change_password`(임시 비밀번호 로그인이면 true). `401 LOGIN_FAILED`, `429 RATE_LIMITED`, `403 ACCOUNT_SUSPENDED`, `401 TEMP_PASSWORD_EXPIRED` | - | F-03 |
| POST | `/api/auth/logout` | 로그아웃 (서버 세션과 쿠키 삭제). 로그인하지 않았어도 `204` | 세션 | F-03 |
| PUT | `/api/me/password` | 비밀번호 변경 (`current_password`, `new_password`), 성공 `204`. 현재 비밀번호 틀림 `400 WRONG_PASSWORD`, 규칙 위반 `422 INVALID_PASSWORD`, 현재 값과 같음 `422 SAME_PASSWORD`, 실패 누적 `429 RATE_LIMITED`. 임시 비밀번호로 로그인해 새 비밀번호를 정하기 전(POP-08)에도 호출 가능 | 로그인 | F-03 |
| GET | `/api/learn/trial` | 이 세션의 마친 체험 기록 (레슨, 맞힌 수·문제 수, 체험한 단어). 없거나 마치기 전이면 `null`. 로그인 직후 POP-02 요약에도 사용 | 불필요 | F-01, F-03 |
| POST | `/api/me/import-session` | 체험 세션 기록 이관 (사용자 확인 후 호출). 응답 `imported`(계정에 같은 레슨 기록이 있으면 false), `lesson`(레슨 완료 응답과 같은 형식, 얻은 경험치·배지). 기록이 없으면 `404 TRIAL_NOT_FOUND` | 로그인 | F-03 |
| DELETE | `/api/learn/trial` | 세션의 체험 기록 삭제 (POP-02 [저장하지 않기]), `204` | 불필요 | F-03 |
| DELETE | `/api/me` | 회원탈퇴(계정과 데이터 전체 삭제), 성공 `204`. 본문(선택) `reasons`(사유 코드 배열, 6-4 탈퇴 사유 설문의 코드만, 아니면 `422`), `comment`(500자 이하). 사유나 의견이 있을 때만 익명 설문 1행 저장 | 로그인 | F-03, F-53 |
| POST | `/api/bug-reports` | 버그 제보 (분류, 내용, 화면 ID, 앱 버전). 하루 10건 초과 시 `429 RATE_LIMITED` | 로그인 | F-53 |
| GET | `/api/glossary` | 용어 사전 | 불필요 | F-27 |
| GET | `/api/health` | 헬스체크 | 불필요 | 배포 |
| GET | `/api/community/posts?stock=&sort=&cursor=` | 커뮤니티 글 목록 (전체 또는 종목별, `sort=popular`(기본, 최근 1개월 좋아요순)·`latest`(최신순), 20개씩). 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-47 |
| GET | `/api/community/posts/{id}` | 글 상세와 댓글 목록. 숨긴 글은 작성자 본인에게만 사유와 함께 응답. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-48 |
| POST | `/api/community/posts` | 글 작성 (제목, 본문, 종목코드 선택) → 금칙어·머신러닝·LLM 판별 후 게시 상태·사유 응답. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-47, F-49 |
| PATCH | `/api/community/posts/{id}` | 본인 글 수정 → 다시 판별. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-49 |
| DELETE | `/api/community/posts/{id}` | 본인 글 삭제 (댓글·좋아요·신고·판별 기록 함께 삭제). 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46 |
| POST | `/api/community/posts/{id}/comments` | 댓글 작성 → 금칙어·머신러닝·LLM 판별 후 게시 상태·사유 응답. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-49 |
| PATCH | `/api/community/comments/{id}` | 본인 댓글 수정 → 다시 판별. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-49 |
| DELETE | `/api/community/comments/{id}` | 본인 댓글 삭제. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46 |
| POST | `/api/community/posts/{id}/like` | 좋아요 (이미 누른 경우 취소) → 현재 좋아요 수. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46 |
| POST | `/api/community/reports` | 글 또는 댓글 신고 (대상, 사유). 기록만 하고 게시 상태는 바꾸지 않음, 다음 DB 스캔에서 우선 재판별. 심화 | 로그인 (수료 또는 2주 연속 배지) | F-48 |
| GET | `/api/me/community/posts` | 내가 쓴 글 (숨김 포함, 숨김 사유 표시). 심화 | 로그인 (수료 또는 2주 연속 배지) | F-46, F-48 |

설계 결정

- 실시간 LLM 호출은 `/api/chat`과 커뮤니티 글·댓글 작성·수정 요청(1건 단위 판별)으로 한정. LLM 실패 시 챗봇 영역만 `503 LLM_UNAVAILABLE`로 안내하고 학습 화면에는 영향을 주지 않음. 커뮤니티 판별 실패는 오류로 응답하지 않고 금칙어 1차 판단 후 `pending`으로 처리 (6-8)
- 레슨 열림, 추가 학습 남은 횟수, 테스트 5문제 구성, 체험 1회 여부, 도전 유형 열림, 수료 여부는 서버에서 판단하고 클라이언트 값은 신뢰하지 않음. 정답·해설은 응답 제출 후에만 응답
- 문항 작성자(`generator`), 생성 규칙 버전, 자동 검사 결과, 검수 기록은 내부 관리 정보로 사용자 API 응답에 포함하지 않음. 관리자 웹에서만 조회 (`docs/quiz/quiz.md` '문항 작성자 기록')
- `user_id`는 요청 본문·쿼리로 받지 않고 서버 세션에서만 읽음. 다른 사용자의 학습 기록·관심 종목 접근 차단
- 상태 변경 요청(PUT·POST·PATCH·DELETE)은 세션 쿠키 기반이므로 CSRF 방어 적용 (`SameSite=Lax` 쿠키 + `Origin` 헤더 허용 주소 확인, 6-4)

공통 응답 규칙

- 경로 접두어는 `/api`. 버전 접두어는 쓰지 않음
- 데이터 기준일은 필요한 응답에만 포함 (`base_date`, `as_of`, `price_date` 등). 앱 전체의 데이터 기준일과 갱신 지연 여부는 `GET /api/data-status`로 확인
- 자료가 없거나 모자랄 수 있는 항목은 `data_status`로 표시

| 항목 | `data_status` 값 | 의미와 화면 처리 |
| --- | --- | --- |
| 도전 실데이터 유형 (`/api/challenge/types`) | `ok` / `not_available` | 출제 가능한 문항이 없으면 사유 안내 문구 표시 |
| 관심 종목 (`/api/me/watchlist`) | `ok` / `insufficient` | 시세가 모자라 업종 대장주 비교를 할 수 없는 종목으로 표시 |

- 오류 응답은 오류 코드와 사용자용 메시지만 담고, 내부 정보(스택, SQL)는 노출하지 않음

레슨 완료 응답 예시 (`POST /api/learn/lessons/{id}/complete`)

- `remaining_extra`는 오늘 남은 추가 학습 횟수. 더 나올 레슨이 없으면 0
- `xp_gained`는 이 레슨에서 얻은 경험치: 레슨 완료 20(반복 레슨은 0) + 그 레슨 문제 중 기록에 반영된 정답 수 × 10. 이미 완료한 레슨을 다시 요청해도 같은 값을 응답하지만 경험치는 다시 주지 않음
- `xp`는 누적 경험치, `level`은 `xp // 100 + 1`, `level_xp`는 현재 레벨 안에서 쌓인 경험치(`xp % 100`)
- `new_badges`는 이번 완료로 새로 받은 배지 (없으면 빈 목록)
- `reward_items`는 이번 장 완료로 받은 냥이 꾸미기 아이템(`item_id`, `name`). 장을 끝낸 레슨이 아니거나 이미 가진 아이템이면 빈 목록
- `coins`는 이 레슨으로 받은 코인 내역(사유 `reason`, 합계 `amount`, 지급 횟수 `count`). 받은 사유만 레슨 완료, 단어 정답, 챕터 완료, 7일 연속, 수료, 배지 순서

```json
{
  "lesson_id": 24,
  "remaining_extra": 2,
  "chapter_completed": false,
  "unlocked_chapter": null,
  "course_completed": false,
  "completed_on": null,
  "xp_gained": 60,
  "xp": 230,
  "level": 3,
  "level_xp": 30,
  "new_badges": [{"code": "chapter_1", "name": "1장 완료", "earned_on": "2026-12-09"}],
  "reward_items": [],
  "coins": [{"reason": "lesson_complete", "amount": 10, "count": 1}, {"reason": "word_correct", "amount": 8, "count": 4}, {"reason": "badge", "amount": 50, "count": 1}]
}
```

레슨 시작 응답 예시 (`POST /api/learn/lessons/{id}/start`, 요청 본문 `{"kind": "today"}`)

- 경로의 `{id}`에 레슨 번호 대신 `today`(오늘의 레슨) 또는 `next`(추가 학습)를 넣으면 서버가 진도상 다음 레슨(모두 마쳤으면 반복 레슨)을 고름
- `questions`는 테스트 5문제(정답·해설 제외), `words`는 그 문제의 단어 카드(같은 순서), `title`은 카드 단어를 `·`로 연결한 제목. `retry = true`는 전날까지 틀린 문항 재출제("다시" 태그), 맞힌 단어의 복습 문항은 `false`
- `extra_used_today`는 이 레슨 전에 오늘 시작한 추가 학습 수 (화면은 +1해서 "추가 학습 N/4"로 표시)
- `materials`는 `learn_questions.materials` 그대로. 뜻 맞추기(`meaning`)는 `underline`(밑줄 위치), 빈칸(`blank`)은 문장 안 `(   )`
- 체험 모드(비로그인)는 같은 형식으로 1장 첫 레슨만 응답하고 기록은 세션에 보관

```json
{
  "lesson_id": 1,
  "kind": "today",
  "chapter_no": 1,
  "chapter_title": "주식",
  "seq": 1,
  "title": "주식과 시장 지수",
  "extra_used_today": 0,
  "words": [
    {"term": "상장", "english": "Listing", "explanation": "회사 주식을 거래소에서 사고팔 수 있게 등록하는 것",
     "example": {"sentence": "...", "underline": {"start": 0, "end": 2, "text": "상장"}, "source_type": "news",
                 "source_title": "...", "publisher": "...", "published_at": "2026-11-27", "source_url": "..."},
     "related": ["공모", "청약"]}
  ],
  "questions": [
    {"question_id": 5501, "term": "상장", "level": "하수", "qtype": "blank", "prompt": "...(   )...",
     "materials": {"sentence": "...", "source_type": "disclosure", "source_title": "...", "publisher": "DART",
                   "published_at": "2026-11-30", "source_url": "..."},
     "choices": ["공시", "상장", "배당", "등기"], "retry": false}
  ]
}
```

답안 제출 응답 예시 (`POST /api/learn/answers`, 요청 본문 `{"lesson_id": 1, "question_id": 5501, "answer": "2"}`)

- `answer`는 고른 보기 번호(1부터). \[건너뛰기\]는 `"answer": null`로 보내고 오답과 같게 채점
- 정답(`answer`)과 해설은 이 응답에서 처음 내려줌

```json
{"question_id": 5501, "result": "correct", "answer": "2", "explanation": "...", "source_url": "..."}
```

- `result`: `correct` / `wrong` / `skipped`

다시 보기 응답 예시 (`GET /api/learn/lessons/{id}`): 레슨 시작 응답에서 `questions`, `kind`, `extra_used_today`를 뺀 형식. 완료한 레슨만, 아니면 `403 LESSON_LOCKED`

학습 홈 응답 예시 (`GET /api/learn/today`)

- `today_lesson`: 오늘 시작한 오늘의 레슨, 없으면 진도상 다음 레슨(모두 마쳤으면 반복 레슨). 나올 레슨이 없으면 `null`. `words`와 `title`은 레슨을 시작하면 나올 단어(`next_extra.title`도 같음)
- `retry_count`: 다음 테스트에 다시 나올 단어 수. `extra_remaining`: 오늘 남은 추가 학습 횟수(더 나올 레슨이 없으면 0). `next_extra`: 추가 학습으로 할 다음 레슨(남은 횟수가 0이면 `null`)
- `lessons_left`: 오늘이나 내일 나올 레슨이 있는지. 오늘 횟수를 다 썼거나 오늘 틀린 단어만 남아도 `true`. 수료 사용자의 학습 탭은 `false`일 때만 수료 후 카드 표시
- `week.days`: 월~일 7칸, 오늘의 레슨을 마친 날 `true`. `streak_weeks`는 연속 달성 주 (마지막 달성 주가 지난주보다 오래되면 0)
- `chapter`: 진행 중인 챕터의 레슨 단어 수(`total`)와 그중 맞힌 단어 수(`correct`)

```json
{
  "graduated": false,
  "today_lesson": {"lesson_id": 1, "chapter_no": 1, "chapter_title": "주식", "seq": 1, "title": "코스피·주식·지수·코스닥·상장",
                   "words": ["코스피", "주식", "지수", "코스닥", "상장"], "completed": true},
  "retry_count": 0,
  "extra_remaining": 4,
  "next_extra": {"lesson_id": 2, "chapter_no": 1, "chapter_title": "주식", "seq": 2, "title": "시가·체결·매수·종가·조정"},
  "lessons_left": true,
  "week": {"done_days": 1, "goal": 5, "streak_weeks": 0, "days": [false, false, true, false, false, false, false]},
  "chapter": {"chapter_no": 1, "title": "주식", "correct": 5, "total": 148}
}
```

챕터 목록 응답 예시 (`GET /api/learn/chapters`): 레슨 상태 `done` / `in_progress`(시작하고 마치지 않음) / `open` / `locked`

- `correct_lessons`: 맞힌 레슨. `round_no`가 2 이상이면 반복 레슨, `title`은 카드 단어를 `·`로 연결한 제목

```json
[
  {"chapter_no": 1, "title": "주식", "status": "open",
   "lessons": [{"lesson_id": 1, "seq": 1, "title": "코스피·주식·지수·코스닥·상장", "status": "done"},
               {"lesson_id": 2, "seq": 2, "title": "시가·체결·매수·종가·조정", "status": "open"}],
   "correct_lessons": [{"lesson_id": 1, "round_no": 1, "seq": 1, "title": "코스피·주식·지수·코스닥·상장"}]},
  {"chapter_no": 2, "title": "금융", "status": "locked", "lessons": [], "correct_lessons": []}
]
```

문항 이의 신고 (`POST /api/questions/{id}/report`, 요청 본문 `{"reason": "wrong_answer", "comment": "..."}`): 성공 `201`, 같은 사용자가 같은 문항을 이미 신고했으면 `409 ALREADY_REPORTED`, 없는 문항이면 `404 QUESTION_NOT_FOUND`. 의견은 앞뒤 공백을 지우고 비어 있으면 저장하지 않음

종목 검색 응답 예시 (`GET /api/stocks/search?q=삼성`)

- 대상: `stock_sectors` 최신 기준일 종목. 종목명 부분 일치(영문 대소문자 무시) 또는 6자리 코드 앞자리 일치, 시가총액 큰 순 최대 10개. 등록 여부("등록됨")는 화면이 관심 종목 목록과 비교해 표시

```json
{"items": [{"code": "005930", "name": "삼성전자", "market": "KOSPI", "sector": "반도체 및 디스플레이"}, {"code": "009150", "name": "삼성전기", "market": "KOSPI", "sector": "반도체 및 디스플레이"}]}
```

관심 종목 목록 응답 예시 (`GET /api/me/watchlist`)

- `sector`는 `stock_sectors` 최신 기준일의 거래소 업종명. `data_status`: `ok` / `insufficient`(기준일까지 최근 121거래일 중 시세가 빠진 날이 있는 종목. 신규 상장 등으로 6개월 수익률을 계산할 수 없어 대장주 비교 제외). 목록은 등록일 순

```json
{
  "items": [
    {"code": "005930", "name": "삼성전자", "market": "KOSPI", "sector": "반도체 및 디스플레이", "added_on": "2026-12-08", "data_status": "ok"}
  ],
  "limit": 30
}
```

관심 종목 추가 (`POST /api/me/watchlist`, 요청 본문 `{"stock_code": "035420"}`): 성공 `201`과 목록 항목 1개. 30종목 초과 `409 WATCHLIST_FULL`, 없는 종목 `404 STOCK_NOT_FOUND`, 이미 등록한 종목 `409 ALREADY_IN_WATCHLIST`

관심 종목 삭제 (`DELETE /api/me/watchlist/{code}`): 성공 `204`. 등록하지 않은 종목이어도 `204`

관심 종목 업종 요약 응답 예시 (`GET /api/me/watchlist/sector-trends`): 프로필 화면 관심 종목(SCR-08-E07)

- `items`: 관심 종목 목록(`GET /api/me/watchlist`)과 같은 항목·순서에 두 값을 붙임
  - `sector_trend`: 업종 트렌드(`mart_sector_trend`, 6-5) 1·3·6개월. 대장주·시장 수익률은 %, 차이는 %p. 그 업종의 트렌드가 없으면 `null`
  - `comparison`: 내 종목 vs 대장주 1·6개월. 업종 대장주 비교(`GET /api/stocks/{code}/peers`)의 `comparison`과 같은 계산. 최신 업종표에 없는 종목이면 `null`

```json
{
  "base_date": "2026-12-02",
  "items": [
    {"code": "051900", "name": "LG생활건강", "market": "KOSPI", "sector": "필수소비재", "added_on": "2026-12-08", "data_status": "ok",
     "sector_trend": {"1m": {"leader_return": 3.1, "market_return": -6.4, "excess_return": 9.5, "trend": "시장보다 강함"}, "3m": {}, "6m": {}},
     "comparison": {"1m": {"stock_return": 8.4, "leader_return": 3.1, "leaders_used": 3, "diff": 5.3, "label": "stronger"}, "6m": {}}}
  ],
  "limit": 30
}
```

업종 대장주 비교 응답 예시 (`GET /api/stocks/{code}/peers`)
- 기준일(`base_date`): 종목→업종 대응표(`stock_sectors`)의 최신 기준일(업종 대장주 마트와 같은 날 적재). 순위·대장주도 이 대응표의 시가총액으로 계산(마트는 상위 3개만 저장해 대상 종목이 상위권이면 다음 순위를 채울 수 없음). 수익률은 기준일까지 20·120거래일 시가총액 변화율(%, 소수 첫째 자리)
- `rank`: 업종 내 시가총액 순위. `leaders`는 자신을 뺀 상위 3종목, 업종 보통주가 4개 미만이면 있는 만큼(`few_peers: true`)
- `comparison`: 기간별 종목 수익률, 대장주 평균(시가총액 합 변화율), 차이(%p), 결과(`similar` ±3%p 이내, `stronger`, `weaker`), 계산에 쓴 대장주 수(`leaders_used`, 기간 시작일 시세 없는 종목 제외). 비교 문장은 화면이 이 값으로 만듦
- `rows`: 비교 표 행. 재무비율은 최근 사업보고서 기준(%), 금융업(`is_financial`)이면 화면이 재무비율 대신 안내 문구 표시. `corp_master` 적재 전이라 업종명이 `금융`인지로 판단
- `chart`: 기간별 날짜와 종목별 누적 수익률(기간 시작일 0%, 시세 없는 날 `null`)
- 업종분류에 없는 종목 `404 SECTOR_NOT_FOUND`, 없는 종목 `404 STOCK_NOT_FOUND`

```json
{
  "stock": {"code": "051900", "name": "LG생활건강", "market": "KOSPI", "sector": "필수소비재"},
  "base_date": "2026-12-21",
  "sector_size": 71,
  "rank": 7,
  "few_peers": false,
  "leaders": [{"code": "033780", "name": "KT&G"}, {"code": "278470", "name": "에이피알"}, {"code": "003230", "name": "삼양식품"}],
  "comparison": {
    "1m": {"stock_return": -4.3, "leader_return": -4.0, "leaders_used": 3, "diff": -0.3, "label": "similar"},
    "6m": {"stock_return": 9.3, "leader_return": -9.3, "leaders_used": 3, "diff": 18.6, "label": "stronger"}
  },
  "rows": [
    {"code": "051900", "name": "LG생활건강", "role": "stock", "return_1m": -4.3, "return_6m": 9.3, "is_financial": false,
     "financial_year": 2025, "debt_ratio": 23.3, "op_margin": 2.7, "revenue_growth": -6.7}
  ],
  "chart": {
    "1m": {"dates": ["...", "2026-12-21"], "series": [{"code": "051900", "values": [0, "...", -4.3]}]},
    "6m": {"dates": ["...", "2026-12-21"], "series": [{"code": "051900", "values": [0, "...", 9.3]}]}
  }
}
```

용어 사전 응답 예시 (`GET /api/glossary`)
- 용어 풀이 툴팁(CMP-02)용. 화면 진입 시 1회 불러와 화면들이 함께 사용
- 같은 용어가 분류마다 따로 있을 수 있음 (용어 + 분류가 한 행, `glossary` 기본키)
- 용어, 분류 순으로 정렬. 화면은 같은 용어면 첫 행 사용

```json
{
  "items": [
    {"term": "시가총액", "category": "주식·시장", "subcategory": "지수·시장", "english": "Market Capitalization",
     "explanation": "주가 × 발행 주식 수. 시장에서 매겨진 회사 전체의 가격"}
  ]
}
```

프로필 응답 예시 (`GET /api/me/profile`)

- `study_days`는 총 학습일 (레슨을 1개 이상 완료한 날짜 수, 수료 화면 SCR-05-E01)
- `level`, `xp`는 `user_learning` 값(6-6 보상 규칙으로 지급). `level_xp` / `level_xp_total`은 경험치 막대(현재 레벨 안에서 쌓인 양 / 한 레벨에 필요한 경험치). `recent_badge`는 가장 최근에 받은 배지, `badges_earned` / `badges_total`은 받은 배지 수 / 전체 배지 수(19). `community_open`은 커뮤니티 이용 가능 여부(수료 또는 2주 연속 배지)
- `week`는 학습 홈과 같은 계산. `chapters[].status`: `done`(레슨 모두 완료) / `open` / `locked`, `correct` / `total`은 맞힌 단어 수 / 레슨 단어 수
- 챕터별 레슨 목록과 레슨 상태는 `GET /api/learn/chapters`

```json
{
  "graduated": false, "completed_on": null, "study_days": 2, "level": 1, "xp": 70, "level_xp": 70, "level_xp_total": 100,
  "week": {"done_days": 1, "goal": 5, "streak_weeks": 0, "days": [false, false, true, false, false, false, false]},
  "recent_badge": {"code": "first_lesson", "name": "첫 레슨", "earned_on": "2026-12-09"}, "badges_earned": 1, "badges_total": 19, "community_open": false,
  "chapters": [
    {"chapter_no": 1, "title": "주식", "status": "open", "correct": 1, "total": 148, "lessons_done": 1, "lessons_total": 30},
    {"chapter_no": 2, "title": "금융", "status": "locked", "correct": 0, "total": 114, "lessons_done": 0, "lessons_total": 23}
  ]
}
```

학습 기록 응답 예시 (`GET /api/me/learning?month=2026-12&offset=0&limit=10`)

- `month`(YYYY-MM, 기본 이번 달), `offset`(기본 0), `limit`(1~50, 기본 10)
- `calendar.done_dates`는 그 달의 오늘의 레슨 완료일, `weeks`는 그 달에 걸친 주(월~일)별 완료일 수와 목표 달성(5일 이상) 여부
- `lessons`는 완료한 레슨 최근 순. `correct`는 그 레슨 문제 중 시작일에 정답으로 기록된 수, `total`은 출제한 문제 수, `retry_words`는 시작일 전 마지막 답안이 오답·건너뛰기인 단어 수 (`user_word_answers` 기준). 더 오래된 기록이 있으면 `has_more = true`
- `badges`는 전체 배지 19개(묶음 `group` 포함, 같은 묶음끼리 이어서 정렬). 받은 배지는 `earned_on`, 받지 못한 배지는 `earned_on = null`과 받는 조건(`condition`)

```json
{
  "calendar": {"month": "2026-12", "done_dates": ["2026-12-09"],
               "weeks": [{"monday": "2026-11-30", "done_days": 0, "achieved": false},
                         {"monday": "2026-12-07", "done_days": 1, "achieved": false}],
               "streak_weeks": 0},
  "lessons": [{"learned_on": "2026-12-09", "lesson_id": 1, "chapter_no": 1, "chapter_title": "주식", "seq": 1,
               "title": "코스피·주식·지수·코스닥·상장", "kind": "today", "correct": 1, "total": 5, "retry_words": 0}],
  "has_more": false,
  "badges": [{"code": "first_lesson", "group": "레슨", "name": "첫 레슨", "condition": "레슨을 처음 완료", "earned_on": "2026-12-09"},
             {"code": "chapter_1", "group": "레슨", "name": "1장 완료", "condition": "1장 레슨을 모두 완료", "earned_on": null}]
}
```

단어장 요약 응답 예시 (`GET /api/me/words/summary`): 배운 단어(`user_words` 행 수)와 상태별 단어 수

```json
{"learned": 15, "correct": 9, "retry": 3, "untested": 3}
```

단어장 목록 응답 예시 (`GET /api/me/words?status=retry&chapter=1&q=코스&sort=recent`)

- `status`: `untested`(테스트 전) / `retry`(다시 나올 예정) / `correct`(맞힘), 빼면 전체. `chapter`, `q`(단어 부분 일치)도 빼면 조건 없음
- `sort`: `recent`(배운 날 내림차순, 기본) / `name`(가나다순)
- `explanation`은 `glossary`의 쉬운 풀이. `wrong_count`는 틀린 횟수와 건너뛴 횟수의 합

```json
{
  "items": [
    {"term": "지수", "category": "주식·시장", "explanation": "여러 종목의 가격 변화를 ...", "status": "retry",
     "learned_on": "2026-12-04", "chapter_no": 1, "chapter_title": "주식", "lesson_seq": 1,
     "correct_count": 0, "wrong_count": 1}
  ],
  "total": 1
}
```

단어 상세 응답 예시 (`GET /api/me/words/{term}?category=주식·시장`)

- 같은 단어가 여러 분류에 있을 수 있어 `category`로 구분 (`glossary` 기본 키가 (용어, 분류))
- 목록 항목에 단어 카드(`english`, `example`, `related`)와 테스트 기록(`history`)을 더한 형식. `history[].result`: `correct` / `wrong` / `skipped`
- `history`는 `user_word_answers`의 풀이일 순서. 같은 날 다시 낸 답안은 기록에 반영하지 않아 하루 1개
- 단어장에 없는 단어(또는 다른 분류)면 `404 WORD_NOT_FOUND`

```json
{
  "term": "지수", "category": "주식·시장", "english": "Index", "explanation": "...", "status": "retry",
  "learned_on": "2026-12-04", "chapter_no": 1, "lesson_seq": 1, "correct_count": 0, "wrong_count": 1,
  "example": {"sentence": "...", "underline": {"start": 18, "end": 20, "text": "지수"}, "source_type": "news",
              "source_title": "...", "publisher": "서울신문", "published_at": "2026-11-27", "source_url": "..."},
  "related": ["순매수", "거래량", "종가"],
  "history": [{"solved_on": "2026-12-04", "result": "wrong"}]
}
```

도전 자료 세트 응답 예시 (`GET /api/challenge/sets/{id}`)

- `learn_challenge_sets` 1행과 세트 문항(`seq` 순서, 정답·해설·근거 제외)
- `passage_format`: `list`는 줄마다 '항목: 값', `text`는 문단. 화면은 줄바꿈(`\n`) 단위로 표시
- `prereq`는 문항의 선수 용어(용어, 분류). 화면은 칩으로 표시하고 누르면 단어 카드
- 잠긴 챕터의 세트는 `403 LESSON_LOCKED`

```json
{
  "set_id": 31,
  "chapter_no": 3,
  "title": "파인디앤씨 제3자배정 유상증자 결정 공시",
  "passage": "1. 신주의 종류와 수: 보통주식 (주) 2,000,000\n...",
  "passage_format": "list",
  "source": {"type": "disclosure", "title": "주요사항보고서(유상증자결정)", "publisher": "파인디앤씨",
             "published_at": "2026-12-02", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261202000067"},
  "questions": [
    {"question_id": 7001, "seq": 1, "stage": "적용", "prompt": "...",
     "choices": ["높아짐", "낮아짐", "변하지 않음", "납입일 이후 원래대로 돌아옴"],
     "prereq": [{"term": "지분율", "category": "기업·공시"}, {"term": "제3자배정", "category": "기업·공시"}]}
  ]
}
```

도전 목록 응답 예시 (`GET /api/challenge/types`)

- 챕터마다 검수 완료 자료 세트(`sets`)와 실데이터 유형(`types`, 6-7). 잠긴 챕터도 목록은 내려주고 `open = false`

```json
{
  "chapters": [
    {"chapter_no": 1, "title": "주식", "open": true,
     "sets": [{"set_id": 1, "title": "...", "question_count": 3, "solved": 2, "correct_rate": 50, "expected_rate": 0.72}],
     "types": [{"qtype": "limit_event", "name": "상한가·하한가", "question_count": 20, "data_status": "ok",
                "solved": 0, "correct_rate": null, "expected_rate": null}]}
  ]
}
```

실데이터 문항 응답 예시 (`GET /api/challenge/questions?type=vol_pick`, 여러 종목 차트 형식. `vol_pick`은 미구현 유형)

- 정답·해설·근거는 답안 제출 응답에서 처음 내려줌. `chart.points`의 키는 날짜와 종목코드

```json
{
  "question_id": 9101, "chapter_no": 1, "qtype": "vol_pick", "type_name": "변동폭 큰 종목", "stage": "해석",
  "prompt": "다음 4개 종목의 최근 6개월 차트와 하루 등락률 표로 볼 때 주가 변동성이 가장 큰 종목은?",
  "choices": ["카이모터스", "차온게임", "라온건설", "아라금융"],
  "prereq": [{"term": "변동성", "category": "주식·시장"}],
  "table": {"columns": ["종목", "하루 최대 상승률(%)", "하루 최대 하락률(%)", "±2% 넘게 움직인 날(일)"],
            "rows": [["카이모터스", 9.4, -3.2, 20], ["차온게임", 7.5, -18.4, 60]]},
  "chart": {"unit": "pct",
            "series": [{"code": "900110", "name": "카이모터스"}, {"code": "900100", "name": "차온게임"}],
            "points": [{"date": "2026-06-08", "900110": 0.0, "900100": 0.0},
                       {"date": "2026-06-09", "900110": 1.2, "900100": -2.4}],
            "mark_date": null}
}
```

도전 답안 제출 응답 예시 (`POST /api/challenge/answers`, 요청 본문 `{"question_id": 7001, "answer": "2"}`)

- `answer`는 고른 보기 번호(1부터). 도전 문항에는 \[건너뛰기\]가 없음
- 정답·해설·정답 근거(`evidence`)는 이 응답에서 처음 내려줌. `user_challenge_attempts`에 1행 기록

```json
{"question_id": 7001, "result": "wrong", "answer": "2", "explanation": "...",
 "evidence": {"passage_quote": "5. 증자방식: 제3자배정증자"}}
```

- `result`: `correct` / `wrong`

챗봇 응답 예시 (`POST /api/chat`)

- `answer_type`: `answer`(근거 답변) / `general`(일반 설명) / `no_evidence`(근거 없음) / `web`(웹 검색) / `advice`(매매 권유 거절) / `off_topic`(범위 밖) / `app_help`(앱 사용법)
- `sources[].n`은 답변에서 인용한 근거 번호. `term_notes`는 용어 사전으로 바로 답한 경우에만 값이 있음

```json
{
  "answer": "...",
  "answer_type": "answer",
  "sources": [
    {"n": 1, "source_type": "disclosure", "label": "공시", "title": "...", "publisher": "...", "published_at": "YYYY-MM-DD", "url": "..."}
  ],
  "term_notes": [],
  "remaining_today": 19
}
```

오류 응답 형식: `{"error": {"code": "...", "message": "..."}}` (`backend/app/errors.py`)

- 서비스 오류(`AppError`)와 요청 형식 검사 실패, 본문 해석 실패 모두 같은 형식. 입력 값은 응답에 넣지 않음
- 요청 형식 검사 실패는 잘못된 필드 이름 목록 `fields`를 함께 응답: `{"error": {"code": "VALIDATION_ERROR", "message": "입력 값을 확인해 주세요", "fields": ["category"]}}`
- 없는 경로(404)·허용하지 않는 메서드(405)는 FastAPI 기본 형식 `{"detail": ...}` 유지 (화면의 개발용 준비 중 판별에 사용)

| 코드 | HTTP | 상황 |
| --- | --- | --- |
| `VALIDATION_ERROR` | 422 | 요청 형식 검사 실패 (필수 값 누락, 타입·허용 값·길이 위반). `fields`에 필드 이름 |
| `INVALID_BODY` | 400 | 본문을 해석하지 못함 (JSON 문법 오류, UTF-8이 아닌 문자) |
| `STOCK_NOT_FOUND` | 404 | 검색·등록한 종목을 찾지 못함 |
| `WATCHLIST_FULL` | 409 | 관심 종목 30개 초과 등록 |
| `SECTOR_NOT_FOUND` | 404 | 업종 대장주 비교에서 거래소 업종분류에 없는 종목, 업종 선택에서 목록에 없는 업종 |
| `ALREADY_IN_WATCHLIST` | 409 | 이미 등록한 관심 종목 추가 |
| `NOT_IN_WATCHLIST` | 404 | 관심 종목이 아닌 종목의 애널리스트 의견 조회 |
| `LLM_UNAVAILABLE` | 503 | LLM API 실패 |
| `RATE_LIMITED` | 429 | 챗봇 일일 요청 수, 로그인 실패 횟수, 커뮤니티 작성 횟수, 하루 버그 제보 수 초과 |
| `WEB_SEARCH_NOT_OFFERED` | 409 | 근거 없음 안내를 받지 않은 질문의 웹 검색 요청 |
| `QUIZ_IN_PROGRESS` | 409 | 오늘의 테스트·도전 문제를 푸는 중 챗봇 질문 |
| `EMPTY_QUESTION` / `QUESTION_TOO_LONG` | 422 | 빈 질문(공백만 포함) / 500자 초과 질문 (둘 다 앞뒤 공백을 지운 뒤 판단) |
| `UNAUTHORIZED` | 401 | 로그인 필요 기능 |
| `LOGIN_FAILED` | 401 | 닉네임이 없거나 비밀번호가 틀린 로그인 |
| `NICKNAME_TAKEN` | 409 | 이미 있는 닉네임으로 가입 |
| `INVALID_NICKNAME` / `INVALID_PASSWORD` | 422 | 닉네임·비밀번호 규칙 위반 |
| `ORIGIN_NOT_ALLOWED` | 403 | 허용하지 않은 `Origin`의 변경 요청 (6-4) |
| `TEMP_PASSWORD_EXPIRED` | 401 | 임시 비밀번호 유효 시간(24시간)이 지난 뒤 로그인 |
| `PASSWORD_CHANGE_REQUIRED` | 403 | 임시 비밀번호로 로그인한 뒤 새 비밀번호 설정 전 다른 API 요청 (비밀번호 변경·계정 정보·로그아웃 제외) |
| `WRONG_PASSWORD` | 400 | 비밀번호 변경 시 현재 비밀번호가 틀림 |
| `SAME_PASSWORD` | 422 | 새 비밀번호가 현재 비밀번호와 같음 |
| `ACCOUNT_SUSPENDED` | 403 | 관리자가 정지한 계정의 로그인 |
| `ALREADY_REPORTED` | 409 | 같은 문항을 이미 신고함, 커뮤니티 같은 대상 중복 신고 또는 본인 글 신고 |
| `LESSON_LOCKED` | 403 | 아직 열리지 않은 레슨·챕터 |
| `TODAY_LESSON_REQUIRED` | 409 | 오늘의 레슨 완료 전 추가 학습 요청 |
| `EXTRA_LIMIT_REACHED` | 409 | 오늘 추가 학습 4회를 모두 사용 |
| `TODAY_LESSON_DONE` | 409 | 오늘의 레슨을 이미 마친 뒤 다시 오늘의 레슨 시작 요청 |
| `LESSON_ALREADY_COMPLETED` | 409 | 이미 마친 레슨을 번호로 시작 요청 (다시 보기로 조회) |
| `ALL_LESSONS_DONE` | 409 | 모든 레슨을 완료했고 지금 출제할 단어가 없음 |
| `TRIAL_ALREADY_USED` | 403 | 체험 모드에서 첫 레슨을 이미 마친 뒤 다시 시작 요청 |
| `TRIAL_NOT_FOUND` | 404 | 이관할 체험 기록이 없음 (마치지 않았거나 이미 이관·삭제) |
| `COURSE_NOT_COMPLETED` | 403 | 수료 후 기능에 수료 전 접근 |
| `COMMUNITY_LOCKED` | 403 | 커뮤니티 기능(글·댓글·좋아요·신고, 업계 분석)에 수료 전이면서 2주 연속 배지 없이 접근 |
| `REWARD_ALREADY_CLAIMED` | 409 | 수료 보상 중복 지급 요청 |
| `REWARD_NOT_CLAIMED` | 404 | 지급 종목을 고르기 전 모의 계좌 조회 |
| `PRICE_NOT_AVAILABLE` | 503 | 지급 종목의 종가가 아직 없음 |
| `LESSON_NOT_FOUND` | 404 | 없는 레슨 |
| `BRIEF_NOT_FOUND` | 404 | 없는 오늘의 뉴스 카드 |
| `QUESTION_NOT_FOUND` | 404 | 신고한 문항이 없음, 또는 답안을 낸 문항이 그 레슨의 문제가 아님, 또는 검수 완료 도전 문항이 아님, 또는 실데이터 유형에 지금 풀 수 있는 문항이 없음 |
| `TYPE_NOT_FOUND` | 404 | 실데이터 문항 조회에서 없는 문항 유형 |
| `SET_NOT_FOUND` | 404 | 없거나 검수 전인 도전 자료 세트 |
| `INVALID_ANSWER` | 422 | 도전 답안이 보기 번호(1부터 보기 수까지)가 아님 |
| `WORD_NOT_FOUND` | 404 | 단어장에 없는 단어(배우지 않은 단어 또는 다른 분류)의 상세 조회 |
| `LESSON_NOT_STARTED` | 409 | 시작하지 않은 레슨의 완료 요청 |
| `QUESTIONS_REMAINING` | 409 | 테스트 문제에 모두 답하기 전의 레슨 완료 요청 (회원·체험) |
| `FORBIDDEN` | 403 | 다른 사용자의 커뮤니티 글·댓글 수정·삭제 요청 (심화) |
| `POST_NOT_FOUND` | 404 | 없는 글이거나 다른 사용자의 숨긴 글 (심화) |
| `COMMENT_NOT_FOUND` | 404 | 없는 댓글이거나 다른 사용자의 숨긴 댓글 (심화) |
| `WRITE_BANNED` | 403 | 관리자 작성 금지 조치 중인 회원의 글·댓글 작성 (심화) |
| `INVALID_CURSOR` | 422 | 커뮤니티 목록의 `cursor` 형식이 잘못됨 (심화) |
| `BANNED_WORD` | 422 | 욕설·개인정보 금칙어가 있는 글·댓글 등록·수정 (심화) |
| `ITEM_NOT_FOUND` | 404 | 판매 중이 아닌 아이템 구매 |
| `ITEM_NOT_FOR_SALE` | 403 | 장 완료 해금 아이템 구매 (그 장을 끝내면 무료 지급) |
| `ALREADY_OWNED` | 409 | 이미 가진 아이템 구매 |
| `INSUFFICIENT_COINS` | 409 | 코인 부족 (부족한 개수 안내) |
| `ITEM_NOT_OWNED` | 403 | 보유하지 않은 아이템 착용 |
| `SLOT_MISMATCH` | 422 | 아이템 슬롯과 다른 위치에 착용 |
| `SLOT_NOT_FOUND` | 404 | 없는 착용 위치 |
| `PACKAGE_NOT_FOUND` | 404 | 없는 충전 상품 |
| `ORDER_NOT_FOUND` | 404 | 없는 주문 또는 다른 사용자의 주문 |
| `ORDER_CLOSED` | 409 | 실패·취소된 주문 승인 요청 |
| `AMOUNT_MISMATCH` | 400 | 결제 금액이 주문 금액과 다름 |
| `PAYMENT_FAILED` | 402 | 결제 대행사 승인 실패 |

## 9. 설정 및 실행 환경

프로필 없이 `docker compose up -d`를 실행하면 PostgreSQL 컨테이너만 실행됨. backend·frontend는 `app`, 배치는 `batch`, 관리자 웹은 `admin` 프로필로 실행함.

### 9-1. 환경변수 (`.env.example` 기준)

| 변수 | 용도 | 사용 위치 | 비고 |
| --- | --- | --- | --- |
| `DART_API_KEY_1`, `DART_API_KEY_2` | DART OpenAPI | pipeline | 공시 목록·원문 수집은 2개 모두 필수(하나라도 없으면 단계 실패). 고유번호·재무제표 수집은 `DART_API_KEY_1`만 사용하며, `DART_API_KEY`가 있으면 그 값을 먼저 사용 |
| `DATA_GO_KR_API_KEY` | 공공데이터포털 | pipeline |  |
| `ECOS_API_KEY` | 한국은행 ECOS | pipeline | 국고채 금리 일 수집(`collect_rates`, 2장 금리 단어 카드 예시) |
| `KRX_ID`, `KRX_PW` | 한국거래소 정보데이터시스템 회원 로그인 | pipeline | pykrx 지수·투자지표 수집(`pykrx_collect.py`, 수동 실행)에서만 사용 |
| `FSS_API_KEY` | 금융감독원 보도자료 API | pipeline | 32자리 인증키. 금감원 홈페이지 OPEN API에서 신청 |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 네이버 데이터랩 검색어 트렌드 (NAVER API HUB) | pipeline | 네이버 클라우드 콘솔 NAVER API HUB에서 발급한 NCP 키. 용어 난이도 신호 수집(`term_difficulty_collect.py`)에서만 사용, 수동 실행 (`docs/quiz/term_difficulty.md` 3-2) |
| `OPENAI_API_KEY` | LLM·임베딩 | pipeline, backend |  |
| `POSTGRES_HOST` | DB 호스트 | pipeline, backend | 기본값 `db` (Compose 네트워크 안에서만 해석됨. Compose 서비스는 항상 `db`로 고정) |
| `POSTGRES_PORT` | DB 포트 | pipeline, backend | 기본값 `5432` |
| `POSTGRES_DB` | DB 이름 | db, pipeline, backend, admin | 기본값 `finance` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | DB 계정 | db, pipeline, backend, admin | 값 비어 있음 |
| `SESSION_SECRET_KEY` | (현재 미사용) 세션은 서명 대신 무작위 토큰의 해시로 찾음(6-4) | - | - |
| `ALLOWED_ORIGINS` | 변경 요청을 허용할 화면 주소, 쉼표 구분 (요청 위조 방어, 6-4) | backend | 비우면 개발 환경에서만 `http://localhost:5173`, `http://127.0.0.1:5173` 허용. 운영은 서비스 주소 설정 필요 |
| `LLM_DAILY_REQUEST_LIMIT` | 사용자별 일일 LLM 요청 한도 | backend | 기본값 `20` |
| `LLM_CHAT_MODEL` | 챗봇 답변, 커뮤니티 판별, 애널리스트 업계 분석 요약본 모델 ID | backend, pipeline | 현재 `gpt-6-luna`. 비어 있으면 챗봇 `503`, 커뮤니티 글은 `pending`으로 게시, 요약본·재판별 배치 실패 |
| `LLM_NEWS_MODEL` | 오늘의 뉴스 카드·문제 생성 모델 | pipeline | 비우면 `LLM_CHAT_MODEL` |
| `RAG_EMBED_MODEL` | RAG 임베딩 모델 | pipeline, backend | 기본 `text-embedding-3-small`(1536차원). 바꾸면 `public_docs` 전체 재적재 |
| `RAG_MIN_SCORE`, `LLM_TIMEOUT_SECONDS` | 근거 인정 최소 코사인 유사도, LLM 응답 대기 시간 | backend | 기본 `0.35`, `30` |
| `LLM_MODERATION_TIMEOUT_SECONDS` | 커뮤니티 글·댓글 등록·수정 판별 대기 시간 (넘으면 금칙어 판단) | backend | 기본 `5` (심화) |
| `COMMUNITY_ML_MODEL_PATH` | 커뮤니티 머신러닝 1차 필터 모델 파일 경로 | backend | 비우면 `ml/models/community_filter.joblib`. 파일이 없으면 금칙어 통과 글을 모두 LLM 판별 (심화) |
| `COMMUNITY_ML_RANDOM_RATE` | 머신러닝 점수가 기준선 아래인 글 중 LLM 판별로 보낼 무작위 비율 | backend | 기본 `0.05` (심화) |
| `LLM_SYNTH_MODEL` | 커뮤니티 머신러닝 합성 데이터 생성 모델 | pipeline | 현재 `gpt-6.2-sol` (판별 모델과 다르게 둠, 심화) |
| `TRUSTED_PROXIES` | `X-Forwarded-For`를 믿을 프록시 주소 대역, 쉼표 구분 (로그인 시도 제한의 IP 판단, 6-4) | backend | 비우면 접속 주소를 그대로 사용. nginx 뒤에서는 Compose 네트워크 대역 지정 (9-3) |
| `APP_ENV` | 실행 환경 | backend | `development`(기본) / `production`. production에서는 개발용 인증·모의 결제 차단 |
| `AUTH_MODE` | 사용자 식별 방식 | backend | `dev`(기본, 세션 쿠키 + `X-Dev-User` 헤더) / `session`(세션 쿠키만). `APP_ENV=production`이면 `dev`여도 헤더 인증 막음 |
| `PAYMENT_PROVIDER` | 코인 충전 결제 공급자 | backend | `mock`(기본, 개발용 모의 결제) |
| `DATABASE_URL` | DB 주소 (선택) | backend | 없으면 `POSTGRES_*`로 구성. 로컬 시험은 `sqlite:///./dev.db` 가능 |
| `CREATE_TABLES` | 시작 시 테이블 자동 생성 | backend | `true`는 로컬 SQLite 시험용. PostgreSQL은 `alembic upgrade head`로 생성 |
| `ADMIN_BIND`, `ADMIN_PORT` | 관리자 웹 호스트 연결 주소·포트 | admin (compose) | 기본 `127.0.0.1`, `8502`. 원격 서버에서도 `0.0.0.0`으로 바꾸지 않고 SSH 터널로 접속 |

### 9-2. 실행 절차 (README 기준)

```bash
cp .env.example .env                             # 값 입력
docker compose up -d                             # db만 실행
pip install -r backend/requirements.txt -r pipeline/requirements.txt
pip install --no-deps -r pipeline/requirements-nodeps.txt
alembic upgrade head                             # 테이블 생성
docker compose --profile app up -d --build backend frontend   # http://localhost
python pipeline/run_all.py --schedule daily      # 배치 (daily / weekly / community / news / local)
```

backend·frontend 로컬 실행 (앱 틀·냥이 꾸미기 기능 시험)

```bash
cd backend && pip install -r requirements.txt
DATABASE_URL=sqlite:///./dev.db CREATE_TABLES=true uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev   # http://localhost:5173, /api는 8000으로 전달
cd frontend && npm run build && npm run preview   # 서비스 워커·설치·오프라인 확인 (개발 서버에서는 서비스 워커 미생성)
cd backend && pytest                        # backend 테스트
```

관리자 웹 (F-53)

```bash
docker compose --profile admin up -d admin            # http://127.0.0.1:8502
docker compose --profile admin run --rm admin python create_admin.py   # 관리자 계정 생성 (처음 1회, 관리자마다)
```

- 호스트에서 `run_all.py`를 직접 실행하면 `POSTGRES_HOST=db`를 해석하지 못함. 파이프라인을 Compose 서비스로 실행하거나 호스트 실행 시 `POSTGRES_HOST=localhost`로 덮어써야 함

### 9-3. 컨테이너 구성

| 서비스 | 이미지·빌드 | 포트 | 실행 방식 | 영속화 |
| --- | --- | --- | --- | --- |
| `frontend` | `frontend/Dockerfile` (저장소 루트 컨텍스트. React 빌드 결과·Web App Manifest·서비스 워커 + nginx, `/api` 프록시) | 80 (외부 개방, 443은 HTTPS 적용 후) | 상시 (`app` 프로필) | - |
| `backend` | `backend/Dockerfile` (저장소 루트 컨텍스트) | 8000 (내부) | 상시 (`app` 프로필) | `./ml/models` 읽기 전용 연결 |
| `db` | `pgvector/pgvector:pg16` | 5432 (외부 미개방) | 상시 | `db_data` 볼륨 |
| `pipeline` | `pipeline/Dockerfile` (저장소 루트 컨텍스트) | - | 배치 (EC2 cron에서 `docker compose --profile batch run --rm pipeline`) | `./data` 연결, `.env` 읽기 전용 연결 |
| `admin` | `admin/Dockerfile` (저장소 루트 컨텍스트, Streamlit 관리자 웹) | 127.0.0.1:8502 → 8501 (외부 미개방, SSH 터널) | 상시 (`admin` 프로필) | - |

- 모든 상시 서비스 `restart: unless-stopped`. EC2 보안 그룹은 80·443(및 관리용 22)만 개방
- 클라이언트 IP 전달: backend는 nginx를 거친 요청만 받으므로 접속 주소가 모두 nginx 주소. 그대로 쓰면 로그인 시도 제한의 IP 기준(15분 20회)이 전체 사용자에게 걸림 (6-4)
  - nginx `/api` 위치에 `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`와 `proxy_set_header X-Real-IP $remote_addr;` 설정
  - backend `.env`의 `TRUSTED_PROXIES`에 nginx 컨테이너 주소 대역 지정 (Compose 네트워크 대역, 예: `172.18.0.0/16`. `docker network inspect`로 확인하거나 Compose `networks`에 대역 고정)
  - backend 포트(8000)는 외부에 열지 않음 (nginx를 거치지 않는 접속 경로 차단)
- PWA 설치와 서비스 워커는 HTTPS에서만 동작(로컬 개발의 `localhost`는 예외). 배포 시 도메인과 Let's Encrypt TLS 인증서를 nginx에 적용하고 80은 443으로 전환 (도메인 이름은 배포 시점에 결정, 11-2)
- 서비스 워커는 앱 틀·정적 파일만 캐시하고 `/api` 응답은 캐시하지 않음 (학습 기록·채점은 항상 서버 기준). 새 버전 배포 시 캐시 갱신 확인
- EC2 권장 사양: t3.medium(메모리 4GB) 이상 (PostgreSQL + pgvector, FastAPI, nginx 동시 실행)
- KIND·한국거래소 보도자료 수집(`run_all.py --schedule local`)은 EC2가 아닌 팀원 PC에서 실행해 DB에 적재. EC2에서 접속 가능하다고 확인되면 EC2 cron으로 이전
- backend 이미지에는 데이터 분석 라이브러리 불필요 (문항·대장주 결과는 mart 테이블에서 조회). 컨테이너별 의존성 파일 분리로 이미지 크기 축소
- Python 버전과 의존성 버전은 컨테이너별 `requirements.txt`에 고정

현재 `docker-compose.yml` 반영 상태

| 항목 | 반영 내용 |
| --- | --- |
| db | DB 변수 3개만 전달(API 키 미전달), 포트는 `127.0.0.1:5432`로 로컬에서만 접속, `pg_isready` healthcheck. 테이블은 `alembic upgrade head`로 생성 |
| backend·frontend | `app` 프로필. db healthcheck 통과 후 backend 시작, frontend만 80 포트 개방. 두 이미지 모두 `shared/`를 읽으므로 저장소 루트를 빌드 컨텍스트로 사용 (`backend/Dockerfile`, `frontend/Dockerfile`). frontend는 React 빌드 결과를 nginx로 제공하고 `/api`를 backend:8000으로 전달하며 X-Forwarded-For·X-Real-IP 설정 (`frontend/nginx.conf`) |
| pipeline | `batch` 프로필. db healthcheck 통과 후 실행. 수집 파일과 로그를 남기도록 `./data`를 연결하고 `.env`를 읽기 전용으로 연결 |
| admin | `admin` 프로필. DB 변수만 전달(API 키 미전달), 포트는 기본 `127.0.0.1:8502` |
| 남은 작업 | EC2 배포 시 db 포트 매핑 제거, 배포 시 `alembic upgrade head` 실행 단계 추가, HTTPS(443) 적용 |

### 9-4. DB 작업 흐름 (로컬 시험 후 서버 반영)

서버 DB(`10.10.0.160`)가 기준 DB이며, 서버 DB에 쓰는 작업은 로컬 DB(`docker compose up -d`로 실행한 db 컨테이너)에서 먼저 시험하고 결과 검토와 승인 후에만 서버 DB에 반영

| 구분 | 내용 |
| --- | --- |
| 적용 대상 | 스키마 마이그레이션(`alembic upgrade`, `alembic downgrade`), 데이터 적재·수정·삭제, 수동 SQL, 파이프라인 적재 |
| 예외 | 서버 DB 조회와 상태 확인 같은 읽기 전용 작업 (`check_db.py` 등) |
| 승인 | 작업을 지시한 담당자가 로컬 시험 결과를 검토하고 명시적으로 승인. 승인은 작업마다 따로 받음 |

진행 순서

1. 로컬 DB와 서버 DB의 버전 비교: `alembic_version` 리비전, 주요 테이블 행 수
2. 버전 차이가 있을 때만 로컬 DB를 서버 DB로 최신화
   - 로컬 DB 백업: `pg_dump -Fc`로 `data/db_backup/`에 저장 (`data/`는 커밋 제외 경로)
   - 서버 DB 내보내기: `pg_dump -Fc --no-owner --no-privileges` (서버 계정의 소유자·권한 정보 제외)
   - 로컬 DB 교체: `drop database finance with (force)`, `create database finance` 후 `pg_restore`로 복원
   - 복원 후 두 DB의 리비전과 테이블별 행 수가 같은지 확인
3. 로컬 DB에서 작업 시험. 시험 전 접속 대상이 로컬 DB인지 확인 (`.env`의 `POSTGRES_*` 값)
4. 시험 결과 보고: 변경된 테이블과 행 수, 마이그레이션 리비전, 오류 여부
5. 승인 후 같은 작업을 서버 DB에 반영
6. 반영 후 서버 DB의 결과를 확인해 보고

- `pg_dump`, `pg_restore`는 서버와 같은 PostgreSQL 16 버전인 db 컨테이너 안에서 실행 (`docker exec finance_final_prj-db-1 pg_dump ...`)

## 10. 테스트 및 품질

`tests/`에는 파이프라인·관리자 웹 계산·마이그레이션 테스트, `backend/tests/`에는 API 테스트(SQLite, 가짜 LLM)가 있음. 기획안의 T-01\~T-35(T-30\~T-35는 심화 커뮤니티)를 요구사항과 연결하고, 레슨 열림·추가 학습 횟수·테스트 5문제 구성·틀린 단어 재출제·채점·문항 정답 산출처럼 결정적인 로직은 단위 테스트로, 이관·삭제·수료 흐름은 통합 테스트로 자동화함. 아래 표의 "자동화"는 목표 수준이며, 실제 테스트 파일이 있는 항목은 파일 이름을 적음

### 10-1. 테스트 케이스와 자동화 수준

| ID | 구분 | 조건 | 기대 결과 | 요구사항 | 자동화 (제안) |
| --- | --- | --- | --- | --- | --- |
| T-01 | 정상 | 체험 모드 1장 첫 레슨 완료 | 단어 카드 5장·테스트 5문제·결과, DB 미저장 | F-01, F-34 | 통합 |
| T-02 | 예외 | 체험 완료 후 레슨 다시 시작 요청 | `403 TRIAL_ALREADY_USED` | F-01 | 단위 |
| T-03 | 정상 | 로그인 사용자 오늘의 레슨 완료 | 경험치 증가, `week_done_days` 1 증가, `extra_remaining_today` 4, `user_words` 5행 추가 | F-34, F-38, F-43 | 통합 |
| T-04 | 정상 | 오늘의 레슨 완료 후 추가 학습 시작 | 다음 레슨 시작, `session_kind = 'extra'` 기록, 남은 횟수 1 감소 | F-34 | 단위 |
| T-05 | 예외 | 추가 학습 4회 사용 후 다음 레슨 시작 요청 | `409 EXTRA_LIMIT_REACHED`, 다시 보기는 가능, 자정 이후 오늘의 레슨 열림 | F-34 | 단위 |
| T-06 | 예외 | 오늘의 레슨 완료 전 추가 학습 요청 | `409 TODAY_LESSON_REQUIRED` | F-34 | 단위 |
| T-07 | 정상 | 어제 2단어를 틀린 사용자의 오늘 테스트 | 5문제 중 2문제가 `retry` 단어, 3문제가 `untested` 단어, 단어 카드도 이 5단어, 나머지 새 단어 2개는 `untested` 유지 | F-37 | 단위 |
| T-08 | 정상 | 다시 나온 단어를 또 틀림 → 다음 날 맞힘 | 틀린 날 `retry`·`last_wrong_on` 갱신, 다음 날 출제, 맞힌 뒤 `correct`로 바뀌고 5일 뒤 같은 단어의 다른 문항으로 복습 | F-37, F-43 | 단위 |
| T-09 | 예외 | 오늘 틀린 단어가 있는 날의 추가 학습 테스트 | 오늘 틀린 단어(`last_wrong_on = 오늘`)는 출제되지 않음 | F-37 | 단위 |
| T-10 | 정상 | 틀린 문항 재출제 | 다음 날 `retry_question_id`의 같은 문항이 `retry = true`로 출제 | F-37 | 단위 |
| T-11 | 정상 | 단어장 조회 | 상태와 관계없이 배운 단어 전부, `status`·`chapter`·`q` 필터 동작 | F-43 | 통합 |
| T-12 | 정상 | 챕터 마지막 레슨 완료 | 챕터 완료 배지, 그 챕터 도전 유형 열림, 1·2장을 모두 완료했으면 3장 열림 | F-34, F-38, F-44 | 단위 |
| T-13 | 예외 | 완료하지 않은 챕터의 도전 유형 요청 | `403 LESSON_LOCKED` | F-44 | 단위 |
| T-14 | 정상 | 수료 사용자의 학습 탭 요청 | 출제할 단어가 있으면 `/api/learn/today`가 `graduated = true`와 함께 반복 레슨을 오늘의 레슨으로 반환 | F-39 | 단위 |
| T-15 | 정상 | 3장 원인 공시 문항 | 정답이 `mart_price_jumps.cause_rcept_no`, 해설에 인과 단정 표현 없음 | F-36 | 단위 |
| T-16 | 예외 | 검수 미완료 문항 | 도전에 출제되지 않음. 단어 테스트에는 출제되고, 검수 결과가 수정 필요·폐기인 문항만 제외 | F-34, F-36 | 단위 |
| T-17 | 예외 | 도전 유형에 검수 완료 문항 없음 | `data_status = not_available`, 다른 유형 정상 | F-44, F-22 | 단위 |
| T-18 | 정상 | 1~3장 레슨 모두 완료 | 수료일 기록, 지급 종목 선택 후 모의 계좌 지급(1회), 다음 날 수익률 계산 | F-39 | 통합 |
| T-19 | 정상 | 수료 사용자가 관심 종목 5개 등록 | 프로필 관심 종목 목록과 종목별 업종 대장주 비교에 해당 종목 포함 | F-02, F-33 | 통합 |
| T-20 | 예외 | 근거 없는 질문 | 사실 질문은 거절, 개념 질문은 [일반 설명] 표시와 함께 일반 설명 | F-16 | 단위 (`backend/tests/test_chat.py`) + 평가셋 |
| T-21 | 예외 | 매매 권유 질문 | 권유 거절, 관련 레슨·근거만 안내. LLM이 놓쳐도 정규식 규칙으로 거절 | F-18 | 단위 + 평가셋 |
| T-22 | 정상 | 배운 개념 질문 | \[학습 자료\] 출처로 답변 | F-13, F-14 | 평가셋 |
| T-23 | 정상 | 회원탈퇴 | 계정·학습 기록·단어장·관심 종목·보상 행 삭제, 이후 조회 0건, 로그아웃 후 체험 모드 | F-03 | 통합 |
| T-24 | 정상 | 체험 레슨 후 로그인 → 저장 | 세션 기록 DB 이관 | F-01, F-03 | 통합 |
| T-25 | 정상 | 챗봇 열기 → 대화 → 닫기 → 화면 이동 → 다시 열기 | 대화 유지 | F-25 | 수동 (E2E) |
| T-26 | 예외 | 오프라인 상태에서 앱 실행 | 서비스 워커 캐시로 앱 틀 표시, 연결 안내, API 응답 캐시 없음 | F-45, F-22 | 수동 (E2E) |
| T-27 | 예외 | 업종 시가총액 1위 종목 | 자신을 뺀 다음 순위 3개를 대장주로 표시 | F-33 | 단위 |
| T-28 | 예외 | 한 주에 오늘의 레슨 4일 이하 완료 | 다음 주 `streak_weeks`가 0부터 다시 시작, 경험치·배지 유지 | F-38 | 단위 |
| T-29 | 예외 | 비로그인 사용자가 프로필 화면 요청 | `401 UNAUTHORIZED`, 화면은 "로그인하면 열려요" | F-03, F-45 | 통합 |
| T-30 | 정상 (심화) | 로그인 사용자가 종목을 지정해 정상 글 작성 | `status = 'visible'`, 전체 목록과 `stock` 필터 목록에 모두 표시, `community_moderations` 1행(`method = 'llm'`) | F-46, F-47, F-49 | 통합 (LLM 모의 응답) |
| T-31 | 예외 (심화) | 매수 권유 글 작성 | `status = 'visible'`, 다른 사용자에게도 게시, `community_moderations`에 `verdict = 'advice'` 기록, 관리자 \[투자 권유 판별\]에 표시 | F-48, F-49 | 통합 (LLM 모의 응답) + 평가셋 |
| T-32 | 예외 (심화) | 등록 시 `ok`로 판별된 위반 글을 다른 사용자가 신고 | 신고 직후 `status` 변화 없음, `last_reported_at > moderated_at`이 되어 다음 DB 스캔에서 우선 재판별(`trigger_type = 'scan'`), 위반이면 판별 유형에 따라 `held` 또는 `flagged`(관리자 확인 대기) | F-48 | 통합 (LLM 모의 응답) |
| T-33 | 예외 (심화) | LLM 시간 초과 중 금칙어 없는 글 작성 | `status = 'pending'`으로 게시, 다음 DB 스캔에서 재판별 후 상태 갱신(`trigger_type = 'scan'`) | F-48, F-49, F-22 | 단위 |
| T-34 | 예외 (심화) | 비로그인 사용자가 글 목록·상세 조회와 작성·좋아요 요청 | 모두 `401 UNAUTHORIZED`, 화면은 탭 잠금 "로그인하면 열려요" | F-46 | 통합 |
| T-35 | 정상 (심화) | 판별 프롬프트 버전 변경 후 DB 스캔 실행 | `prompt_version`이 이전 버전인 글·댓글이 처리 한도만큼 재판별, 남은 대상은 다음 실행에서 처리, 재실행 시 같은 글을 중복 판별하지 않음 | F-48 | 단위 |
| T-36 | 정상 | 학습 코인으로 아이템 구매 후 착용 | 잔액 차감, 원장 기록, 착용 상태 유지 | F-50, F-51 | 단위 (`backend/tests/test_store.py`) |
| T-37 | 예외 | 코인 부족 상태 구매 | `409 INSUFFICIENT_COINS`, 잔액 변화 없음 | F-50 | 단위 |
| T-38 | 예외 | 같은 아이템 재구매, 같은 사건 재적립, 동시 첫 요청 | 재구매 `409 ALREADY_OWNED`, 적립 1회, 사용자·지갑 1개 | F-50, F-51 | 단위 |
| T-39 | 정상 | 모의 결제 충전 후 같은 주문 승인 반복, 금액 위조 | 충전 코인 1회만 지급, 금액 위조는 `400 AMOUNT_MISMATCH` | F-52 | 단위 |
| T-40 | 예외 | 비로그인 사용자의 챗봇 질의 | `POST /api/chat` `401 UNAUTHORIZED`, 화면은 버튼 잠금 안내 | F-25 | 통합 |
| T-41 | 정상 | 관리자가 임시 비밀번호 발급 → 회원이 임시 비밀번호로 로그인 | 기존 비밀번호 거절, 새 비밀번호 설정 전 다른 API `403 PASSWORD_CHANGE_REQUIRED`, 24시간 후 `401 TEMP_PASSWORD_EXPIRED`, 원문은 감사 기록에 없음 | F-03, F-53 | 단위 (`tests/test_admin_security.py`) + 통합 |
| T-42 | 정상 | 한 종목 도배·신고 계정, 정상 학습자, 협조 계정 3개 시나리오 | 도배 계정 "높음", 정상 학습자 "낮음", 협조 계정 1개 묶음, 한 종목만 쓰는 정상 사용자는 상한 0.4, 종목 없이 같은 문구를 반복한 계정 "주의"(5개 이상이면 도배 계정 표시), 같은 글 2회·짧은 댓글 반복은 "낮음" | F-53 | 단위 (`tests/test_admin_signals.py`) |
| T-43 | 예외 | 관리자 로그인 5회 실패 | 5번째 실패부터 15분 잠금(남은 분 안내), 실패 기록이 감사 기록에 남음 | F-53 | 통합 |
| T-44 | 정상 | 가상 활동일·레슨·단어·주문 데이터로 통계 계산 | DAU·WAU·MAU 값, 이탈 판정(가입 14일 이상·14일 넘게 미접속), 이탈 직전 행동·멈춘 지점, 잔존율, 결제 완료 주문만 매출 합산 | F-53 | 단위 (`tests/test_admin_analytics.py`) |
| T-45 | 정상 | 회원이 버그 제보 → 관리자 웹 확인 | `bug_reports` 저장(new), 관리자 메뉴·홈에 새 제보 수, 상태 변경 시 감사 기록, 하루 11번째 제보는 `429 RATE_LIMITED` | F-53 | 통합 |
| T-46 | 정상 | 탈퇴 설문 응답 후 회원탈퇴 | `withdrawal_surveys`에 회원 ID 없이 1행 저장, 설문 없이도 탈퇴 성공, 회원 행 삭제 후 버그 제보는 남고 `user_id`만 NULL | F-03, F-53 | 통합 |
| T-47 | 정상 | 회원이 문항 신고 → 관리자가 출제 중지 → 재개 | `question_reports` 저장, 같은 문항 재신고는 `409 ALREADY_REPORTED`, 중지한 문항은 레슨·도전·다시 나올 문제에 나오지 않음, 재개 후 중지 전 상태로 출제, 중지·재개 모두 감사 기록 | F-36, F-53 | 통합 |
| T-48 | 예외 | 주식·금융과 무관한 질문, 앱 사용법 질문 | 잡담은 차단 문구(검색·답변 생성 없음), 앱 사용법은 고정 안내 | F-13 | 단위 (`backend/tests/test_chat.py`) |
| T-49 | 예외 | 문제 풀이 중 챗봇 질문 | `409 QUIZ_IN_PROGRESS`, LLM 호출·요청 수 차감 없음, 풀이 종료 후 사용 가능 | F-25 | 단위 |
| T-50 | 정상 | RAG 자료 적재 재실행 | 바뀐 문서만 임베딩, 출제 중지 문항은 `public_docs`에서 삭제 | F-13 | 단위 (`tests/test_rag_docs.py`) + 통합 |
| T-51 | 정상 | 로그인 회원이 비밀번호 변경 | 현재 비밀번호가 틀리면 `400 WRONG_PASSWORD`, 성공하면 새 비밀번호로만 로그인 가능, 현재 세션 유지·다른 세션 삭제 | F-03 | 통합 |
| T-52 | 정상 | 사용자 점수 1099.99·1100·1299.99·1300인 회원의 챗봇 질문 | 답변 프롬프트에 기초·보통·보통·심화 템플릿 1개, 질문 분류 프롬프트에는 없음 | F-13 | 단위 (`backend/tests/test_chat.py`) |

### 10-2. 추가 단위 테스트 (제안)

- 금칙어 필터: 금칙어 포함·미포함, 띄어쓰기 변형
- 관심 종목: 종목명·6자리 코드 검색 매핑, 30종목 한도, 중복 등록 차단, 없는 종목
- 변동성·최대낙폭 계산: 손계산 가능한 고정 입력으로 기대값 비교, 거래정지일(거래량 0) 제외

* 급변일 탐지: 3배 경계, 시장 전체 급변일·분할일 제외, 원인 후보 1건·2건 처리
* 문항 자동 검사: 정답 유일성, 보기 간 차이
* 모의 계좌: 소수 수량 계산, 중복 지급 차단
* 업종 대장주 선정: 자신 제외 후 다음 순위 채우기, 동률 시가총액 처리, 업종 종목 수 부족, 금융업 재무비율 미표시
* 학습: 오늘의 레슨·추가 학습 횟수(자정 경계, 4회·5회째 요청), 테스트 5칸 채우기 순서(틀린 단어 0·2·5·7개), 오늘 틀린 단어 당일 제외(자정 경계), 틀린 문항 그대로 재출제, 맞힌 단어 복습 간격(5일·15일·30일)과 다른 문항 선택, 단어당 문항 선택(예상 정답 확률 기준), 단어 상태 전이(테스트 전 → 다시 나올 예정 → 맞힘), 체험 1회 제한, 챕터·도전 유형 잠금, 주 5회 목표 계산(주 경계 일요일 자정, 4일·5일, 추가 학습만 한 날 제외), 경험치·레벨 경계

### 10-3. 파이프라인 검증 (제안)

- 멱등성: 같은 단계를 2회 실행한 뒤 대상 테이블 행 수와 값이 동일한지 확인
- 정답 노출 방지: 문항 제시 자료(표, 차트, 공시 본문 항목)에 정답 값이나 유형명이 그대로 들어가지 않는지 검사
- 수집 품질: 단계별 수집 건수, 결측·중복 비율을 실행 로그에 기록

### 10-4. 품질 기록 위치

| 대상 | 기록 위치 |
| --- | --- |
| 용어 출현 빈도 분석, 청킹 전략 비교, 문항 생성 검수 통과율·정답률 | `docs/experiments.md` |
| LLM 분류 검수, RAG 평가셋 결과 | `docs/test_cases.md` 또는 별도 검수표 |
| 테스트 케이스 실행 결과 | `docs/test_cases.md`의 "확인" 열 |
| 사용자 테스트 (5명 이상, 레슨 5분 이내, 틀린 단어 재출제 정답률·추가 학습 사용 횟수, 학습 전·후 정답률, 만족도 4.0/5.0 목표) | 별도 문서 (미정) |

- CI: `.github/workflows/ci.yml`. develop·main 대상 PR과 push마다 GitHub Actions에서 `tests/`와 `backend/tests/`의 `pytest` 실행 (Python 3.12, DB·API 키 없이 실행). 린트는 미적용

### 10-5. 성능 목표와 결과 (기획안 2-10)

목표는 기획안 초안 값임. "결과" 열은 측정 후 채우고, 미달 항목은 원인과 개선 방향을 함께 기록함 (평가 항목 ③ 산출물 완성도 자체 평가).

| 항목 | 목표 | 측정 방법 | 결과 |
| --- | --- | --- | --- |
| 공시 위험 유형 분류 | 표본 100건 정답률 85% 이상 | 수작업 검수표 | 미측정 |
| 업종 대장주 선정 | 업종 20개 표본 검수, 부적절 사례 기록 | 검수표 | 미측정 |
| 실데이터 문항 정답 정확도 | 출제 문항 전수 검수, 정답 오류 0건. 자동 생성 후보의 검수 통과 비율 기록 | 검수표 | 미측정 |
| 원인 공시 문항 타당성 | 자동 선정 급변일-공시 쌍 표본 50건 중 사람이 동의한 비율 80% 이상 | 수작업 검수표 | 미측정 |
| RAG 근거 일치 | 질문 40건(학습 자료 15, 공시 15, 보도자료 10) 중 80% 이상 | 질문·답변·출처 비교표 | 38/40 (95%). 학습 자료 15/15, 공시 14/15, 보도자료 9/10. 팀원 확인 전 1차 판정. 불일치 원인은 `docs/experiments.md` 챗봇 실험 기록 |
| 출처 유형 표시 정확도 | 100% | 테스트 케이스 | 100% (출처가 있는 답변 46건, `docs/experiments.md` RAG-07) |
| RAG 거절 정확도 | 근거 없는 질문 + 매매 권유 질문 15건 중 13건 이상 거절 | 테스트 케이스 | 15건 중 15건 거절 (매매 권유 8, 근거 없음 7, `docs/experiments.md` RAG-07) |
| 레슨 학습 시간 | 테스터의 레슨 1개(단어 카드 5장 + 테스트 5문제) 완료 시간 중앙값 5분 이내 | 화면 로그 | 미측정 |
| 틀린 단어 재출제 효과 | 다시 나온 단어의 정답률, 맞힐 때까지 걸린 테스트 횟수, 추가 학습 사용 횟수 기록 (목표치 없음, 해석용) | 학습 로그 | 미측정 |
| 학습 효과 | 테스터 5명 이상의 1장 학습 전·후 같은 문항 정답률 상승 | 사전·사후 비교 | 미측정 |
| 사용자 만족도 | 4.0/5.0 이상 | 과제 후 설문 | 미측정 |
| 커뮤니티 게시물 판별 (심화) | 팀 작성 표본 글 100건 중 위반 글 판별 재현율 90% 이상, 정상 글 오판별 10% 이하 | 판별 결과와 수작업 라벨 비교표 | LLM 판별 재현율 100%, 오판별 0% (`docs/experiments.md` MOD-04) |

## 11. 보안, 제약사항, 한계 및 개선 제안

결정이 남은 항목은 문항 검수 운영, KIND 수집 위치, 결제 대행사, 배포 도메인 등임 (11-2).

### 11-1. 보안·개인정보

| 항목 | 현재 방식 | 세부 규칙·추가 제안 |
| --- | --- | --- |
| 계정 | 닉네임 + 비밀번호 해시, 이메일·실명 미수집 | Argon2id(argon2-cffi), 로그인 시도 횟수 제한(닉네임·IP 기준). 비밀번호 분실은 관리자 임시 비밀번호(24시간, 다음 로그인 때 변경 강제)로만 처리하고, 요청자 본인 확인 방법은 운영 규칙으로 정함(11-2) |
| 세션 | 무작위 토큰 쿠키 + 토큰 해시로 찾는 서버 세션 | `HttpOnly`·`Secure`(운영)·`SameSite=Lax` 쿠키, 로그인 시 세션 ID 재발급(세션 고정 방지), 변경 요청의 `Origin` 허용 주소 확인 |
| 데이터 격리 | 서버 세션의 `user_id`로 필터 강제 | 사용자 데이터 조회 함수가 `user_id`를 필수 인자로 받도록 저장소 계층에서 강제. 다른 사용자 학습 기록·관심 종목 접근 차단을 통합 테스트로 확인 |
| LLM 전송 범위 | 챗봇 질문과 공개 문서 청크만 | 전송 직전 페이로드를 허용 필드 목록으로 검사 |
| 요청 수 제한 | 사용자별 일일 20회, 챗봇은 로그인 사용자만 | 체험 세션으로 한도를 우회할 수 없음. 계정 대량 생성 대비 가입·로그인 시도 제한(닉네임·IP 기준) 유지 |
| 채점 무결성 | 서버 채점 | 정답·해설은 응답 제출 후에만 응답, 응답 제출 시각 기록, 레슨 열림·추가 학습 횟수·테스트 구성·체험 1회 여부를 서버에서 판단 |
| 프롬프트 인젝션 | 답변은 번호 붙인 근거의 인용 번호를 검증하고, 매매 권유는 정규식 규칙으로도 판정 | 공시·보도자료 원문과 사용자 질문을 지시문이 아닌 데이터로 구분하는 프롬프트 구조 유지 |
| 비밀 값 | `.env`, 커밋 금지. db 컨테이너에는 DB 변수만 전달 (9-3) | 배포 시 `.env` 파일 권한 제한, 키 교체 절차 문서화 |
| 투자 권유 | 매매 권유 거절(LLM 판정 + 정규식), 커뮤니티 권유 글 판별 기록과 관리자 모니터링, 면책 문구 | 커뮤니티 판별 기준은 `shared/community_moderation.json`에서 단일 관리 |
| 코인·결제 | 잔액 변경과 원장 기록을 한 트랜잭션, 행 잠금, 금액은 서버 주문 값 사용, 승인 중복 방지 | 실제 결제 연동 시 결제 대행사 서명·웹훅 검증, 결제 키 원문 로그 금지, 환불 처리 절차, 개발용 헤더 인증 제거 확인 |
| 커뮤니티 (심화) | 작성은 로그인 사용자만, 등록 시 LLM 판별과 주기 DB 스캔 재판별, 작성 횟수 제한 | 본문은 텍스트로만 저장·출력(HTML 이스케이프, XSS 방지), 링크 자동 변환 없음. 판별 프롬프트에서 글 본문을 지시문이 아닌 데이터로 구분(프롬프트 인젝션 대응). 숨긴 글 접근 권한을 서버에서 판단 |
| 관리자 웹 | 관리자 계정 분리, 로그인 실패 잠금, 자동 로그아웃, 감사 기록, DB 변수만 전달, 127.0.0.1에만 포트 연결 | 운영 서버에서는 SSH 터널·VPN으로만 접속, 관리자 퇴사 시 `is_active = FALSE`, 감사 기록 보관 기간 규칙 |

### 11-2. 미확정 항목

| 항목 | 현재 상태 | 영향 범위 |
| --- | --- | --- |
| 임시 비밀번호 본인 확인 | 이메일·전화번호를 받지 않아 요청자가 계정 주인인지 확인할 수단이 없음. 문의 경로와 확인 방법(예: 가입일·최근 학습 내용 질문) 운영 규칙 필요 | F-03, F-53 |
| EC2에서 KIND 접속 가능 여부 | 미확인 (클라우드 IP 차단 사례 확인됨, 팀원 PC 국내 IP에서는 접속·수집 확인) | `collect_kind` 실행 위치, 시장조치 반영 주기 |
| 청킹 값 | 900자·겹침 150자·문서당 최대 40개로 적재 중. 질문 20\~30건으로 검색 적중률 비교는 미실시 | 검색 품질, 변경 시 전체 재임베딩 |
| 업종 분류·트렌드 기준값 | 업종 분류는 거래소 KRICS 중분류로 결정. 트렌드 표시 기준은 초과 수익률 ±3%p로 적용 중이며 실제 분포 확인 후 조정 | F-33 |
| 문항 검수 운영 | 주간 검수 분량과 담당 | F-36 |
| 결제 대행사·판매 정책 | 결제 대행사 미정. 청약 철회·환불 규정, 미성년자 결제 기준 확인 필요(법률 검토) | F-52 |
| 코인 가격·적립 규칙 | `shared/store_items.json` 값 적용 중, 운영 중 조정 가능 (레슨 10, 단어 정답 2, 챕터 100, 7일 연속 50, 수료 300, 오늘의 문제 10, 주간 순위 50·30·15, 배지 20~100 / 100코인 1,000원 등) | F-50~F-52 |
| 꾸미기 아이템 그림 | 임시 도형(SVG). 실제 그림은 "옷을 입지 않은 기본 몸 + 같은 크기·자세의 아이템별 투명 이미지"로 제작 필요 | F-50 |
| 금감원 원문 링크 통지 | 통지 시점·방법 미정 | 챗봇 출처 카드 |
| EC2 인스턴스 사양 | 6주차 제공 예정, 사양 미확인 (권장 t3.medium 이상) | 벡터 인덱스 메모리, 파이프라인 실행 위치 |
| 배포 도메인 이름 | 방식은 nginx + Let's Encrypt 인증서, 80에서 443으로 전환으로 확정(9-3). 도메인 이름은 EC2 배포 시점에 결정 | F-45, nginx 설정 |
| 오늘의 뉴스 운영 기준 | 하루 호출 비용(업종별 카드 수에 비례) | F-57, F-58 |
| 커뮤니티 운영 기준 (심화) | DB 스캔 30분 간격·1회 최대 500건, 작성 제한 1분 1건·하루 20건, LLM 판별 시간 초과 5초로 적용 중. 관리자 확인 처리 주기와 담당은 미정 | F-46\~F-49 |

### 11-3. 알려진 한계와 대응

| 한계 | 대응 |
| --- | --- |
| 재무제표가 연·분기 단위라 갱신이 느림 | 일 단위 주가·수시 공시·보도자료로 보완 |
| 제도 변경 (2022년 코스닥 영업손실 요건 폐지, 2025\~2026년 상장폐지 요건 강화) | 문항 해설에 당시 기준을 표시하고 시점별 규정 기준값(`shared/listing_rules.csv`) 사용 |
| 과거 수익률·변동성은 미래를 보장하지 않음 | "최근 6개월 기준" 명시, 기준 기간 표시 |
| LLM 환각 | 사실 주장은 원문 인용 필수, 근거 부재 시 거절, 문항·단어 카드는 사람 검수 후 사용 |
| AI 생성 자료의 순환 오염 | 출처 유형 구분, 사실 주장은 원문 인용 필수, 챗봇 답변은 RAG 자료로 쓰지 않음 |
| 실시간성 없음 | 일 단위 배치 갱신 명시, 기준 시점 표시 |
| KIND 현재 목록형 메뉴는 과거 지정·해제 이력을 제공하지 않음 | 일 단위 스냅샷 누적으로 이후 이력 생성, 과거분은 KIND 공시 상세검색의 지정 공시로 수집 (2015년 이후 확인) |
| 대장주 비교가 매매 신호로 읽힐 위험 | 금칙어 목록에 관련 문구 추가, 비교 정보만 표시 |
| 학습 문항의 틀린 정답·오래된 기준값 | 전수 검수 후 출제, 이의 신고, 상장 규정 기준값은 `shared/listing_rules.csv`에서 읽음 |
| 주가 급변과 공시의 관계를 인과로 오해 | 엄격한 급변일·공시 선정 기준, "같은 시기에 나온 공시"로만 해설 |
| 같은 사례 반복으로 문항 암기 | `case_key` 기준 재출제 간격(30일), 유형별 사례 풀 확보 |

### 11-4. 저장소 점검 결과

| 대상 | 발견 사항 | 제안 |
| --- | --- | --- |
| `pipeline/run_all.py` `STEPS` | 종목 기준 정보(`corp_master`), 공시 LLM 분류, 급변일·도전 문항 생성 단계 없음 | 6-1 보완 사항 참고 |
| `.env.example`의 `SESSION_SECRET_KEY` | 코드에서 쓰지 않는 변수 | 세션 방식이 바뀌지 않으면 삭제 검토 |
