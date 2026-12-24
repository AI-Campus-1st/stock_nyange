<p align="center"><img src="docs/assets/mascot.webp" alt="스톡냥이 마스코트" width="300"></p>

# 스톡냥이 (Stock_NyangE)

주식을 거의 해 본 적 없는 초보 투자자가 **오늘의 레슨**으로 챕터별 주식·금융 단어를 5개씩 가볍게 배우고(주식 → 금융 → 공시), **하루 5문제 단어 테스트**(틀린 단어는 맞힐 때까지 다음 날 다시 출제)로 익히며, 배운 단어는 **단어장**에서 다시 보고, **도전** 탭에서 실제 차트·공시·보도자료로 만든 문제를 풀고, 수료 후에는 학습 탭이 추천하는 **도전 문제**로 복습하고 **업종 대장주 비교**로 배운 내용을 내 종목에 적용해 보는 주식 학습 서비스. 학습 중 궁금한 점은 학습 자료·공시·공식 보도자료를 근거로 답하는 RAG 챗봇에게 질문

- 이름의 뜻: 고양이 캐릭터 "냥이"가 주식(Stock) 공부를 함께하는 학습 서비스
- 마스코트: 중절모·동그란 안경·나비넥타이를 한 회색 고양이 "냥이" (`docs/assets/mascot.webp`)
- 기획안: [docs/guide/기획안_스톡냥이_v4.md](docs/guide/기획안_스톡냥이_v4.md)
- 서비스 URL: (EC2 배포 후 기재)

## 실행 방법

```bash
# 1. 환경변수 준비
cp .env.example .env   # 값 입력

# 2. DB 실행
docker compose up -d

# 3. 테이블 생성 (Alembic 마이그레이션, 저장소 루트에서)
pip install -r backend/requirements.txt -r pipeline/requirements.txt
pip install --no-deps -r pipeline/requirements-nodeps.txt   # pykrx (pandas 3과 의존성 선언 충돌)
alembic upgrade head

# 4. 파이프라인 실행 (daily / weekly / community / news / local)
python pipeline/run_all.py --schedule daily
```

### DB 스키마 마이그레이션 (Alembic)

- 테이블 생성·변경은 `migrations/versions/`의 마이그레이션 파일로 관리. `docs/schema.sql`은 설계 기준 문서
- DB 주소는 `.env`의 `DATABASE_URL` 또는 `POSTGRES_*` 값 사용. 팀원 PC에서 실행하면 `POSTGRES_HOST=db`(또는 `localhost`)를 `127.0.0.1`로 바꿔 접속
- 자주 쓰는 명령 (저장소 루트에서)
  - `alembic upgrade head`: 아직 적용하지 않은 마이그레이션을 순서대로 적용
  - `alembic current`: 이 DB에 적용된 마지막 리비전 확인
  - `alembic downgrade -1`: 마지막 마이그레이션 1개 되돌리기
- 이미 `docs/schema.sql`로 테이블을 만든 DB: 테이블을 다시 만들지 않도록 `alembic stamp 0001`로 적용 완료만 표시
  - 그 DB가 현재 `docs/schema.sql`과 구조가 다르면 볼륨을 지우고(`docker compose down -v`, 데이터 삭제) `alembic upgrade head`로 새로 만드는 쪽이 안전
- 스키마를 바꿀 때: `alembic revision -m "변경 내용"`으로 새 파일을 만들고 `upgrade()`·`downgrade()`를 직접 작성, `docs/schema.sql`도 같은 내용으로 수정

### 서비스 실행 (Docker, backend·frontend)

- backend(FastAPI)와 frontend(React 빌드 + nginx)를 컨테이너로 실행. 브라우저는 frontend의 80 포트로 접속하고 `/api` 요청은 nginx가 backend로 전달
- 먼저 `.env` 준비와 `alembic upgrade head`까지 마친 뒤 실행
- HTTP로 배포할 때는 `.env`의 `APP_ENV`를 `production`으로 두지 않음 (로그인 쿠키에 `secure`가 붙어 HTTP에서 로그인 유지 불가, 모의 결제 차단)
  - `AUTH_MODE=session`(개발용 `X-Dev-User` 헤더 인증 차단), `ALLOWED_ORIGINS`에 접속 주소(예: `http://서버IP`) 지정
  - `TRUSTED_PROXIES`에 compose 네트워크 대역 지정 (`docker network inspect <프로젝트>_default`로 확인)
- 코드를 바꾼 뒤에는 `--build`로 이미지를 다시 만들어 실행

```bash
docker compose --profile app up -d --build backend frontend
```

- 확인: 브라우저에서 `http://서버IP/`, API 상태는 `http://서버IP/api/health`

### 관리자 웹 (운영 관리자 전용)

- Streamlit 앱(`admin/`). 일반 회원은 접근할 수 없고 관리자 계정으로만 로그인
- 기본 포트는 이 PC(서버)의 127.0.0.1:8502. 원격 서버에서는 SSH 터널로 접속 (`ssh -L 8502:127.0.0.1:8502 서버`)
- 먼저 `alembic upgrade head`로 관리자 테이블(마이그레이션 0002)을 만든 뒤 실행
- 메뉴: 홈, 사용자 통계, 매출, 버그 제보(앱 버그·문항 신고, 새 제보 수 표시), 문제은행(전체 문항 검수, 회원 화면 미리보기), 용어 사전, 뉴스 업로드(빅카인즈 엑셀을 올리면 DB에 바로 적재), 회원 계정, 커뮤니티 관리, 내 계정·감사 기록
- 컨테이너 없이 직접 실행할 때는 문제은행 미리보기를 먼저 빌드 (`frontend` 폴더에서 `npm run build:preview` → `admin/question_preview/`)
- 사용자 통계는 회원 앱이 기록하는 활동일(`user_activity_days`)이 있어야 값이 나옴

```bash
docker compose --profile admin up -d admin
```

관리자 계정 만들기 (관리자마다 1번, 아이디·이름·비밀번호를 차례로 입력)

```bash
docker compose --profile admin run --rm admin python create_admin.py
```

### RAG 챗봇 자료 적재와 API

- `.env`에 `OPENAI_API_KEY`, `LLM_CHAT_MODEL`(답변 모델 ID)을 넣고 `alembic upgrade head`까지 마친 뒤 실행
- 적재 전에 대상 수와 글자 수만 확인 (임베딩 호출 없음)

```bash
python pipeline/llm/rag_index.py all --dry-run
```

용어 사전·검수 문항·공시 본문·보도자료를 임베딩해 `public_docs`에 저장 (다시 실행하면 바뀐 문서만 임베딩)

```bash
python pipeline/llm/rag_index.py all
```

- backend를 실행하면 `POST /api/chat`(질문), `GET /api/chat/history`(대화 조회) 사용 가능. 개발 모드에서는 `X-Dev-User` 헤더로 사용자 지정

### 보도자료 크롤링 (금융위원회·정책브리핑·금감원 소비자경보·한국거래소)

- 목록·본문·첨부를 받아 `raw_press_releases`에 저장하고, 첨부는 `data/raw/press/`에 보관 (git 미포함). 첨부 HWPX·HWP·PDF 텍스트 추출
- 한국거래소(`krx`)는 국내 IP에서만 접속되므로 팀원 PC에서 실행
- 한국거래소는 요청이 몰리면 접속을 일시 제한하므로 하루에 나눠 수집 (`python pipeline/collect/press_collect.py krx --max-posts 300`). 제한이 감지되면 스크립트가 스스로 멈추며, 몇 시간 뒤 같은 명령으로 이어서 수집
- 시험 수집 (출처별 5건)

```bash
python pipeline/collect/press_collect.py fsc korea_kr fss_alert krx --max-posts 5
```

최근 5년 전체 수집 (요청 간격 1초, 여러 시간 걸림. 중간에 멈춰도 다시 실행하면 이어서 수집)

```bash
python pipeline/collect/press_collect.py fsc korea_kr fss_alert krx
```

### 냥이 꾸미기 스토어 (backend·frontend 로컬 실행)

backend (FastAPI, 로컬 시험은 SQLite 파일 DB 사용)

```bash
cd backend
pip install -r requirements.txt
```

```bash
DATABASE_URL=sqlite:///./dev.db CREATE_TABLES=true uvicorn app.main:app --reload --port 8000
```

Windows PowerShell에서는 환경변수를 먼저 지정

```bash
$env:DATABASE_URL="sqlite:///./dev.db"; $env:CREATE_TABLES="true"; python -m uvicorn app.main:app --reload --port 8000
```

frontend (React + Vite, 다른 터미널)

```bash
cd frontend
npm install
npm run dev
```

- 브라우저: `http://localhost:5173` (`/api` 요청은 8000번 backend로 전달)
- 계정 화면(오른쪽 위 톱니바퀴)에서 가입·로그인해 사용. 화면은 세션 쿠키로 로그인 유지
- 코인 충전은 개발용 모의 결제 (실제 결제 없음)
- 테스트: `cd backend` 후 `pytest`

## 제출 자료

- 기획안: [2조 기획안](<DOCS_SUBMIT/[2조]기획안_AI 데이터 분석_최종프로젝트.docx>)
- 발표자료: [스톡냥이 발표자료](DOCS_SUBMIT/stock_nyange_presentation_1201.pptx), [AI 기능평가 발표자료](<DOCS_SUBMIT/스톡냥이_AI기능평가_발표_구조수정_검정하늘색_최종본.pptx>)
- 수행일지: [11월 4주차](<DOCS_SUBMIT/수행일지/2조_11월4주차_Stock_Canary_수행일지.docx>), [12월 1주차](<DOCS_SUBMIT/수행일지/2조_12월1주차_스톡냥이_수행일지.docx>), [12월 2주차](<DOCS_SUBMIT/수행일지/2조_12월2주차_스톡냥이_수행일지.docx>), [12월 3주차](<DOCS_SUBMIT/수행일지/2조_12월3주차_스톡냥이_수행일지.docx>)
