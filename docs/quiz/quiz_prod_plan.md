# 하수·중수 문항 제작 계획 (초안)
* '학습' 탭 하수(인식 단계)·중수(이해 단계) 문항의 제작 절차, 원본 데이터 형식, DB 탑재 경로, RAG 활용 방식을 정리한 계획서
* 출제 기준은 `docs/quiz/quiz.md`, 테이블 정의는 `docs/schema.sql`, 파이프라인 단계는 `docs/tech_spec.md` 6-1을 따름

## 1. 목표와 규모

| 항목 | 목표 |
|---|---|
| 대상 용어 | `shared/glossary_terms.csv`의 출제 대상(T) 481행 (1장 165, 2장 155, 3장 161) 중 챕터별 자료 빈도 상위부터 |
| 1차 목표 | 레슨 약 25개 분량, 용어 약 125개, 문항 약 375개 이상 (`docs/tech_spec.md` 9장 목표치, 중수 문항 제외 기준) |
| 용어당 문항 | 하수 3개 이상 + 최고 수준이 중수 이상인 용어는 중수 3개 이상 |
| 현재 상태 | 출제 대상 481행 전체의 문항 1,911개 작성·적재 (하수 1,443개, 중수 468개) |
| 초안 작성 | Claude 대화 세션에서 초안 작성 후 사람 검수 |
| 출제 조건 | 검수 완료 여부(`reviewed`)는 출제 조건이 아님. 출제 중지(`paused`) 문항과 검수 결과(`review_result`)가 수정 필요·폐기인 문항만 제외 |
| 추가 용도 | 검수 완료 문항을 RAG 검색 자료(`public_docs`)로 임베딩 |

## 2. 전체 흐름

```
shared/glossary_terms.csv (용어, 분류, 빈도, 최고 수준)
   │  ① 대상 용어 선정·최고 수준 지정
   ▼
DB 자료 (raw_news, raw_disclosures, raw_press_releases)
   │  ② 용례 후보 증분 추출 → learn_term_examples (주간 scan_term_examples)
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
  * 관리자 웹의 [출제 중지]는 DB의 `paused`만 바꾸고, 문항 내용은 원본 파일에서 고친 뒤 재적재 (`docs/tech_spec.md` 관리자 웹 문항 신고 기준과 동일)

## 3. 단계별 작업

### ① 대상 용어 선정과 최고 수준 지정
* 챕터별로 `자료 빈도` 내림차순 정렬 후 상위부터 5개 단위(레슨 1개 분량)로 묶어 제작
* 용어마다 최고 수준(하수 / 중수 / 고수) 지정
  * 판단 기준은 `docs/quiz/quiz.md` '용어별 최고 수준' 표
  * 고수는 '도전' 탭 자료 세트 제작 시 확정하므로, 이번 작업에서는 하수 / 중수까지만 지정하고 고수 후보만 표시
* 지정 결과는 `shared/glossary_terms.csv`의 `최고 수준` 칼럼(하수 / 중수)에 기록하고 `load_raw.py glossary`로 `glossary.max_level`에 적재
  * 칼럼이 비어 있으면 DB 값을 유지
  * 고수는 도전 자료 세트 적재 시 별도 열(`glossary.has_challenge`)에 기록
* 여러 분류에 중복된 용어(거래정지, 투자주의종목, 투자경고종목, 투자위험종목, 자기자본이익률, 시가배당률, 총자산이익률)는 (용어, 분류) 단위로 문항을 따로 작성
  * 분류마다 다른 맥락의 용례를 사용해 같은 문항이 두 분류에 중복되지 않게 함

### ② 용례 후보 추출
* 스크립트: `pipeline/process/extract_term_examples.py`. 후보는 DB 테이블 `learn_term_examples`에 쌓고 사용·탈락 이력을 유지

| 명령 | 내용 |
|---|---|
| `scan` | 후보 추출. 기본은 증분(새 자료만), `--full`이면 최근 자료부터 다시 검색. `--chapter`(생략 시 전체), `--top`, `--terms`로 대상 용어 지정 |
| `export` | 문항 작성용으로 후보를 용어별 `--per-term`개 골라 `data/processed/term_examples/<챕터>_candidates.jsonl`로 저장 (커밋 제외). 같은 용어에 이미 사용한 원문의 문장은 제외 |
| `reject` | 쓰지 않을 후보를 탈락 처리(`--reason` 필수). 탈락 후보는 다시 내보내지 않음 |

* 검색 대상과 범위

| 자료 | 테이블 | 검색 칼럼 | 출처 키 | 출처 링크 |
|---|---|---|---|---|
| 뉴스 | `raw_news` | `title`, `body_head`(본문 첫 200자) | 뉴스 식별자 | `url` |
| 공시 | `raw_disclosures` | `body` (표 행 제외) | 접수번호 | DART 원문 링크 (`rcept_no`로 생성) |
| 보도자료 | `raw_press_releases` | `body` + 첨부 추출 텍스트(`text_status = extracted`) | `<출처>:<게시물 키>` | `url` |

* 최신 자료 반영 (증분 추출)
  * 보도자료·공시는 매일, 뉴스는 적재할 때마다 늘어나므로 `run_all.py` 주간 단계 `scan_term_examples`가 전체 용어를 증분 검색
  * (용어, 분류, 출처 종류)별 마지막 검색 날짜를 `learn_example_scans`에 기록하고, 다음 검색은 그 날짜 - 7일부터
    * 7일을 겹쳐 검색하는 이유: 공시 본문처럼 목록 적재 뒤에 채워지는 자료를 놓치지 않기 위함
    * 과거 공시 본문을 한꺼번에 추출한 경우처럼 겹침 기간보다 오래된 자료가 새로 채워지면 `scan --full`로 다시 검색
  * 새로 추가된 용어는 검색 기록이 없어 최근 자료부터 검색
  * 저장 기준: (용어, 출처 종류)별로 이미 저장한 문장과 새로 찾은 문장을 함께 최근 순으로 줄 세워 상위 20개 안에 드는 새 문장만 저장. 원문 1건에서 2문장까지
    * 새 자료 없이 다시 검색하면 추가되는 후보 없음. 더 최근 자료가 들어오면 그 문장이 추가됨
    * 이미 저장한 후보는 지우지 않음 (내보낸 후보 번호로 문항을 작성하는 중에도 유지)
* 문장 규칙
  * 용어(및 대문자 영문 약어)를 포함한 완결 문장(`다.`, `음.` 등으로 끝남), 길이 20~120자
  * 제외: 기사 부속 문구(사진 설명, 기자, 전자우편 등), 표 행, 용어가 다른 단어의 일부로만 쓰인 경우(예: '주식회사'의 '주식', '토지수용'의 '지수'. 스크립트의 `PART_OF`에 용어별로 추가)
  * 한국거래소 보도자료(`source = 'krx'`)는 원문 재게시 금지 조건이 있어 제외
* 후보는 문항 작성자가 다시 골라 사용. 다른 뜻으로 쓰인 문장(예: '소비자물가지수'의 지수), 정치·인물 관련 문장, 업종 지식이 필요한 문장은 `reject`로 탈락 처리
* 용례가 3개 미만인 용어는 부족분을 예문으로 생성 (출처 링크 없음, 후보 번호 없음)
* 문항은 유효기간 없이 유지: 용례가 오래되어도 문항을 교체하지 않으며, 새 자료는 새 용어·추가 문항의 용례로 사용

### ③ 문항 초안 작성
* 하수: 질문문 없이 지문(용례 문장)만 제시 (`docs/quiz/quiz.md` 문항 양식)
  * 뜻 맞추기(`meaning`): 물을 단어를 `underline`에 지정해 밑줄로 표시. 같은 단어가 지문에 여러 번 나오면 `underline_occurrence`(1부터)로 위치 지정
  * 빈 칸 채우기(`blank`): 용례 문장의 용어를 빈칸 `(   )`으로 바꾸고 용어를 고르게 함. 정답이 하나로 정해지지 않으면 문장 수정
  * 원본 파일에 `prompt`를 두지 않음
* 중수: 결과 맞추기(`result`), 질문문(`prompt`)과 지문을 함께 제시
  * 최고 수준이 중수 이상인 용어만 작성, 용어당 3개 이상
  * 한 개념에서 효과·부작용 등 여러 결과가 나타나므로, 서로 다른 결과를 문항마다 하나씩 정답으로 설정
    * 예: 유상증자 → 기존 주주 지분율 하락(참여하지 않은 주주) / 회사 자본 증가 / 차입금 상환 시 부채비율 하락
  * `docs/quiz/quiz.md` '중수 질문 작성 기준'(중립 표현, 결과는 요인으로 표현) 적용
  * 비율 용어(예: 수익률, 자기자본이익률, 배당수익률, 최대낙폭)는 `docs/quiz/quiz.md` '비율 용어 중수 문항' 기준(계산 문항, 10% 단위 선택지) 적용
  * 가격 용어(시가·고가·저가·종가·상한가·하한가·52주 신고가·전고점)는 '가격 용어 중수 문항' 기준(자료에서 도출한 가격 지표 값을 선택지로) 적용
* 공통
  * 초안은 Claude 대화 세션에서 레슨 단위(용어 5개)로 작성하고 `generator`(작성자)에 모델 ID 기록 (`docs/quiz/quiz.md` '문항 작성자 기록')
  * 선택지 4개, 정답 위치는 용어 안에서 고르게 분산
  * 오답은 같은 하위 분류의 혼동 용어 또는 문장 맥락상 혼동할 만한 내용
  * 오답마다 '어떤 용어의 설명인지 / 왜 틀렸는지' 해설을 선택지 단위로 작성 (RAG 활용 시 필요, 6장 참고)

### ④ 자동 검사와 사람 검수
* 스크립트: `pipeline/process/word_questions.py check`. 오류가 있으면 적재하지 않고, 경고는 문항별 `auto_check`(JSONB)에 기록
  * 이 표의 항목 외에 `question_key` 형식과 챕터·분류 일치, 해설의 오답 번호(정답 번호를 오답으로 설명하지 않음)도 검사

| 검사 항목 | 기준 |
|---|---|
| 형식 | 필수 필드 존재, 선택지 4개, 정답 번호 1~4, `question_key` 중복 없음 |
| 질문문·밑줄 | 하수는 `prompt` 없음, 중수는 물음표로 끝나는 `prompt` 필수. 뜻 맞추기는 연결 용어를 포함한 `underline`이 지문에 있고, 여러 번 나오면 `underline_occurrence` 지정. 밑줄은 뜻 맞추기만 |
| 용어 연결 | (용어, 분류)가 `glossary_terms.csv`에 존재 |
| 수준 일치 | 하수는 `meaning` / `blank`, 중수는 `result`. 중수 문항의 용어는 최고 수준이 중수 이상 |
| 정답 노출 | 빈 칸 문항의 지문에 정답 용어가 그대로 남아 있지 않음. 뜻 맞추기의 정답 선택지가 지문 문장을 그대로 반복하지 않음. 선택지가 모두 가격 값인 가격 용어 문항은 제외 |
| 선택지 | 중복 선택지 없음, 정답 선택지만 유독 긴 경우 경고 (최장 선택지 길이 / 평균 길이 기준) |
| 출처 | 용례 문항은 `source_url` 필수, 예문 문항은 `source_url` 없음 |
| 문체 | 해설에 '~다' 종결 없음, 이모지 없음 |
| 용어당 개수 | 용어당 하수 문항 3개 이상, 최고 수준이 중수 이상인 용어는 중수 문항 3개 이상 |
| 비율 선택지 | 선택지가 모두 % 값인 문항은 -100~100% 범위의 10% 단위, 오답은 정답 ±20% 범위 밖의 값, + 값 2개와 - 값 2개(0% 없음). 배당수익률·금리는 1~10% 범위의 1% 단위 + 값, 오답은 정답 ±1% 범위 밖의 값. 최대낙폭은 -10~-90% 범위의 10% 단위 - 값, 오답은 정답 ±20% 범위 밖의 값 |

* 사람 검수
  * 검수자가 원본 파일에서 `reviewed`, `reviewed_by`, `reviewed_at` 기록
  * 검수 체크 항목: 정답 유일성, 도메인 지식 배제, 오답의 혼동 가능성, 해설의 사실 정확성
  * 자동 검사를 통과하지 못한 문항은 검수 대상에서 제외

### ⑤ DB 적재
* 스크립트: `pipeline/process/word_questions.py load` (자동 검사를 먼저 실행하고 오류가 없을 때만 적재)
* 적재 규칙
  * 키: `question_key` (형식 `W<챕터>-<용어>-<번호>`, 예: `W1-상한가-1`). 같은 용어가 여러 분류에 있어도 챕터로 구분. 재적재해도 `question_id`가 바뀌지 않아 `user_words.retry_question_id`, `question_reports` 참조 유지
  * 원본 파일에서 빠진 문항은 지우지 않고 출제 중지(`paused = TRUE`), `reviewed = FALSE`로 전환 (사용자 풀이 기록 보존). 원본에 다시 넣으면 관리자 웹에서 출제 재개
  * 실제 자료 용례 문항은 `source.example_id`(용례 후보 번호) 필수
    * 적재 전 검사: 후보가 있고, 용어·출처가 문항과 같고, 탈락 후보가 아니고, 다른 문항이 쓰지 않은 후보여야 함. 오류가 있으면 적재하지 않음
    * 적재 시 연결한 후보를 `used`(문항 키 기록)로 표시. 문항이 다른 용례로 바뀌면 이전 후보는 `candidate`로 되돌림
  * 검수 상태(`reviewed`, `reviewed_by`, `reviewed_at`)
    * 처음 적재하거나 내용이 바뀐 문항은 원본 파일 값 사용. 문항을 고치면 원본의 `reviewed`를 FALSE로 되돌린 뒤 다시 검수
    * 내용이 같고 DB에 검수 기록(`reviewed_at`)이 있으면 DB 값 유지. 관리자 출제 중지(`paused`)는 원본 재적재가 바꾸지 않음
    * 관리자 웹 문제은행의 검수 결과(`review_result`)는 내용이 바뀌면 NULL(다시 검수), 검수 메모(`review_note`)는 유지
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
| `prompt` (중수), `sentence` (하수) | `prompt` | 중수는 질문문. 하수는 질문문이 없으므로 지문을 그대로 저장 (화면은 하수 문항에서 `prompt`를 따로 표시하지 않음. 관리자 웹 문항 원문·RAG 청크용) |
| `sentence`, `underline`, `source` | `materials` | `{"sentence": ..., "underline": {"text", "start", "end"}, "source_type": "news/disclosure/press/example", "source_key": ..., "source_title": ..., "publisher": ..., "published_at": ..., "example_id": ...}`. `underline`은 뜻 맞추기만, `start`·`end`는 지문의 문자 위치(`end` 미포함) |
| `source.url` | `source_url` | 용례 원문 링크, 예문은 NULL |
| `choices` | `choices` | 선택지 4개 배열 |
| `answer` | `answer` | `'1'` ~ `'4'` |
| `explanation` | `explanation` | 정답 해설 + 오답 해설을 합친 화면 표시용 텍스트 |
| `choice_notes` | `evidence` | `{"choice_notes": {"2": {"term": "신고가", "note": ...}, ...}}` |
| `review_notes` (선택) | `evidence` | `{"review_notes": {"intent": 출제 의도, "discrimination": 변별력, "solver_view": 풀이 소감, "model": 작성 모델 ID}}`. 사람 검수 참고용, 적재 시 내용 비교(출제 상태 유지 판정)에서 제외 |
| `generator` | `generator` | 작성자: AI 모델 ID 또는 `admin:<관리자 아이디>` (내부 관리용) |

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
  "sentence": "신약 임상 결과 발표 직후 A제약 주가가 상한가로 직행했다.",
  "underline": "상한가",
  "source": {"type": "example", "key": null, "url": null, "title": null, "publisher": null, "published_at": null},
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

* 실제 자료 용례는 `source`에 `example_id`(export 파일의 후보 번호), `key`, `url`, `title`, `publisher`, `published_at`을 채움. 예: `{"type": "news", "example_id": 679, "key": "01100701.2026...", "url": "https://...", ...}`
* 중수 문항은 `underline` 대신 `"prompt": "다음 문장의 ...에게 생기는 변화는?"`을 둠
* 검수 편의를 위해 `jsonl → xlsx` 변환 스크립트로 검수용 표를 만들 수 있음 (원천은 jsonl 유지)

## 5. 스키마 보완 (Alembic 0004, 0005)
* 마이그레이션: `migrations/versions/0004_question_levels.py`, 설계 문서 `docs/schema.sql` 동시 반영

| 대상 | 변경 | 이유 |
|---|---|---|
| `learn_questions.question_key` | `VARCHAR(60)` 추가, UNIQUE | 재적재 시 `question_id` 유지, 원본 파일과 1:1 대응 |
| `learn_questions.level` | `VARCHAR(4)` 추가, CHECK (하수 / 중수 / 고수) | 문항 난이도 기록 |
| `learn_questions.subcategory` | `VARCHAR(30)` 추가 | 분류별 정답률 점검 (`docs/quiz/quiz.md` '운영 중 기준 조정') |
| `learn_questions.stage` | CHECK (인식 / 이해 / 적용 / 해석) 추가 | 중수 = 이해 단계 |
| `learn_questions` 난이도·단계 대응 | CHECK 추가: 하수 = 인식, 중수 = 이해, 고수 = 적용·해석 | 난이도와 단계 불일치 차단 |
| `learn_questions` 단어 문항 조건 | CHECK 추가: `purpose = 'word'`이면 `question_key`·`term`·`level`·`stage` 필수, 하수는 `meaning` / `blank`, 중수는 `result` | 적재 단계에서 형식 오류 차단 |
| `glossary.max_level` | `VARCHAR(4)` 추가, CHECK (하수 / 중수, Alembic 0029 기준) | 용어별 최고 수준. 고수 여부는 `glossary.has_challenge` (Alembic 0029) |

* 용례 후보 풀 (Alembic 0005, `migrations/versions/0005_term_examples.py`)

| 대상 | 변경 | 이유 |
|---|---|---|
| `learn_term_examples` | 테이블 추가: 용어·분류, 출처 종류·키, 문장, 원문 링크·제목·발행처·날짜, 상태(candidate / used / rejected), 사용한 문항 키(`learn_questions.question_key` 참조), 탈락 사유. (용어, 분류, 출처 종류, 출처 키, 문장) UNIQUE, `used`이면 문항 키 필수 | 새 자료가 들어와도 후보를 다시 만들지 않고 쌓으며, 사용·탈락 이력 유지 |
| `learn_example_scans` | 테이블 추가: (용어, 분류, 출처 종류)별 검색한 마지막 날짜 | 증분 추출 |

* 도전 자료 세트 관련 변경(`learn_challenge_sets.set_key` 등)은 `docs/quiz/quiz_prod_plan_high.md` 7장 기준으로 별도 마이그레이션(0006)에서 처리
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
| `chunk_index` | 문항 1개 = 청크 1개. 900자를 넘으면 여러 청크로 나눔 |
| `title` | `학습 문항: <용어>`. 자료 세트 문항은 `학습 문항: <세트 제목> <순번>번`, 실데이터 문항은 `학습 문항: <유형>` |
| `url` | `/questions/<문항 ID>` |
| `published_at` | 검수일 |
| `metadata` | `question_id`, `purpose`, `qtype`, `kind`(`question`), `content_hash` |

* 청크 본문: 문제(`prompt`. 하수는 지문, 중수는 질문문), 보기 1~4, 정답 번호와 정답 보기 글, 해설. 자료 세트 문항은 세트 자료 글을 맨 뒤에 덧붙임
* 동기화: `content_hash`가 같으면 재임베딩 생략, 출제 대상이 아닌 문항(`reviewed = FALSE` 또는 출제 중지 `paused = TRUE`)의 청크는 삭제
* 정답 노출: 문제 풀이 중에는 챗봇이 잠기므로 정답까지 적재 (`docs/tech_spec.md` 6-2)

### 문항 작성 시 RAG를 위한 기준
* 해설의 오답 설명은 '2번은 ~' 대신 보기 번호와 함께 해당 용어명을 적어, 청크만 검색돼도 뜻이 통하게 작성
  * 예: '2번 신고가는 상장 이후 최고 가격'
* 용례 문장과 해설에 용어의 영문·약어를 함께 적어 영문 질문에도 검색되게 함 (예: PER, ROE)
* `question_id`가 바뀌면 `source_key`와 출처 링크가 바뀌므로, 재적재는 반드시 `question_key` 기준 upsert로 수행

## 7. 진행 순서

| 단계 | 내용 | 산출물 |
|---|---|---|
| 0 | 스키마 보완(Alembic 0004), 문서 반영 | 마이그레이션, `schema.sql`·`tech_spec.md` 수정 |
| 1 | 파일럿: 1장 빈도 상위 5개 용어(레슨 1개)로 ①~⑥ 전 과정 시범 | 파일럿 문항 15~20개, 형식·스크립트 확정 |
| 2 | 스크립트 정리: 용례 추출(증분), 자동 검사, 적재, 임베딩 | `extract_term_examples.py scan / export / reject`, `word_questions.py check / load`, `rag_index.py questions` |
| 3 | 챕터별 확장: 레슨 단위(5개 용어)로 제작·검수 반복 | 1~3장 문항 |
| 4 | RAG 품질 확인: 학습 자료 질문 표본으로 문항 청크 검색 결과 점검 | 검색 품질 기록 (`docs/experiments.md`) |

## 8. 확인 필요 사항
* RAG 청크에 중수 문항의 지문(`materials.sentence`)·난이도·용례 출처를 넣는 `rag_docs.py` 보완 여부 (RAG 담당 C와 협의). 하수는 `prompt`에 지문이 들어가 청크에 포함되고, 중수는 질문문만 포함
