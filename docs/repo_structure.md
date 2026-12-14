# 저장소

## 저장소 구조

```
.
├── README.md
├── DOCS_SUBMIT/            # 제출용 기획안·발표자료·주차별 수행일지
├── .env.example            # 환경변수 목록 (값 제외)
├── docker-compose.yml      # 서비스 구성요소 정의
├── .github/                # Issue·PR 템플릿, CODEOWNERS
├── docs/                   # 요구사항, 아키텍처, 스키마, 데이터 명세, 테스트 케이스, 실험 기록
│   ├── guide/              #   과제 가이드, 평가 항목, 기획안
│   └── wireframes/         #   화면 구성안
├── pipeline/               # 수집 → 정제 → LLM 처리 → 적재
│   ├── collect/            #   DART, KIND, 주가, 기업기본정보, 보도자료 수집, 뉴스 파일 적재, 팀원별 DB 병합(merge_dbs.py)
│   ├── process/            #   정제, 계정 매핑, 종목 기준 정보, 업종 대장주, 급변일, 실데이터 문항 생성
│   ├── llm/                #   공시 분류·요약, 단어 카드·단어 문제·문항 초안 생성, RAG 자료 임베딩 적재(rag_index.py)
│   └── run_all.py          #   전체 파이프라인 순차 실행
├── ml/                     # 분석
│   └── notebooks/          #   EDA, 용어 출현 빈도 분석, 급변일 기준 분석
├── backend/                # API 서버 (FastAPI). 현재 냥이 꾸미기 스토어·코인 API, RAG 챗봇 API(app/chat/), tests/
├── frontend/               # PWA: 학습·단어장·도전·프로필 탭, 계정·관심 종목·대장주 비교 화면, 플로팅 챗봇, 냥이 꾸미기 화면(프로필 탭에서 진입), 커뮤니티 탭(심화). React + Vite
├── admin/                  # 관리자 웹 (Streamlit, 별도 포트): 용어 사전, 회원 계정·임시 비밀번호, 커뮤니티 관리
├── shared/                 # 공통 스키마·설정·용어 사전·학습 콘텐츠, 꾸미기 아이템 목록(store_items.json)
├── data/                   # 로컬 데이터 (git 미포함)
└── tests/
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
