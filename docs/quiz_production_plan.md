# 하수·중수 문항 제작 계획 (초안)
* '학습' 탭 하수(인식 단계)·중수(이해 단계) 문항의 제작 절차, 원본 데이터 형식, DB 탑재 경로, RAG 활용 방식을 정리한 계획서
* 출제 기준은 `docs/quiz.md`, 테이블 정의는 `docs/schema.sql`, 파이프라인 단계는 `docs/tech_spec.md` 6-1을 따름

## 1. 목표와 규모

| 항목 | 목표 |
|---|---|
| 대상 용어 | `shared/glossary_terms.csv` 403행 (1장 148, 2장 114, 3장 141) 중 챕터별 자료 빈도 상위부터 |
| 1차 목표 | 레슨 약 25개 분량, 용어 약 125개, 문항 약 375개 이상 (`docs/tech_spec.md` 9장 목표치, 중수 문항 제외 기준) |
| 용어당 문항 | 하수 3개 이상 + 최고 수준이 중수 이상인 용어는 중수 3개 이상 |
| 초안 작성 | Claude 대화 세션에서 초안 작성 후 사람 검수 |
| 출제 조건 | `reviewed = TRUE`인 문항만 출제 |
| 추가 용도 | 검수 완료 문항을 RAG 검색 자료(`public_docs`)로 임베딩 |

## 2. 전체 흐름

```
shared/glossary_terms.csv (용어, 분류, 빈도, 최고 수준)
   │  ① 대상 용어 선정·최고 수준 지정
   ▼
DB 자료 (raw_news, raw_disclosures, raw_press_releases)
   │  ② 용례 후보 추출 → data/processed/term_examples/ (커밋 제외)
   ▼
문항 초안 작성 (용례 문항 + 예문 문항)
   │  ③ 원본 문항 파일 작성 → shared/word_questions/*.jsonl
   ▼
자동 검사 → 사람 검수 (원본 파일의 reviewed 표시)
   │  ④ 검사 결과는 auto_check에 기록
   ▼
learn_questions (PostgreSQL)
   │  ⑤ 적재: question_key 기준 upsert
   ▼
public_docs (pgvector)
      ⑥ 임베딩: pipeline/llm/rag_index.py questions (검수 완료 문항만)
```

* 원본 문항 파일이 단일 원천(source of truth). DB 수정은 원본 파일 수정 후 재적재로만 반영
  * 관리자 웹의 [출제 중지]는 DB의 `reviewed`만 바꾸고, 문항 내용은 원본 파일에서 고친 뒤 재적재 (`docs/tech_spec.md` 관리자 웹 문항 신고 기준과 동일)

## 3. 단계별 작업

### ① 대상 용어 선정과 최고 수준 지정
* 챕터별로 `자료 빈도` 내림차순 정렬 후 상위부터 5개 단위(레슨 1개 분량)로 묶어 제작
* 용어마다 최고 수준(하수 / 중수 / 고수) 지정
  * 판단 기준은 `docs/quiz.md` '용어별 최고 수준' 표
  * 고수는 '도전' 탭 자료 세트 제작 시 확정하므로, 이번 작업에서는 하수 / 중수까지만 지정하고 고수 후보만 표시
* 지정 결과는 `shared/glossary_terms.csv`에 `최고 수준` 칼럼(하수 / 중수)으로 추가하고 `load_raw.py glossary`로 `glossary.max_level`에 적재
  * 칼럼이 비어 있으면 DB 값을 유지하고, DB 값이 고수면 CSV 값으로 낮추지 않음
* 여러 분류에 중복된 용어(거래정지, 투자주의종목, 투자경고종목, 투자위험종목, 자기자본이익률, 시가배당률, 총자산이익률)는 (용어, 분류) 단위로 문항을 따로 작성
  * 분류마다 다른 맥락의 용례를 사용해 같은 문항이 두 분류에 중복되지 않게 함

### ② 용례 후보 추출
* 스크립트: `pipeline/process/extract_term_examples.py` (신규)
* 검색 대상과 범위

| 자료 | 테이블 | 검색 칼럼 | 출처 링크 |
|---|---|---|---|
| 뉴스 | `raw_news` | `title`, `body_head`(본문 첫 200자) | `url` |
| 공시 | `raw_disclosures` | `report_nm`, `body` | DART 원문 링크 (`rcept_no`로 생성) |
| 보도자료 | `raw_press_releases` | `title`, `body` | `url` |

* 처리 순서
  * 용어(및 영문·약어)를 포함한 문장을 문장 단위로 분리해 후보 추출
  * 제외: 용어가 다른 뜻으로 쓰인 문장, 업종 도메인 지식이 있어야 이해되는 문장, 개인 이름이 들어간 문장
  * 한국거래소 보도자료(`source = 'krx'`)는 원문 재게시 금지 조건이 있어 용례 후보에서 제외
  * 용어당 후보 10개 이내로 보관 (출처 종류가 겹치지 않게 우선 선택)
* 출력: `data/processed/term_examples/<챕터>.jsonl` (작업용 중간 파일, 커밋 제외)
* 용례가 3개 미만인 용어는 부족분을 예문으로 생성 (출처 링크 없음)

### ③ 문항 초안 작성
* 하수: 유형별 배분
  * 뜻 맞추기(`meaning`): 용례 문장 속 용어의 뜻을 질문
  * 빈 칸 채우기(`blank`): 용례 문장의 용어를 빈 칸으로 바꾸고 용어를 고르게 함. 정답이 하나로 정해지지 않으면 문장 수정
* 중수: 결과 맞추기(`result`)
  * 최고 수준이 중수 이상인 용어만 작성, 용어당 3개 이상
  * 한 개념에서 효과·부작용 등 여러 결과가 나타나므로, 서로 다른 결과를 문항마다 하나씩 정답으로 설정
    * 예: 유상증자 → 기존 주주 지분율 하락(참여하지 않은 주주) / 회사 자본 증가 / 차입금 상환 시 부채비율 하락
    * 한 문항의 선택지에 다른 중수 문항의 정답(같은 용어의 다른 결과)이 오답으로 들어가지 않게 구성
  * `docs/quiz.md` '중수 질문 작성 기준'(중립 표현, 결과는 요인으로 표현) 적용
* 공통
  * 초안은 Claude 대화 세션에서 레슨 단위(용어 5개)로 작성하고 `generator`에 모델명 기록
  * 선택지 4개, 정답 위치는 용어 안에서 고르게 분산
  * 오답은 같은 하위 분류의 혼동 용어 또는 문장 맥락상 혼동할 만한 내용
  * 오답마다 '어떤 용어의 설명인지 / 왜 틀렸는지' 해설을 선택지 단위로 작성 (RAG 활용 시 필요, 6장 참고)

### ④ 자동 검사와 사람 검수
* 스크립트: `pipeline/process/check_word_questions.py` (신규). 결과는 문항별 `auto_check`(JSONB)로 기록

| 검사 항목 | 기준 |
|---|---|
| 형식 | 필수 필드 존재, 선택지 4개, 정답 번호 1~4, `question_key` 중복 없음 |
| 용어 연결 | (용어, 분류)가 `glossary_terms.csv`에 존재 |
| 수준 일치 | 하수는 `meaning` / `blank`, 중수는 `result`. 중수 문항의 용어는 최고 수준이 중수 이상 |
| 정답 노출 | 빈 칸 문항의 지문에 정답 용어가 그대로 남아 있지 않음. 뜻 맞추기의 정답 선택지가 지문 문장을 그대로 반복하지 않음 |
| 선택지 | 중복 선택지 없음, 정답 선택지만 유독 긴 경우 경고 (최장 선택지 길이 / 평균 길이 기준) |
| 출처 | 용례 문항은 `source_url` 필수, 예문 문항은 `source_url` 없음 |
| 문체 | 해설에 '~다' 종결 없음, 이모지 없음 |
| 용어당 개수 | 용어당 하수 문항 3개 이상, 최고 수준이 중수 이상인 용어는 중수 문항 3개 이상 |
| 중수 정답 중복 | 같은 용어의 중수 문항끼리 정답 내용이 겹치지 않음 |

* 사람 검수
  * 검수자가 원본 파일에서 `reviewed`, `reviewed_by`, `reviewed_at` 기록
  * 검수 체크 항목: 정답 유일성, 도메인 지식 배제, 오답의 혼동 가능성, 해설의 사실 정확성
  * 자동 검사를 통과하지 못한 문항은 검수 대상에서 제외

### ⑤ DB 적재
* 스크립트: `pipeline/collect/load_raw.py`에 `questions` 대상 추가 (`python pipeline/collect/load_raw.py questions`)
  * 기존 `glossary` 적재와 같은 upsert 방식
* 적재 규칙
  * 키: `question_key` (형식 `W<챕터>-<용어>-<번호>`, 예: `W1-상한가-1`). 같은 용어가 여러 분류에 있어도 챕터로 구분. 재적재해도 `question_id`가 바뀌지 않아 `user_words.retry_question_id`, `question_reports` 참조 유지
  * 원본 파일에서 빠진 문항은 지우지 않고 `reviewed = FALSE`로 전환 (사용자 풀이 기록 보존)
  * 원본 파일의 `reviewed`가 TRUE여도 관리자가 출제 중지한 문항은 원본 내용이 바뀌지 않았으면 FALSE 유지 (중지 사유 해결 전 자동 재개 방지)
* 칼럼 매핑

| 원본 필드 | `learn_questions` 칼럼 | 값 |
|---|---|---|
| `question_key` | `question_key` | `W1-상한가-1` |
| - | `purpose` | `word` |
| `chapter` | `chapter_no` | 1 / 2 / 3 |
| `term`, `category` | `term`, `term_category` | (용어, 분류) |
| `subcategory` | `subcategory` | 하위 분류 |
| `level` | `level` | 하수 / 중수 |
| `stage` | `stage` | 인식 / 이해 |
| `qtype` | `qtype` | `meaning` / `blank` / `result` |
| `prompt` | `prompt` | 질문 문장 |
| `sentence`, `source` | `materials` | `{"sentence": ..., "source_type": "news/disclosure/press/example", "source_title": ..., "published_at": ...}` |
| `source.url` | `source_url` | 용례 원문 링크, 예문은 NULL |
| `choices` | `choices` | 선택지 4개 배열 |
| `answer` | `answer` | `'1'` ~ `'4'` |
| `explanation` | `explanation` | 정답 해설 + 오답 해설을 합친 화면 표시용 텍스트 |
| `choice_notes` | `evidence` | `{"choice_notes": {"2": {"term": "신고가", "note": ...}, ...}}` |
| `generator` | `generator` | `team` 또는 LLM 모델명 |

### ⑥ RAG 임베딩
* 6장 참고

## 4. 원본 문항 파일 형식
* 경로: `shared/word_questions/1_stock.jsonl`, `2_finance.jsonl`, `3_disclosure.jsonl` (챕터별 1파일, 1줄 = 문항 1개)
  * `shared/`는 팀 전원 리뷰 대상이므로 PR 단위로 검수 이력 관리
* 예시 (가독성을 위해 줄바꿈, 실제 파일은 1줄)

```json
{
  "question_key": "W1-상한가-1",
  "chapter": 1, "category": "주식·시장", "subcategory": "매매·거래제도", "term": "상한가",
  "level": "하수", "stage": "인식", "qtype": "meaning",
  "prompt": "다음 문장에서 '상한가'는 무엇을 뜻하나?",
  "sentence": "신약 임상 결과 발표 직후 A제약 주가가 상한가로 직행했다.",
  "source": {"type": "example", "url": null, "title": null, "published_at": null},
  "choices": ["하루 동안 주가가 오를 수 있는 최대 한도까지 오른 가격", "해당 종목이 상장 이후 기록한 가장 높은 가격",
              "증권사가 제시한 향후 목표 주가", "장 마감 직전에 마지막으로 체결된 가격"],
  "answer": 1,
  "explanation": "국내 주식시장은 하루 주가 변동 폭을 전날 종가 기준 위아래 30%로 제한 ...",
  "choice_notes": {"2": {"term": "신고가", "note": "상장 이후 최고 가격"},
                   "3": {"term": "목표주가", "note": "증권사가 제시하는 예상 가격"},
                   "4": {"term": "종가", "note": "장 마감 시 마지막 체결 가격"}},
  "generator": "claude-opus-5-5",
  "reviewed": false, "reviewed_by": null, "reviewed_at": null
}
```

* 검수 편의를 위해 `jsonl → xlsx` 변환 스크립트로 검수용 표를 만들 수 있음 (원천은 jsonl 유지)

## 5. 스키마 보완 (Alembic 0003)
* 마이그레이션: `migrations/versions/0003_question_levels.py`, 설계 문서 `docs/schema.sql` 동시 반영

| 대상 | 변경 | 이유 |
|---|---|---|
| `learn_questions.question_key` | `VARCHAR(60)` 추가, UNIQUE | 재적재 시 `question_id` 유지, 원본 파일과 1:1 대응 |
| `learn_questions.level` | `VARCHAR(4)` 추가, CHECK (하수 / 중수 / 고수) | 문항 난이도 기록. 진단 수준(`docs/quiz.md` 초기 레벨)과 구분 |
| `learn_questions.subcategory` | `VARCHAR(30)` 추가 | 분류별 정답률 점검 (`docs/quiz.md` '운영 중 기준 조정') |
| `learn_questions.stage` | CHECK (인식 / 이해 / 적용 / 해석) 추가 | 중수 = 이해 단계 |
| `learn_questions` 난이도·단계 대응 | CHECK 추가: 하수 = 인식, 중수 = 이해, 고수 = 적용·해석 | 난이도와 단계 불일치 차단 |
| `learn_questions` 단어 문항 조건 | CHECK 추가: `purpose = 'word'`이면 `question_key`·`term`·`level`·`stage` 필수, 하수는 `meaning` / `blank`, 중수는 `result` | 적재 단계에서 형식 오류 차단 |
| `glossary.max_level` | `VARCHAR(4)` 추가, CHECK (하수 / 중수 / 고수) | 용어별 최고 수준 |

* 도전 자료 세트 관련 변경(`learn_challenge_sets.set_key` 등)은 `docs/quiz_challenge_production_plan.md` 7장 기준으로 별도 마이그레이션(0004)에서 처리
* `public_docs`는 변경 없음 (6장 참고)

## 6. RAG 활용

### 현재 구현 (`pipeline/llm/rag_docs.py`, `rag_index.py`)
* 실행: `python pipeline/llm/rag_index.py questions`
* 대상: `learn_questions` 중 `reviewed = TRUE`
* `public_docs` 저장값

| 칼럼 | 값 |
|---|---|
| `source_type` | `lesson` (챗봇 출처 카드 [학습 자료]) |
| `source_key` | `question:<문항 ID>` |
| `chunk_index` | 문항 1개 = 청크 1개 |
| `title` | `학습 문항: <용어>` |
| `url` | `/questions/<문항 ID>` |
| `published_at` | 검수일 |
| `metadata` | `question_id`, `purpose`, `qtype`, `content_hash` |

* 청크 본문: 문제, 보기 1~4, 정답 번호, 해설
* 동기화: `content_hash`가 같으면 재임베딩 생략, 출제 중지(`reviewed = FALSE`)된 문항의 청크는 삭제
* 정답 노출: 문제 풀이 중에는 챗봇이 잠기므로 정답까지 적재 (`docs/tech_spec.md` 6-2)

### 문항 작성 시 RAG를 위한 기준
* 해설의 오답 설명은 '2번은 ~' 대신 보기 번호와 함께 해당 용어명을 적어, 청크만 검색돼도 뜻이 통하게 작성
  * 예: '2번 신고가는 상장 이후 최고 가격'
* 용례 문장과 해설에 용어의 영문·약어를 함께 적어 영문 질문에도 검색되게 함 (예: PER, ROE)
* `question_id`가 바뀌면 `source_key`와 출처 링크가 바뀌므로, 재적재는 반드시 `question_key` 기준 upsert로 수행

## 7. 진행 순서

| 단계 | 내용 | 산출물 |
|---|---|---|
| 0 | 스키마 보완(Alembic 0003), 문서 반영 | 마이그레이션, `schema.sql`·`tech_spec.md` 수정 |
| 1 | 파일럿: 1장 빈도 상위 5개 용어(레슨 1개)로 ①~⑥ 전 과정 시범 | 파일럿 문항 15~20개, 형식·스크립트 확정 |
| 2 | 스크립트 정리: 용례 추출, 자동 검사, 적재, 임베딩 | `extract_term_examples.py`, `check_word_questions.py`, `load_raw.py questions` |
| 3 | 챕터별 확장: 레슨 단위(5개 용어)로 제작·검수 반복 | 1~3장 문항 |
| 4 | 진단 세트 선별: 검수 완료 하수 6 + 중수 4, 분류 균형 | 진단 문항 10개 고정 세트 |
| 5 | RAG 품질 확인: 학습 자료 질문 표본으로 문항 청크 검색 결과 점검 | 검색 품질 기록 (`docs/experiments.md`) |

## 8. 확인 필요 사항
* DB의 `raw_news`·`raw_press_releases` 적재 현황 (용례 추출 가능 범위 확인)
* RAG 청크에 문항의 용어·난이도·용례 출처를 넣는 `rag_docs.py` 보완 여부 (RAG 담당 C와 협의)
