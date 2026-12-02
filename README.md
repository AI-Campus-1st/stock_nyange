<p align="center"><img src="docs/assets/mascot.webp" alt="스톡냥이 마스코트" width="300"></p>

# 스톡냥이 (Stock_NyangE)

주식을 거의 해 본 적 없는 초보 투자자가 **오늘의 레슨**으로 챕터별 주식·금융 단어를 5개씩 가볍게 배우고(주식 → 금융 → 공시), **하루 5문제 단어 테스트**(틀린 단어는 맞힐 때까지 다음 날 다시 출제)로 익히며, 배운 단어는 **단어장**에서 다시 보고, **도전** 탭에서 실제 차트·뉴스·공시 데이터로 만든 문제를 풀고, 수료 후에는 **관심 종목 맞춤 문제**와 **업종 대장주 비교**로 배운 내용을 내 종목에 적용해 보는 주식 학습 서비스. 학습 중 궁금한 점은 학습 자료·공시·공식 보도자료를 근거로 답하는 RAG 챗봇에게 질문

- 이름의 뜻: 고양이 캐릭터 "냥이"가 주식(Stock) 공부를 함께하는 학습 서비스
- 마스코트: 중절모·동그란 안경·나비넥타이를 한 회색 고양이 "냥이" (`docs/assets/mascot.webp`)
- 기획안: [docs/guide/기획안_스톡냥이_v4.md](docs/guide/기획안_스톡냥이_v4.md)
- 서비스 URL: (EC2 배포 후 기재)

## 실행 방법

> 개발이 진행되면 명령어 단위로 채울 예정

```bash
# 1. 환경변수 준비
cp .env.example .env   # 값 입력

# 2. DB 실행
docker compose up -d

# 3. 테이블 생성 (Alembic 마이그레이션, 저장소 루트에서)
pip install -r backend/requirements.txt -r pipeline/requirements.txt
alembic upgrade head

# 4. 파이프라인 실행 (daily / weekly / local)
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

### 테스트와 CI

- 로컬: 저장소 루트에서 `pytest tests -q`, `backend` 폴더에서 `pytest -q`
- CI: develop·main 대상 PR과 push마다 GitHub Actions(`.github/workflows/ci.yml`)가 위 두 테스트를 자동 실행하고 PR 화면에 통과·실패 표시
  - 테스트는 DB·API 키 없이 동작해야 함. DB나 외부 API가 필요한 확인은 테스트 대신 수동 확인으로 기록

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
- 세션 로그인 구현 전이라 화면 상단의 "개발 모드 사용자" 닉네임으로 사용자 구분
- 코인 충전은 개발용 모의 결제 (실제 결제 없음)
- 테스트: `cd backend` 후 `pytest`
