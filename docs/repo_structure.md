# 저장소

## 저장소 구조

```
.
├── README.md
├── .env.example            # 환경변수 목록 (값 제외)
├── docker-compose.yml      # 서비스 구성요소 정의
├── .github/                # Issue·PR 템플릿, CODEOWNERS
├── docs/                   # 요구사항, 아키텍처, 스키마, 데이터 명세, 테스트 케이스, 실험 기록
│   ├── guide/              #   과제 가이드, 평가 항목, 기획안
│   ├── 수행일지/            #   주차별 수행일지
│   └── wireframes/         #   화면 구성안
├── pipeline/               # 수집 → 정제 → LLM 처리 → 적재
│   ├── collect/            #   DART, KIND, 주가, 기업기본정보, 보도자료 수집, 뉴스 파일 적재
│   ├── process/            #   정제, 계정 매핑, 종목 기준 정보, 업종 대장주, 급변일, 실데이터 문항 생성
│   ├── llm/                #   공시 분류·요약, 단어 카드·단어 문제·문항 초안 생성, 임베딩 적재
│   └── run_all.py          #   전체 파이프라인 순차 실행
├── ml/                     # 분석
│   └── notebooks/          #   EDA, 용어 출현 빈도 분석, 급변일 기준 분석
├── backend/                # API 서버 (FastAPI 예정)
├── frontend/               # PWA: 용어 학습·단어장·도전·프로필 탭, 계정·관심 종목·대장주 비교 화면, 플로팅 챗봇, 커뮤니티 탭(심화)
├── shared/                 # 공통 스키마·설정·용어 사전·학습 콘텐츠
├── data/                   # 로컬 데이터 (git 미포함)
└── tests/
```

## 디렉터리 담당

| 디렉터리 | 담당 |
|---|---|
| `pipeline/collect`, `pipeline/process` | 데이터 파이프라인 (문항 생성 로직은 분석) |
| `ml/notebooks/` | 분석 |
| `pipeline/llm`, `backend/` 챗봇 API | LLM·RAG |
| `backend/`, `frontend/`, `docker-compose.yml` | 서비스·배포 |
| `docs/schema.sql`, `shared/` | **팀 전원 리뷰** |