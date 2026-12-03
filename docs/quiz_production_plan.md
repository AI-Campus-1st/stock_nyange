# 하수·중수 문항 제작 계획 (초안)
* '학습' 탭 하수(인식 단계)·중수(이해 단계) 문항의 제작 절차, 원본 데이터 형식, DB 탑재 경로, RAG 활용 방식을 정리한 계획서
* 출제 기준은 `docs/quiz.md`, 테이블 정의는 `docs/schema.sql`, 파이프라인 단계는 `docs/tech_spec.md` 6-1을 따름

## 1. 목표와 규모

| 항목 | 목표 |
|---|---|
| 대상 용어 | `shared/glossary_terms.csv` 403행 (1장 148, 2장 114, 3장 141) 중 챕터별 자료 빈도 상위부터 |
| 1차 목표 | 레슨 약 25개 분량, 용어 약 125개, 문항 약 375개 이상 (`docs/tech_spec.md` 9장 목표치) |
| 용어당 문항 | 하수 3개 이상 + 최고 수준이 중수 이상인 용어는 중수 문항 추가 |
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
      ⑥ 임베딩: 검수 완료 문항만, source_type = 'quiz'
```

* 원본 문항 파일이 단일 원천(source of truth). DB 수정은 원본 파일 수정 후 재적재로만 반영
  * 관리자 웹의 [출제 중지]는 DB의 `reviewed`만 바꾸고, 문항 내용은 원본 파일에서 고친 뒤 재적재 (`docs/tech_spec.md` 관리자 웹 문항 신고 기준과 동일)

## 3. 단계별 작업

### ① 대상 용어 선정과 최고 수준 지정
* 챕터별로 `자료 빈도` 내림차순 정렬 후 상위부터 5개 단위(레슨 1개 분량)로 묶어 제작
* 용어마다 최고 수준(하수 / 중수 / 고수) 지정
  * 판단 기준은 `docs/quiz.md` '용어별 최고 수준' 표
  * 고수는 '도전' 탭 자료 세트 제작 시 확정하므로, 이번 작업에서는 하수 / 중수까지만 지정하고 고수 후보만 표시
* 지정 결과는 `shared/glossary_terms.csv`에 `최고 수준` 칼럼으로 추가하고 `load_raw.py glossary`로 `glossary.max_level`에 적재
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
  * 최고 수준이 중수 이상인 용어만 작성
  * `docs/quiz.md` '중수 질문 작성 기준'(중립 표현, 결과는 요인으로 표현) 적용
* 공통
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
| 용어당 개수 | 용어당 하수 문항 3개 이상 |

* 사람 검수
  * 검수자가 원본 파일에서 `reviewed`, `reviewed_by`, `reviewed_at` 기록
  * 검수 체크 항목: 정답 유일성, 도메인 지식 배제, 오답의 혼동 가능성, 해설의 사실 정확성
  * 자동 검사를 통과하지 못한 문항은 검수 대상에서 제외

### ⑤ DB 적재
* 스크립트: `pipeline/collect/load_raw.py`에 `questions` 대상 추가 (`python pipeline/collect/load_raw.py questions`)
  * 기존 `glossary` 적재와 같은 upsert 방식
* 적재 규칙
  * 키: `question_key` (예: `상한가-1`). 재적재해도 `question_id`가 바뀌지 않아 `user_words.retry_question_id`, `question_reports` 참조 유지
  * 원본 파일에서 빠진 문항은 지우지 않고 `reviewed = FALSE`로 전환 (사용자 풀이 기록 보존)
  * 원본 파일의 `reviewed`가 TRUE여도 관리자가 출제 중지한 문항은 원본 내용이 바뀌지 않았으면 FALSE 유지 (중지 사유 해결 전 자동 재개 방지)
* 칼럼 매핑

| 원본 필드 | `learn_questions` 칼럼 | 값 |
|---|---|---|
| `question_key` | `question_key` (신규) | `상한가-1` |
| - | `purpose` | `word` |
| `chapter` | `chapter_no` | 1 / 2 / 3 |
| `term`, `category` | `term`, `term_category` | (용어, 분류) |
| `level` | `level` (신규) | 하수 / 중수 |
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
  "question_key": "상한가-1",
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
  "generator": "team",
  "reviewed": false, "reviewed_by": null, "reviewed_at": null
}
```

* 검수 편의를 위해 `jsonl → xlsx` 변환 스크립트로 검수용 표를 만들 수 있음 (원천은 jsonl 유지)

## 5. 스키마 보완 (Alembic 0003)
* `docs/quiz.md`의 하수·중수 체계와 현재 `docs/schema.sql` 사이의 차이를 보완

| 대상 | 변경 | 이유 |
|---|---|---|
| `learn_questions.question_key` | `VARCHAR(60) UNIQUE` 추가 | 재적재 시 `question_id` 유지, 원본 파일과 1:1 대응 |
| `learn_questions.level` | `VARCHAR(4)` 추가, CHECK (하수 / 중수 / 고수) | 문항 난이도 기록. 진단 수준(`docs/quiz.md` 초기 레벨)과 구분 |
| `learn_questions.stage` | 주석의 값 목록에 '이해' 추가 | 중수 = 이해 단계 |
| `learn_questions.qtype` | 단어 문항 값에 `result` 추가 (주석) | 중수 결과 맞추기 |
| `glossary.max_level` | `VARCHAR(4)` 추가 | 용어별 최고 수준 |
| `public_docs.source_type` | CHECK에 `quiz` 추가 | 문항 RAG 청크 구분 |

* 함께 수정할 문서: `docs/schema.sql`, `docs/tech_spec.md`(6-2 임베딩 대상, 6-6 단어 테스트, 데이터 모델 표)

## 6. RAG 활용 설계

### 임베딩 단위와 내용
* 청크 단위: 검수 완료 문항 1개 = 청크 1개 (`chunk_index = 0`)
* 청크 본문은 문제 형식이 아닌 설명문 형식으로 재구성
  * 선택지 번호('2번은 ~')는 검색 결과만 읽어서는 뜻이 없으므로 `choice_notes`의 용어명으로 바꿔 서술

```
용어: 상한가 (Upper Limit)
분류: 주식·시장 > 매매·거래제도
용례: "신약 임상 결과 발표 직후 A제약 주가가 상한가로 직행했다."
뜻: 하루 동안 주가가 오를 수 있는 최대 한도까지 오른 가격
해설: 국내 주식시장은 하루 주가 변동 폭을 전날 종가 기준 위아래 30%로 제한 ...
혼동하기 쉬운 용어: 신고가(상장 이후 최고 가격), 목표주가(증권사가 제시하는 예상 가격), 종가(장 마감 시 마지막 체결 가격)
```

* 중수 문항 청크는 '뜻' 대신 '투자자에게 생기는 변화' 항목으로 정답 내용을 서술

### `public_docs` 칼럼 값

| 칼럼 | 값 |
|---|---|
| `source_type` | `quiz` |
| `source_key` | `question_key` |
| `chapter_no` | 문항 챕터 |
| `title` | `[학습 문항] 상한가` |
| `url` | 용례 원문 링크, 예문 문항은 서비스 내 용어 화면 경로 |
| `published_at` | 용례 원문 날짜, 예문 문항은 검수일 |
| `publisher` | 용례 원문 기관·언론사, 예문 문항은 `스톡냥이 학습 자료` |
| `metadata` | `{"question_id", "term", "category", "subcategory", "level", "qtype", "content_hash"}` |

### 동기화
* 파이프라인 11단계 `embed_documents`(`pipeline/llm`, 일 단위)에 문항 대상 추가
  * 대상: `purpose = 'word' AND reviewed = TRUE`
  * `content_hash`가 같으면 재임베딩 생략, 바뀌면 재임베딩
  * `reviewed = FALSE`로 바뀐 문항(출제 중지 포함)의 청크는 삭제

### 챗봇 사용 시 기준
* 출처 카드 유형은 [학습 자료]로 표시 (F-14)
* 용례 원문이 공시·보도자료인 경우에도 사실 근거는 원문 청크를 우선하고, 문항 청크는 개념 설명 근거로 사용 (F-15)
* 테스트 진행 중 정답 노출 방지
  * 오늘 진행 중인 테스트의 문항(`user_lesson_progress.question_ids` 중 미응답 문항)은 검색에서 `metadata.question_id`로 제외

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
* 문항 초안 작성 주체 (팀 직접 작성 / OpenAI API 배치 초안 후 검수 / Claude 대화 세션 초안 후 검수)
* 중수 문항 개수 (용어당 1개 / 용례 수와 동일하게 3개 이상)
* 원본 문항 파일 위치와 형식 (`shared/word_questions/*.jsonl` 제안)
* RAG 청크 단위 (문항 1개 = 청크 1개 / 용어 1개에 문항 해설을 묶어 청크 1개)
* DB의 `raw_news`·`raw_press_releases` 적재 현황 (용례 추출 가능 범위 확인)
