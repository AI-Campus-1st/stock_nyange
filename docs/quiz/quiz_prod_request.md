# 하수·중수 문항 제작 의뢰서
* 다른 작업 세션이 이 문서만 읽고 '학습' 탭 단어 문항(하수·중수)을 바로 제작·적재할 수 있도록 정리한 작업 지시서
* 근거 문서: 출제 기준 `docs/quiz/quiz.md`, 제작 절차·데이터 구조 `docs/quiz/quiz_prod_plan.md`, 테이블 정의 `docs/schema.sql`
* 작업 규칙은 저장소 루트 `CLAUDE.md`를 따름 (git 작업은 매번 사용자 허락, '~다' 종결 금지, 이모지 금지, 모호하면 질문)

## 1. 의뢰 내용

| 항목 | 내용 |
|---|---|
| 작업 | 용어 사전의 자료 빈도 상위 용어부터 레슨 단위(용어 5개)로 하수·중수 문항 작성, 자동 검사, DB 적재 |
| 다음 배치 | 1장 주식·시장 자료 빈도 6~10위: 시가, 체결, 매수, 종가, 조정 (1~5위 코스피·주식·지수·코스닥·상장은 파일럿으로 완료) |
| 이후 배치 | 같은 방식으로 1장 다음 순위 → 2장 금융·경제 → 3장 기업·공시. 배치마다 사용자에게 결과를 보고하고 다음 배치 진행 여부 확인 |
| 산출물 | `shared/word_questions/<챕터 파일>.jsonl`에 문항 추가, `shared/glossary_terms.csv`의 `최고 수준` 칼럼 지정, DB 적재 |
| 하지 않는 것 | 검수 확정(`reviewed = true`)은 사람이 함. RAG 임베딩(`rag_index.py`)은 OpenAI API 비용이 들므로 사용자 허락 없이 실행하지 않음 |

* 챕터 파일: 1장 `1_stock.jsonl`, 2장 `2_finance.jsonl`, 3장 `3_disclosure.jsonl` (없으면 새로 만듦)
* 다음 배치 용어 목록은 DB에서 확인 가능 (문항이 없는 용어를 자료 빈도 순으로)

```sql
SELECT g.term, g.frequency, g.max_level FROM glossary g
WHERE g.category = '주식·시장'
  AND NOT EXISTS (SELECT 1 FROM learn_questions q WHERE q.term = g.term AND q.term_category = g.category)
ORDER BY g.frequency DESC NULLS LAST LIMIT 5;
```

## 2. 작업 전 준비

### 환경
* Windows, 저장소 루트 `C:\Users\kevin\workspace\finance_final_prj`
* 브랜치: `feat/137-word-questions` (Issue #137). 다른 브랜치에서 시작하면 아래 스크립트·마이그레이션이 없으므로 사용자에게 확인
* DB: Docker의 `finance_final_prj-db-1` (pgvector/pg16, `127.0.0.1:5432`). 꺼져 있으면 사용자에게 Docker 실행 요청
* Python 가상환경: 저장소 루트 `.venv`가 없으면 생성 후 의존성 설치

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements.txt -r pipeline/requirements.txt -r admin/requirements.txt
```

* 한글 출력이 깨지면 실행 전 환경변수 `PYTHONIOENCODING=utf-8` 지정

### DB 상태 확인
* 마이그레이션이 최신이어야 함(용례 후보 풀 0005 포함): `.venv\Scripts\alembic current` → `0006 (head)`. 아니면 `.venv\Scripts\alembic upgrade head`
* 용어 사전과 챕터가 적재되어 있어야 함: 비어 있으면 `.venv\Scripts\python pipeline/collect/load_raw.py chapters glossary`
* 보도자료를 새로 적재했거나 오래 쉬었다면 용례 후보를 먼저 갱신 (3장 ②)

## 3. 작업 절차

### ① 최고 수준 지정
* 배치 용어마다 `shared/glossary_terms.csv`의 `최고 수준` 칼럼에 `하수` 또는 `중수` 기록 (고수는 도전 자료 세트에서 지정하므로 쓰지 않음)
  * 하수: 정의만 물을 수 있음
  * 중수: 용어로 인해 투자자에게 생기는 결과를 정답 하나로 물을 수 있음 (서로 다른 결과 3개 이상을 만들 수 있어야 함)
* CSV는 엑셀로 열고 저장하지 말 것 (BOM·따옴표 형식이 바뀜). 파이썬 `csv` 모듈로 해당 칸만 바꾸거나 편집기로 수정
* 수정 후 적재: `.venv\Scripts\python pipeline/collect/load_raw.py glossary`

### ② 용례 후보 갱신과 내보내기
* 후보 추출 (배치 용어만): `.venv\Scripts\python pipeline/process/extract_term_examples.py scan --chapter 1 --terms 시가 체결 매수 종가 조정`
  * 처음 검색하는 용어는 최근 자료부터, 이미 검색한 용어는 새 자료만 검색
* 용어가 다른 단어의 일부로 걸리는 경우가 보이면 `extract_term_examples.py`의 `PART_OF`에 추가하고 다시 `scan --full`
  * 이미 저장된 잘못된 후보는 `scan --full`로 지워지지 않으므로 `reject`로 탈락 처리
  * 다음 배치를 시험 검색해 확인한 사례 (2026-12-03, 시험 후보는 삭제함). `scan` 전에 `PART_OF`부터 보완 권장
    * '시가': '증시가'(증시 + 조사 '가'), '시가총액', '시가하락'(時價, 시장 가격)이 대부분. 시가(그날 처음 거래된 가격) 뜻의 문장은 드묾
    * '조정': '정책조정회의', '전환가액 조정'(공시)이 많음. 주가 조정(하락) 뜻의 문장만 사용
  * 같은 글자가 다른 뜻으로 쓰인 문장(예: 시가 = 時價)은 `PART_OF`로 거를 수 없으므로 `reject`
* 후보 내보내기: `.venv\Scripts\python pipeline/process/extract_term_examples.py export --chapter 1 --terms 시가 체결 매수 종가 조정 --per-term 12`
  * 결과: `data/processed/term_examples/1_candidates.jsonl` (줄마다 `example_id`, 출처, 문장)
* 쓰지 않을 후보(다른 뜻, 정치·특정 인물, 업종 지식 필요, 광고성)는 탈락 처리
  * `.venv\Scripts\python pipeline/process/extract_term_examples.py reject 101 102 --reason "다른 뜻으로 쓰임"`
* 실제 용례가 3개 미만이면 부족분은 예문으로 작성

### ③ 문항 작성
* 용어당 하수 3개 이상. 최고 수준이 중수인 용어는 중수 3개 이상 추가
* 용례 1개 = 문항 1개. 같은 원문(기사·공시 1건)은 한 용어에 1번만 사용
* `question_key`: `W<챕터>-<용어>-<번호>`, 번호는 용어 안에서 1부터 이어서 (하수 다음 중수 순서. 예: 매수 하수 1~3, 중수 4~6)
* 하수
  * 질문문(`prompt`) 없이 지문만 제시
  * 뜻 맞추기(`meaning`): 물을 단어를 `underline`에 지정 (연결 용어를 포함한 지문 속 표현 그대로. 예: '상장사'). 지문에 여러 번 나오면 `underline_occurrence`(1부터)
  * 빈 칸 채우기(`blank`): 지문의 용어 자리를 `(   )`(괄호 안 공백 3칸)로 바꿈. 정답은 연결 용어 자체이고, 문장 맥락으로 정답이 하나로 정해져야 함. 아니면 문장 수정
  * 하수 3개는 뜻 맞추기와 빈 칸 채우기를 섞어 구성
* 중수: 결과 맞추기(`result`)
  * `prompt`는 물음표로 끝나는 질문문. 결과 방향을 드러내지 않는 중립 표현 사용 ('무엇이 좋은가?' 대신 '어떤 변화가 생기나?')
  * 시장 상황에 따라 달라지는 결과는 단정하지 않고 요인으로 표현 ('주가가 오름' 대신 '주가 상승 요인이 됨')
  * 효과·부작용 등 서로 다른 결과를 문항마다 하나씩 정답으로 설정
  * 비율 용어(%로 나타내는 값. 예: 수익률, 자기자본이익률, 배당수익률, 최대낙폭)는 `docs/quiz/quiz.md` '비율 용어 중수 문항' 기준으로 작성
    * 지문에 매수·매도 시점의 가격이나 기간 처음·끝의 값을 제시하고 비율 값을 질문. 예문 사용 가능
    * 질문문 앞부분에 제외 조건 표시 (예: '수수료·세금·배당이 없을 때 다음 문장에서 A씨의 수익률은?'). 질문문은 물음표로 끝나야 하므로 조건을 뒤에 붙이지 않음
    * 정답은 0%가 아닌 값
    * 선택지는 -100~100% 범위의 10% 단위 값이고 + 값 2개, - 값 2개. 오답 3개는 정답 ±20% 범위를 뺀 값에서 생성 때 1회 무작위 추출(정답과 같은 부호 1개, 다른 부호 2개), 정답 위치도 무작위
    * 배당수익률·금리는 선택지 예외 적용: 1~10% 범위의 1% 단위 + 값 4개, 오답은 정답 ±1% 범위를 뺀 값에서 무작위 추출
    * 최대낙폭은 선택지 예외 적용: -10~-90% 범위의 10% 단위 - 값 4개, 오답은 정답 ±20% 범위를 뺀 값에서 무작위 추출
    * 오답이 무작위 값이므로 해설의 오답 줄과 `choice_notes`는 계산 결과와 다른 값이라는 설명으로 충분
  * 가격 용어(시가·고가·저가·종가·상한가·하한가·52주 신고가·전고점)는 `docs/quiz/quiz.md` '가격 용어 중수 문항' 기준으로 용어당 5문항 작성
    * 지문에 시각별(날짜별) 가격 예문을 제시하고 그 용어의 가격 값을 질문
    * 선택지는 같은 자료에서 도출되는 다른 가격 지표의 값 (예: 고가 문항이면 고가·저가·시가·종가)
    * 오답 해설과 `choice_notes.term`에 그 값이 가리키는 지표 이름 기록
* 선택지
  * 4개. 정답 위치는 배치 안에서 1~4번이 고르게 나오도록 분산
  * 오답은 같은 하위 분류의 혼동 용어 또는 지문 맥락상 혼동할 만한 내용
  * 정답만 눈에 띄게 길지 않게 길이를 맞춤 (자동 검사 경고 기준: 오답 평균 길이의 1.5배)
  * 정답 선택지 문장을 지문에 그대로 두지 않음
* 해설(`explanation`)
  * 첫 줄: 정답 근거. 이후 줄마다 오답 설명을 `2번은 '신고가'에 대한 설명`처럼 번호와 용어명으로 시작
  * 모든 줄을 '~음' 또는 명사로 끝냄 ('~다' 종결 금지), 이모지 금지
* `choice_notes`: 오답 번호마다 `{"term": 혼동 용어 또는 null, "note": 짧은 설명}`
* 출처(`source`)
  * 실제 용례: 내보낸 후보 줄에서 `example_id`, `key`(= `source_key`), `url`, `title`(= `source_title`), `publisher`, `published_at`을 그대로 복사. 손으로 다시 입력하지 않음
  * 예문: `{"type": "example", "key": null, "url": null, "title": null, "publisher": null, "published_at": null}` (`example_id` 없음)
  * 공시 문장 앞의 번호(예: `(12) `)처럼 문장과 관계없는 앞부분은 지문에서 지워도 됨. 출처 연결은 `example_id`로 유지
* 작성자(`generator`): 문항을 만든 주체를 기록 (`docs/quiz/quiz.md` '문항 작성자 기록')
  * AI가 작성하면 작성한 모델 ID (예: `claude-opus-5-5`). 다른 모델이면 그 모델 ID를 그대로 사용
  * 관리자가 직접 작성하면 `admin:<관리자 아이디>` (관리자 웹 로그인 아이디)
  * 내부 관리용이며 문항 화면에 표시하지 않음. 기존 문항을 고쳐도 작성자는 바꾸지 않음
  * 규칙에 맞지 않는 표기(예: `team`)는 자동 검사에서 오류
* 공통 필드: `reviewed: false`, `reviewed_by: null`, `reviewed_at: null`
* 출제 범위·도메인 지식 배제 기준(`docs/quiz/quiz.md`): 업종 지식이 있어야 풀 수 있는 문항 금지. 업종이 소재로 나오는 것은 허용

### ④ 자동 검사와 적재
* 검사: `.venv\Scripts\python pipeline/process/word_questions.py check` → `오류 0건, 경고 0건`이 될 때까지 수정
* 적재: `.venv\Scripts\python pipeline/process/word_questions.py load`
  * 용례 후보 연결 검사(후보 존재, 용어·출처 일치, 탈락·중복 사용 여부) 후 적재. 연결한 후보는 `used`로 표시됨
  * 재적재해도 문항 ID가 바뀌지 않으므로 수정 후 다시 실행하면 됨
* 확인 SQL

```sql
SELECT term, level, qtype, count(*), bool_and(reviewed) FROM learn_questions
WHERE term = ANY('{시가,체결,매수,종가,조정}') GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
```

### ⑤ 검수용 자료와 보고
* 사람 검수용으로 배치 문항을 읽기 좋게 정리한 파일을 `data/processed/term_examples/<챕터>_review.md`에 만듦 (git 제외 폴더)
  * 문항마다: 문항 키, 수준·유형, (중수) 질문문, 지문(밑줄은 `<u>…</u>`로 표시), 출처와 원문 링크, 선택지(정답 표시), 해설
* 사용자 보고: 배치 용어별 최고 수준과 판단 이유, 문항 수(하수·중수), 탈락시킨 후보와 사유, 자동 검사 결과, 확인이 필요한 문항
* git 작업(add, commit 등)은 보고 후 사용자 허락을 받은 뒤에만 진행

## 4. 원본 파일 형식
* 1줄 = 문항 1개 (JSON Lines, UTF-8). 아래는 보기 좋게 줄바꿈한 예시이며 실제 파일은 한 줄
* 하수 뜻 맞추기 (`shared/word_questions/1_stock.jsonl`의 `W1-지수-1`)

```json
{"question_key": "W1-지수-1", "chapter": 1, "category": "주식·시장", "subcategory": "지수·시장", "term": "지수",
 "level": "하수", "stage": "인식", "qtype": "meaning",
 "sentence": "투자자별로는 외국인과 기관이 각각 1조597억원, 2520억원을 순매수하며 지수 상승을 견인했다.",
 "underline": "지수",
 "source": {"type": "news", "example_id": 721, "key": "04100958.20261127154206001",
            "url": "https://www.ebn.co.kr/news/articleView.html?idxno=1733265",
            "title": "코스피, 외국인 1조원 순매수에 4915선 회복 코스닥 8%대 폭등", "publisher": "EBN", "published_at": "2026-11-27"},
 "choices": ["외국인과 기관이 하루 동안 순매수한 금액을 합친 값", "여러 종목의 가격 변화를 하나의 숫자로 나타낸 지표",
             "하루 동안 시장에서 거래된 주식의 총수량", "한 종목이 그날 마지막으로 거래된 가격"],
 "answer": 2,
 "explanation": "지수는 여러 종목의 가격 변화를 기준 시점과 비교해 하나의 숫자로 나타낸 지표로, 시장 전체 흐름을 볼 때 사용. ...\n1번은 지수를 끌어올린 원인으로 쓰인 순매수 금액\n3번은 '거래량'에 대한 설명\n4번은 '종가'에 대한 설명. ...",
 "choice_notes": {"1": {"term": "순매수", "note": "산 금액에서 판 금액을 뺀 값"},
                  "3": {"term": "거래량", "note": "하루 동안 거래된 주식 수"},
                  "4": {"term": "종가", "note": "그날 마지막으로 거래된 가격"}},
 "generator": "claude-opus-5-5", "reviewed": false, "reviewed_by": null, "reviewed_at": null}
```

* 하수 빈 칸 채우기 (`W1-상장-2`): `qtype`이 `blank`, `underline` 없음, 지문에 빈칸, 선택지는 용어

```json
{"qtype": "blank",
 "sentence": "당사 주식은 증권시장에 (   )되어 있지 않아 주주 여러분께서 보유 주식을 처분하실 방법이 제한적입니다.",
 "choices": ["공시", "상장", "배당", "등기"], "answer": 2}
```

* 중수 결과 맞추기 (`W1-상장-4`): `level` 중수, `stage` 이해, `qtype` result, `prompt` 필수, `underline` 없음

```json
{"level": "중수", "stage": "이해", "qtype": "result",
 "prompt": "다음 문장의 회사가 상장되면 이 회사 주식을 가진 투자자에게 생기는 변화는?",
 "sentence": "아리바이오는 ... 코스피 직상장을 본격 추진한다고 26일 밝혔다.",
 "choices": ["보유 주식 수가 대가 없이 늘어남", "회사로부터 투자 원금을 돌려받음",
             "거래소에서 다른 투자자와 주식을 사고팔 수 있게 됨", "주식이 채권으로 바뀌어 이자를 받게 됨"],
 "answer": 3}
```

* 필드 값 규칙

| 필드 | 값 |
|---|---|
| `chapter`·`category` | 1 주식·시장 / 2 금융·경제 / 3 기업·공시 |
| `subcategory` | `glossary_terms.csv`의 하위 분류와 같은 값 |
| `level`·`stage`·`qtype` | 하수·인식·`meaning` 또는 `blank` / 중수·이해·`result` |
| `answer` | 정답 번호 1~4 (정수) |
| `source.type` | `news` / `disclosure` / `press` / `example` |

## 5. 완료 기준 (배치 1개)
* 배치 용어 5개 모두 `최고 수준` 지정, 하수 3개 이상, 중수 대상 용어는 중수 3개 이상
* `word_questions.py check` 오류·경고 0건, `load` 성공, 확인 SQL로 문항 수 일치
* 쓰지 않은 부적합 후보는 탈락 처리, 검수용 파일 작성, 사용자 보고 완료
* 모든 문항 `reviewed = false` (검수 확정은 사람이 함)

## 6. 주의 사항
* 파일럿 문항(코스피·주식·지수·코스닥·상장)과 이미 검수 확정된 문항(`reviewed = true`)은 수정하지 않음. 수정이 필요해 보이면 사용자에게 보고
* 한 번 적재한 `question_key`는 바꾸거나 지우지 않음 (사용자 풀이 기록이 문항 ID를 참조). 문항을 빼려면 사용자와 상의
* 한국거래소 보도자료는 원문 재게시 금지 조건이 있어 용례로 쓰지 않음 (추출 단계에서 이미 제외)
* 문항은 유효기간 없이 유지. 용례가 오래되었다는 이유로 기존 문항을 교체하지 않음
* `extract_term_examples.py`·`word_questions.py`의 검사 규칙을 바꿔야 할 상황이면 바꾸기 전에 사용자에게 확인
* 모호한 판단(최고 수준, 용례 적합성, 정답 유일성)은 임의로 정하지 말고 보고 시 질문
