# 서버 DB 공시 항목 표 반영 작업 명세서

- 대상: 서버 DB(`10.10.0.160`)에 공시 항목 표 검색 문서(`disclosure_tables`)를 적재하는 팀원
- 관련: Issue #327, PR #340 (선행 PR #316)
- 상태: 서버 DB 반영 완료. 2026-12-22 조회 기준 `:table` 문서 38,165건, 청크 65,050개. 아래 절차는 다시 적재할 때의 기준
- 작업 내용: 공시마다 번호 항목 표(1. 신주의 종류와 수 … 6. 신주 발행가액 …)만 모은 청크를 임베딩해 `public_docs`에 추가
- 스키마 변경 없음 (마이그레이션 없음, 리비전 그대로)
- 로컬 DB 시험 결과: 공시 38,123건에서 청크 64,965개 적재, 오류 없음, 기존 공시 청크 255,847개 유지

## 0. 시작 조건 (모두 충족해야 시작)

| 조건 | 확인 방법 |
|---|---|
| PR #316, #340이 `develop`에 merge됨 | GitHub PR 상태 |
| 작업할 PC의 저장소가 merge 후 `develop` 최신 상태 | `git checkout develop` → `git pull` → `git log --oneline -5`에 #340 커밋 포함 |
| 서버에서 돌아가는 백엔드·파이프라인 코드도 #340 이후 버전으로 배포됨 | 배포 담당자에게 확인 |
| 담당자(안현우)의 서버 DB 쓰기 승인 (규칙 9) | 승인 메시지 |

- 배포 전 이전 코드로 `rag_index.py disclosures`를 실행하면 새로 넣은 `:table` 문서를 "자료에서 빠진 문서"로 보고 삭제함. 반드시 코드 배포 후 진행

## 1. 실행 환경 준비

1. 저장소 루트의 `.env`를 서버 DB 접속값으로 설정
   - `POSTGRES_HOST=10.10.0.160`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
   - `OPENAI_API_KEY` (임베딩 호출용)
   - `RAG_EMBED_MODEL`은 비워 둠 (기본값 `text-embedding-3-small`, 기존 청크와 같은 모델이어야 함)
2. 파이프라인 패키지 설치: `pip install -r pipeline/requirements.txt`
3. 작업 뒤 `.env`를 원래 값(로컬 DB)으로 되돌릴 것. 되돌리지 않으면 이후 로컬 시험이 서버 DB에 쓰게 됨

## 2. 사전 점검 (읽기 전용)

서버 DB에서 아래 SQL을 실행해 결과를 기록함

```sql
SELECT version_num FROM alembic_version;                                     -- 0013 이상
SELECT source_type, count(*) FROM public_docs GROUP BY 1 ORDER BY 1;         -- disclosure 255,847 / lesson 649 / press 42,057 (12-10 기준)
SELECT count(*) FROM public_docs WHERE source_key LIKE '%:table';            -- 0 (아직 반영 전)
SELECT count(*), max(rcept_dt) FROM raw_disclosures;                         -- 619,829 / 2026-12-02 (12-10 기준)
SELECT pg_size_pretty(pg_database_size(current_database()));                  -- 약 9 GB (12-10 기준)
```

- `:table` 수가 0이 아니면 누가 이미 반영한 것일 수 있음. 진행하지 말고 담당자에게 알림
- 공시 원문 수가 12-10 기준보다 많으면 그 뒤 새 공시가 수집된 것. 그대로 진행해도 됨 (새 공시의 항목 표도 함께 적재)
- 서버 디스크 여유가 2 GB 이상인지 서버 관리자에게 확인 (적재 후 DB 약 1 GB 증가 예상, 벡터 인덱스 포함)

## 3. 적재 대상 확인 (API 호출·DB 쓰기 없음)

```bash
python pipeline/llm/rag_index.py disclosure_tables --dry-run
```

- 예상 출력: `disclosure_tables: 문서 38123개 중 새로 임베딩 38123개 (청크 64965개, 49,362,799자)`
- 새 공시가 수집됐으면 숫자가 조금 더 클 수 있음. 크게 다르면(예: 2배 이상, 0개) 멈추고 담당자에게 알림

## 4. 적재 실행 (서버 DB 쓰기)

```bash
python pipeline/llm/rag_index.py disclosure_tables
```

- 소요 시간: 로컬 기준 약 20분
- 임베딩 대상: 약 4,900만 자 (OpenAI 비용 발생)
- 진행 로그: 200문서마다 `disclosure_tables: 200/38123` 형식으로 출력
- 중간에 멈춰도 저장한 문서는 남음. 같은 명령을 다시 실행하면 이미 적재한 문서는 건너뛰고 나머지만 적재
- 실행 중 같은 DB에 다른 `rag_index.py` 작업을 동시에 실행하지 않음

## 5. 결과 확인

```sql
SELECT count(*), count(DISTINCT source_key) FROM public_docs WHERE source_key LIKE '%:table';   -- 64,965 / 38,123 (3단계 숫자와 같아야 함)
SELECT count(*) FROM public_docs WHERE source_type = 'disclosure' AND source_key NOT LIKE '%:table';  -- 255,847 (기존 청크 유지)
SELECT left(content, 300) FROM public_docs WHERE source_key = '20260210000592:table';             -- 탑런토탈솔루션 유상증자 항목 표
ANALYZE public_docs;                                                                                -- 검색 계획용 통계 갱신
```

- 마지막 예시에 `6. 신주 발행가액 > 기타주식 (원) | 5,009` 줄이 보이면 정상

## 6. 챗봇 동작 확인

서비스 챗봇에 아래 질문을 입력해 답과 출처를 확인함

| 질문 | 기대 답 |
|---|---|
| 탑런토탈솔루션 가장 최근 유상증자 결정 공시에서 신주 발행가액은 얼마야? | 5,009원 (2026-02-10 공시) |
| 에피바이오텍 가장 최근 유상증자 결정 공시에서 신주 발행가액은 얼마야? | 16,000원 (2025-04-16 공시) |

- 반영 전에는 두 질문 모두 "정확한 정보를 찾아볼 수 없다" 무응답이었음

## 7. 결과 보고

담당자에게 아래 내용을 보고함

- 실행 일시, 실행한 사람
- 2단계 사전 점검 값과 5단계 결과 확인 값
- 3단계 dry-run 숫자와 4단계 마지막 로그(`disclosure_tables: 완료`)
- 오류 메시지가 있었으면 전문
- 6단계 챗봇 답변 결과

## 8. 되돌리기 (문제가 생긴 경우)

항목 표 문서만 지우면 반영 전 상태로 돌아감. 기존 공시·보도자료 청크는 건드리지 않음

```sql
DELETE FROM public_docs WHERE source_key LIKE '%:table';
VACUUM (ANALYZE, PARALLEL 0) public_docs;   -- 지운 공간 정리. PARALLEL 0은 DB 컨테이너 공유 메모리 부족 오류 방지
```

- 삭제는 담당자 승인 후 실행

## 9. 이후 정기 적재

- `run_all.py --schedule daily`의 `embed_documents` 단계가 `disclosure_tables`를 포함한 모든 종류를 매일 임베딩하므로 따로 실행하지 않아도 됨
- 공시 문서만 손으로 다시 임베딩할 때는 두 종류를 함께 실행
  - `python pipeline/llm/rag_index.py disclosures disclosure_tables`
- 바뀐 문서만 다시 임베딩하므로 두 번째 실행부터는 새 공시분만 처리
