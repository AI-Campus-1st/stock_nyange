# 저장소

## 저장소 구조

```
.
├── README.md
├── CLAUDE.md, AGENTS.md    # 작업 규칙 (같은 내용, 도구별 파일)
├── DOCS_SUBMIT/            # 제출용 기획안·발표자료·주차별 수행일지
├── .env.example            # 환경변수 목록 (값 제외)
├── docker-compose.yml      # 서비스 구성요소 정의 (db, backend, frontend, pipeline, admin)
├── alembic.ini             # DB 스키마 마이그레이션 설정
├── migrations/             # Alembic 마이그레이션 (versions/)
├── .github/                # Issue·PR 템플릿, CODEOWNERS, CI(workflows/ci.yml)
├── docs/                   # 요구사항, 아키텍처, 기술·데이터·화면 명세, 스키마, 테스트 케이스, 실험 기록
│   ├── quiz/               #   문항 기준(quiz.md), 단어·고수 문항 제작 계획·요청서, 실데이터 문항 생성 명세, 용어 난이도·개인화 명세와 구현 문서
│   ├── guide/              #   과제 가이드, 평가 항목, 기획안, 제안서
│   ├── mid-presentation/   #   AI 기능평가 발표 자료
│   ├── assets/             #   마스코트 이미지
│   └── wireframes/         #   화면 구성안 (비어 있음)
├── pipeline/               # 수집 → 정제 → LLM 처리 → 적재
│   ├── collect/            #   DART, KIND, 주가·지수(금융위원회 API, pykrx), 기업기본정보, 보도자료, 애널리스트 리포트, 용어 난이도 검색량 수집, 원천 적재(load_raw.py)
│   ├── process/            #   업종 대장주·트렌드, 수료 보상 종목, 급변일·주가 조정 사건, 용어 예문, 공시 규칙 라벨, 레슨 묶음, 단어 문항 검사·적재(word_questions.py), 도전 자료 세트, 실데이터 문항 생성(build_questions.py)
│   ├── llm/                #   RAG 자료 청킹·임베딩 적재(rag_index.py), 오늘의 뉴스 생성(news_brief.py), 애널리스트 요약, 커뮤니티 재판별. 공시 위험 유형 분류·요약은 예정
│   ├── ml/                 #   커뮤니티 머신러닝 1차 필터 합성 데이터 생성(synth_community.py), 특징 추출·학습(ml_features.py, train_community.py)
│   └── run_all.py          #   주기별(daily / weekly / community / news / local) 단계 순차 실행
├── ml/                     # 분석·모델
│   ├── models/             #   커뮤니티 1차 필터 모델 파일 (git 미포함)
│   ├── notebooks/          #   급변일 기준 분석 등
│   └── src/                #   비어 있음
├── backend/                # API 서버 (FastAPI)
│   ├── app/                #   계정·체험, 학습(레슨·단어장·도전·보상·배지), 관심 종목·대장주 비교, 챗봇(chat/), 커뮤니티·판별, 오늘의 뉴스·업종 선택, 리더보드, 애널리스트 의견·관심도, 스토어·코인(store/), 버그 제보
│   ├── eval/               #   챗봇·커뮤니티 판별 평가 스크립트와 평가셋
│   └── tests/
├── frontend/               # PWA (React + Vite): 홈·단어장·도전·프로필·커뮤니티 탭, 레슨, 계정·관심 종목·대장주 비교·수료 화면, 플로팅 챗봇, 냥이 꾸미기
│   ├── src/preview/        #   관리자 웹 문제은행용 회원 화면 미리보기 (npm run build:preview → admin/question_preview/)
│   └── nginx.conf          #   배포용 정적 파일·API 프록시 설정
├── admin/                  # 관리자 웹 (Streamlit, 별도 포트): 홈, 사용자 통계, 매출, 버그 제보, 문제은행, 용어 사전, 뉴스 업로드, 회원 계정, 커뮤니티 관리, 내 계정·감사 기록
├── shared/                 # 공통 데이터·설정: 용어 사전(glossary_terms.csv), 단어 문항(word_questions/), 도전 자료 세트(challenge_sets/), 상장 규정, 꾸미기 아이템(store_items.json), 커뮤니티 금칙어·판별 설정
├── data/                   # 로컬 데이터 (git 미포함)
└── tests/                  # pipeline·admin·마이그레이션 테스트
```

## 디렉터리 담당

- 기획안 7-1의 역할 기준 (A: 데이터 기반·화면·배포, B: 분석·학습 백엔드, C: LLM·RAG·계정)

| 디렉터리 | 담당 |
|---|---|
| `pipeline/collect`, `pipeline/process` | 한도윤 (보도자료 수집은 안현우, 대장주·급변일·문항 생성은 한규호) |
| `ml/notebooks/` | 한규호 |
| `pipeline/llm`, `backend/` 챗봇 API | 안현우 |
| `backend/`, `frontend/`, `docker-compose.yml` | `backend/` 학습 API는 B, 공통 틀·계정 API는 C. `frontend/`, `docker-compose.yml`은 A |
| `docs/schema.sql`, `shared/` | **팀 전원 리뷰** |
