# 고수 문항 제작 계획 (초안)
* '도전' 탭 고수(적용·해석 단계) 문항, 즉 자료 세트(실제 자료 1건 + 문항 3~5개)의 설계 기준, 제작 절차, 원본 데이터 형식, DB 탑재 경로를 정리한 계획서
* 출제 기준은 `docs/quiz/quiz.md`의 '문항 난이도'와 ''도전' 탭', 테이블 정의는 `docs/schema.sql`(`learn_challenge_sets`, `learn_questions`), 출제 규칙은 `docs/tech_spec.md` 6-6 도전(F-44)을 따름
* 하수·중수 문항 제작 계획은 `docs/quiz/quiz_prod_plan.md`를 따르며, 스키마 보완과 적재 방식은 그 계획과 맞춤
* 파이프라인이 템플릿으로 자동 생성하는 실데이터 문항(F-36, `docs/tech_spec.md` 6-7)은 이 계획의 범위에서 제외하며 `docs/quiz/quiz_pipeline_spec.md`를 따름

## 1. 목표와 규모

| 항목 | 목표 |
|---|---|
| 대상 | '도전' 탭 자료 세트 (`learn_challenge_sets` + `purpose = 'challenge'` 세트 문항) |
| 1차 목표 | 하위 분류별 자료 세트 5개 (챕터 분류의 하위 분류마다), 세트당 3~5문항 |
| 자료 선정 순서 | 공시: 최신 거래일 시가총액이 큰 회사 순서. 보도자료: 최신순 (5장 ①) |
| 현재 상태 | 3장 하위 분류 4개 × 5세트 = 20세트(60문항) 제작, 검수 대기. 파일럿 2세트(C3-001, C3-002, 시가총액 순 선정 전 제작)는 유지해 3장 22세트, 자본 변동은 7세트. 1장·2장은 보도자료 탑재 후 제작 |
| 세트 구성 | 실제 자료 1건 + 문항 3~5개 (`docs/quiz/quiz.md`) |
| 출제 조건 | 세트 `reviewed = TRUE`이고 세트 안 검수 완료 문항이 3개 이상 |
| 연계 | 검수 완료 세트의 선수 용어를 용어별 최고 수준 '고수'로 확정 (`docs/quiz/quiz.md` '용어별 최고 수준') |

## 2. 전체 흐름

```
DB 자료 (raw_disclosures, raw_press_releases) + mart_disclosure_labels
   │  ① 자료 후보 선정 → data/processed/challenge_sources/ (커밋 제외)
   ▼
자료 발췌 (원문 문단 그대로, 생략은 '(중략)' 표시)
   │  ② 세트 자료 확정: 출처 링크·기준일·발행 기관 기록
   ▼
문항 설계 (선수 용어 지정 → 문항 패턴 배분 → 문항·선택지·해설 작성)
   │  ③ 원본 세트 파일 작성 → shared/challenge_sets/*.jsonl
   ▼
자동 검사 → 사람 검수 (원본 파일의 reviewed 표시)
   │  ④ 검사 결과는 auto_check에 기록
   ▼
learn_challenge_sets + learn_questions (PostgreSQL)
   │  ⑤ 적재: set_key, question_key 기준 upsert
   ▼
glossary.max_level 갱신
      ⑥ 검수 완료 세트의 선수 용어를 '고수'로 확정
```

* 원본 세트 파일이 단일 원천(source of truth). 하수·중수 문항(`docs/quiz/quiz_prod_plan.md`)과 같은 원칙으로 DB 수정은 원본 파일 수정 후 재적재로만 반영
* 관리자 웹의 [출제 중지]는 문항의 `paused`만 바꾸고, 내용 수정은 원본 파일에서 처리

## 3. 자료 선정 기준

### 사용 가능 자료
* 자료 화면에 원문 문단을 그대로 게재하므로 출처별 이용 조건(`docs/data_spec.md` 1-4)에서 원문 게재가 가능한 자료만 사용

| 자료 | 테이블 | 원문 게재 | 사용 여부 | 주 사용 챕터 |
|---|---|---|---|---|
| DART 공시 | `raw_disclosures` (`body`) | 가능 (공시 원문, 출처 표시) | 사용 | 3장 |
| 금융위원회 보도자료 | `raw_press_releases` (`source = 'fsc'`) | 비상업 자유이용, 출처 표시 | 사용 | 1장·2장 |
| 정책브리핑 보도자료 | `raw_press_releases` (`source = 'korea_kr'`) | 공공누리 제1유형, 출처 표시 | 사용 | 2장 |
| 금융감독원 보도자료·소비자경보 | `raw_press_releases` (`source = 'fss'`, `'fss_alert'`) | 비영리, 출처 표시, 링크 시 통지 필요 | 통지 절차 확인 후 사용 | 1장·2장 |
| 한국거래소 보도자료 | `raw_press_releases` (`source = 'krx'`) | 사전 동의 없는 복제·배포 금지 | 제외 | - |
| 빅카인즈 뉴스 | `raw_news` | 본문 인용은 저작권 구매 필요, 본문은 첫 200자만 보관 | 제외 | - |

* `docs/quiz/quiz.md`의 '뉴스나 공시의 특정 문단' 중 뉴스는 위 조건 때문에 현재 사용할 수 없음 (10장 확인 필요 사항)

### 자료 조건
* 업종 도메인 지식 배제: 자료를 읽고 문항을 푸는 데 업종 지식이 필요하지 않을 것. 업종이 소재로 등장하는 것은 허용 (`docs/quiz/quiz.md` '출제 범위 및 분류')
* 용어 밀도: 출제 범위 용어(`shared/glossary_terms.csv`) 중 서로 다른 용어가 3개 이상 등장
* 자기완결성: 발췌 문단만으로 상황(무엇을, 왜, 결과가 어떤지)을 파악할 수 있을 것
* 확정된 사실: 결정·시행·집계가 끝난 내용. 전망·예측만 담긴 문단은 제외
* 기간: 공시는 최근 5년(`docs/data_spec.md` 2장 실데이터 문항 사례 기간), 보도자료는 수집 범위인 최근 5년
* 제외: 원 공시와 내용이 거의 같은 정정 공시, 개인 이름이 핵심인 자료, 상장폐지 진행 중 종목처럼 특정 종목의 매매 판단으로 오해될 소지가 큰 자료

### 챕터별 자료 예시

| 챕터 | 자료 예시 | 활용 용어 예시 |
|---|---|---|
| 1장 주식 | 공매도 제도 변경, 가격제한폭·거래제도 개편 관련 금융위 보도자료 | 공매도, 가격제한폭, 거래정지 |
| 2장 금융 | 기준금리 결정 관련 보도자료, 가계대출·금리 관련 금융위·금감원 보도자료 | 기준금리, 가산금리, 변동금리 |
| 3장 공시 | 유상증자·무상증자·전환사채 발행·자기주식 취득 결정 공시 | 유상증자, 지분 희석, 발행가액, 차입금 |

### 발췌 규칙
* 원문 문장을 수정하지 않고 그대로 사용. 문단 사이를 생략할 때는 '(중략)' 표시
* 분량: 공백 포함 300~800자 (제안). 모바일 화면 상단 고정 영역에서 스크롤 2회 이내
* 공시의 표 항목은 '항목: 값' 목록 형식으로 옮기되 항목명과 값은 원문 그대로 유지 (`passage_format = 'list'`)
* 자료 아래에 출처 링크, 자료 기준일(공시 접수일·보도자료 등록일), 발행 기관 표시
  * DART 링크: `https://dart.fss.or.kr/dsaf001/main.do?rcpNo=<rcept_no>`
  * 보도자료 링크: `raw_press_releases.url`

## 4. 문항 설계 기준

### 단계 구분
* 고수 문항은 적용 단계와 해석 단계로 구분하고 문항마다 하나를 지정 (`learn_questions.stage`)

| 단계 | 정의 | 판단 기준 |
|---|---|---|
| 해석 | 자료에 적힌 상황의 원인·근거·의미를 찾음 | 정답이 자료 속 문장이나 사실에서 직접 도출됨 |
| 적용 | 용어의 개념을 자료 속 구체적인 수치·조건에 대입해 결과를 판단 | 정답을 고르려면 자료 밖의 용어 개념(선수 용어)이 함께 필요함 |

### 문항 패턴
* 문항마다 아래 패턴 중 하나를 지정해 세트 안 질문이 한쪽으로 몰리지 않게 함

| 패턴 (`pattern`) | 단계 | 묻는 것 | 질문 예시 (`docs/quiz/quiz.md` 예시 기준) |
|---|---|---|---|
| 원인 파악 (`cause`) | 해석 | 자료 속 결과의 원인 | 지문에서 공시 다음 날 주가가 하락한 원인으로 볼 수 있는 것은? |
| 근거 찾기 (`basis`) | 해석 | 자료 속 평가·판단의 근거 | 증권가가 '투자 심리를 위축시켰다'고 평가한 근거로 가장 적절한 것은? |
| 의미 파악 (`meaning`) | 해석 | 자료 속 조치·표현이 보여 주는 상황 | 자료에서 차입금 상환에 자금을 쓴다는 것은 회사의 어떤 상황을 보여 주나? |
| 방향 판단 (`direction`) | 적용 | 개념을 자료 수치에 대입한 증감·대소·유무 | 이 유상증자에 참여하지 않은 주주의 지분율은 어떻게 되나? |
| 목적·이유 (`purpose`) | 적용 | 자료 속 조건이 정해진 이유를 개념으로 설명 | 예정 발행가를 기준주가보다 낮게 정한 이유로 가장 적절한 것은? |

### 세트 구성 규칙
* 문항 수 3~5개, 해석·적용 단계 각 1개 이상 포함 (제안)
* 같은 패턴은 세트 안에서 최대 2개
* 문항 순서는 자료의 서술 흐름을 따름 (`set_seq`)
* 문항 간 정답 노출 금지: 앞뒤 문항의 질문이나 선택지에서 다른 문항의 정답을 알 수 없게 작성
* 문항마다 분류(3개 분류 > 하위 분류) 지정. 세트 안 문항이 2개 이상의 하위 분류를 다루도록 구성 (제안)
* 정답 위치는 세트 안에서 같은 번호가 반복되지 않게 분산

### 선택지 규칙
* 선택지 4개, 문항별 선택지 4개의 글자 수 합계 150자 미만 (`docs/quiz/quiz.md`, 공백 포함 기준으로 제안)
* 오답 구성
  * 자료와 반대되는 내용 (예: 발행가가 기준주가보다 높게 정해짐)
  * 용어를 잘못 이해한 경우 (예: 유상증자로 회사의 부채가 늘어남)
  * 자료에 나오지 않는 내용 (예: 한국은행이 기준금리를 인상함)
* 오답마다 '어떤 오개념·어떤 자료 내용과 어긋나는지'를 선택지 단위 해설로 작성 (`choice_notes`)

### 수치 규칙
* 자료, 문항, 선택지에 수치 포함 가능
* 정확한 수치를 묻지 않고 대소관계, 증감, 유무 여부만 확인 (`docs/quiz/quiz.md`)
  * 예: '지분율은 몇 %가 되나?'(금지) → '지분율은 어떻게 되나?'(높아짐 / 낮아짐 / 변하지 않음)
* 풀이에 필요한 연산은 사칙연산 이내. 해설에는 확인용 계산을 적어도 되지만 정답 선택에 계산 결과 자체가 필요하지 않게 설계

### 선수 용어 규칙
* 문항마다 풀이에 필요한 용어 1~3개를 선수 용어로 지정 (`prereq_terms`). 화면에서 선수 용어 칩으로 단어 카드 연결 (`docs/screen_spec.md` SCR-04-E06)
* 선수 용어는 `shared/glossary_terms.csv`에 있는 (용어, 분류)만 사용
  * `docs/quiz/quiz.md` 예시의 '시설자금'은 사전 미수록, '발행가'는 사전의 '발행가액'에 해당 (10장 확인 필요 사항)
* 선수 용어는 레슨 단어(`learn_lesson_words`)로 배정된 용어에서 고름. 레슨 단어 확정 전에는 사전 수록 용어로 작성하고 적재 시 레슨 단어 여부를 검사
* 세트의 챕터는 선수 용어가 속한 챕터 중 가장 뒤 챕터로 지정. 해당 챕터를 완료해야 세트가 열리므로 선수 용어를 모두 배운 뒤에 풀게 됨

### 출제 금지
* 매매 판단을 묻는 문항 (예: 이 공시 후 주식을 사야 하나?)
* 미래 예측 문항 (예: 앞으로 주가가 오를 것인가?)
* 자료에 없는 사실이나 업종 지식이 있어야 풀 수 있는 문항
* 특정 종목을 긍정·부정적으로 평가하는 해설

## 5. 단계별 작업

### ① 자료 후보 선정
* 스크립트: `pipeline/process/select_challenge_sources.py`
* 공통 기준
  * 본문에서 출제 범위 용어(정식 용어와 영문·약어) 출현 개수를 세어 서로 다른 용어 3개 이상인 자료만 후보
  * 후보 필드는 세트 원본의 `source`와 같은 이름 사용 (`source_type`, `source_key`, `title`, `publisher`, `published_at`, `url`) + `subcategory`
* 공시 (3장, `export-ranked --kind capital / finance / governance / notice`)
  * 하위 분류별 대상 보고서

| 하위 분류 | 대상 공시 (보고서명) |
|---|---|
| 자본 변동 | 주요사항보고서(유상증자결정, 무상증자결정, 자기주식취득결정, 자기주식처분결정, 감자결정, 전환사채권발행결정) |
| 재무·실적 | 감사보고서제출 |
| 주주·지배구조 | 주요사항보고서(회사합병결정, 회사분할결정), 최대주주변경, 최대주주변경을수반하는주식양수도계약체결 |
| 공시 제도 | 불성실공시법인지정, 불성실공시법인지정예고, 조회공시요구 |

  * 순서: 최신 거래일 시가총액이 큰 회사부터 (회사당 1건, 같은 회사 안에서는 최신 공시)
    * 시가총액은 `raw_prices` 최신 거래일 값. 비어 있으면 `data/raw/fsc/daily/`의 최신 CSV(`fsc_daily_prices.py` 저장본) 사용
    * 최신 거래일 시가총액이 없는 회사(상장폐지 등)는 제외
  * 자료 종류 분산: 1차로 같은 보고서 종류를 2건까지 고르고, 5건에 모자라면 2차로 제한 없이 채움
  * 발췌할 수 있는 글자 수(목록 줄 + 서술 문장)가 300자 미만인 공시는 제외 (자료 분량 기준)
* 보도자료 (1~3장, `export-press --chapter N`)
  * 대상: `raw_press_releases`(`source`가 `fsc`, `korea_kr`, `fss`, `fss_alert`). 한국거래소(`krx`)는 제외
  * 하위 분류: 본문에 나온 해당 챕터 용어의 하위 분류 중 가장 많이 나온 것으로 자동 지정 (`--subcategory`로 한정 가능)
  * 순서: 최신순 (보도자료에는 시가총액 기준이 없음)
  * 보도자료가 0건이면 안내만 출력하고 후보 파일을 만들지 않음 (현재 상태)
* 출력: `data/processed/challenge_sources/3_<kind>_candidates.jsonl`, `<챕터>_press_candidates.jsonl` (작업용 중간 파일, 커밋 제외)
* 하위 분류별로 순서대로 상위 5건을 세트 자료로 사용. 자료 조건(3장)에 맞지 않으면 다음 순위로 넘어감

### ② 세트 자료 확정
* 3장 '발췌 규칙'에 따라 문단 발췌, 출처·기준일·발행 기관 기록
* 세트 키 부여: `C<챕터>-<3자리 순번>` (예: `C3-001`)
  * 순번은 챕터 안에서 자료 종류와 관계없이 이어서 부여. 보도자료 세트를 나중에 추가해도 기존 키는 바뀌지 않음
* 세트 분류 지정: `category`(챕터의 분류)와 `subcategory`(세트가 주로 다루는 하위 분류, 후보의 `subcategory`)
  * 하위 분류별 세트 수는 `challenge_sets.py status`로 확인 (용어 사전의 모든 하위 분류를 자료 종류별로 집계, 목표 5세트 대비 부족분 표시)
* 세트 제목 작성: 자료 목록 카드에 표시 (`docs/screen_spec.md` SCR-04-E02). 회사명·기관명과 자료 주제로 구성하고 평가 표현은 넣지 않음 (예: 'B사 유상증자 결정 공시')

### ③ 문항 작성
* 순서: 선수 용어 후보 표시 → 패턴 배분 → 질문 작성 → 정답 근거 문장 지정 → 선택지·오답 해설 작성 → 정답 해설 작성
* 문항 키: `<세트 키>-<세트 안 순번>` (예: `C3-001-2`)
* 정답 근거: 문항마다 정답을 뒷받침하는 자료 속 문장을 `evidence.passage_quote`에 그대로 기록 (해석 단계는 근거 문장, 적용 단계는 대입한 수치·조건 문장)
* 해설 구성: 정답 이유 → 오답별 해설. `docs/quiz/quiz.md` 예시와 같은 개조식

### ④ 자동 검사와 사람 검수
* 스크립트: `pipeline/process/challenge_sets.py check` (`--db`로 원천 존재·발췌 일치까지 검사). 결과는 세트별·문항별 `auto_check`(JSONB)로 기록

| 검사 항목 | 기준 |
|---|---|
| 형식 | 필수 필드 존재, 세트 문항 수 3~5, 선택지 4개, 정답 번호 1~4, `set_seq` 1부터 연속, `set_key`·`question_key` 중복 없음 |
| 출처 | `source_type`이 `disclosure` / `press`, 보도자료는 `source`가 `krx`가 아님, 원천 키(`rcept_no` 또는 `source:source_key`)가 DB에 존재 |
| 발췌 일치 | 자료의 각 문단('(중략)' 제외)이 원문 `body`에 그대로 존재 (공백 정규화 후 비교). `list` 형식은 항목명·값이 원문에 존재 |
| 자료 분량 | 공백 포함 300~800자 범위 밖이면 경고 |
| 정답 근거 | `evidence.passage_quote`가 자료 안에 그대로 존재 |
| 선택지 분량 | 문항별 선택지 4개 글자 수 합계 150자 미만 |
| 선택지 | 중복 선택지 없음, 정답 선택지만 유독 긴 경우 경고 |
| 수치 | 선택지에 숫자가 있으면 경고 (정확한 수치를 묻는지 검수에서 확인) |
| 선수 용어 | 문항별 1~3개, (용어, 분류)가 `glossary_terms.csv`에 존재, 용어 챕터가 세트 챕터 이하 |
| 분류 | 문항 분류가 3개 분류·하위 분류 목록에 존재 |
| 구성 | 해석·적용 단계 각 1개 이상, 같은 패턴 2개 이하, 세트 안 정답 번호가 모두 같지 않음 |
| 문체 | 해설에 '~다' 종결 없음, 이모지 없음 |

* 사람 검수
  * 검수자가 원본 파일에서 세트와 문항 각각의 `reviewed`, `reviewed_by`, `reviewed_at` 기록
  * 작성자가 아닌 팀원 1인 이상 검수 (제안)
  * 자동 검사를 통과하지 못한 세트·문항은 검수 대상에서 제외

| 체크 항목 | 확인 내용 |
|---|---|
| 정답 유일성 | 자료와 선수 용어 개념만으로 정답이 하나로 정해짐 |
| 자료 의존성 | 자료를 읽지 않고 용어 지식만으로 풀리는 문항이 아님 (그런 문항은 중수 문항으로 이관) |
| 도메인 지식 배제 | 업종 지식 없이 풀 수 있음 |
| 문항 간 독립 | 다른 문항의 질문·선택지에서 정답이 드러나지 않음 |
| 발췌 맥락 | 생략으로 원문의 뜻이 바뀌지 않음 |
| 출제 금지 | 매매 판단·미래 예측 문항이 아님, 해설에 종목 평가 표현 없음 |
| 사실 정확성 | 해설의 제도 설명과 계산이 정확함 |

### ⑤ DB 적재
* 스크립트: `pipeline/process/challenge_sets.py load` (검사 통과 후 적재, Alembic 0006 적용 필요)
* 적재 규칙
  * 세트 키는 `set_key`, 문항 키는 `question_key`. 재적재해도 `set_id`·`question_id`가 바뀌지 않아 `user_challenge_attempts`, `question_reports` 참조 유지
  * 원본 파일에서 빠진 세트·문항은 지우지 않고 `reviewed = FALSE`로 전환 (풀이 기록 보존)
  * 관리자가 출제 중지한 문항(`paused = TRUE`)은 재적재가 바꾸지 않음 (`docs/quiz/quiz_prod_plan.md` ⑤ 적재 규칙과 동일)
* 칼럼 매핑: 세트

| 원본 필드 | `learn_challenge_sets` 칼럼 | 값 |
|---|---|---|
| `set_key` | `set_key` (신규) | `C3-001` |
| `chapter` | `chapter_no` | 1 / 2 / 3 |
| `category`, `subcategory` | `category`, `subcategory` (신규) | 세트 분류 (`기업·공시`, `자본 변동`) |
| `title` | `title` (신규) | 자료 목록 카드 제목 |
| `passage` | `passage` | 발췌 자료 |
| `passage_format` | `passage_format` (신규) | `text` / `list` |
| `source.type` | `source_type` | `disclosure` / `press` |
| `source.key` | `source_key` (신규) | `rcept_no` 또는 `fsc:<게시물 번호>` |
| `source.url` | `source_url` | 원문 링크 |
| `source.title` | `source_title` (신규) | 공시 보고서명·보도자료 제목 |
| `source.publisher` | `publisher` (신규) | 공시 회사명·발행 기관 |
| `source.published_at` | `published_at` (신규) | 자료 기준일 |
| `generator` | `generator` (신규) | 작성자: AI 모델 ID 또는 `admin:<관리자 아이디>` (내부 관리용) |
| (검사 결과) | `auto_check` (신규) | 세트 단위 자동 검사 결과 |
| `reviewed` 등 | `reviewed`, `reviewed_by`, `reviewed_at` | 검수 기록 |

* 칼럼 매핑: 문항

| 원본 필드 | `learn_questions` 칼럼 | 값 |
|---|---|---|
| `question_key` | `question_key` (Alembic 0004) | `C3-001-2` |
| - | `purpose` | `challenge` |
| (세트) | `chapter_no`, `set_id` | 세트의 챕터, 세트 ID |
| `seq` | `set_seq` | 1~5 |
| - | `level` (Alembic 0004) | 고수 |
| `stage` | `stage` | 적용 / 해석 |
| `category`, `subcategory` | `term_category`, `subcategory` (신규) | 문항 분류. 도전 문항은 `term`이 NULL이므로 외래 키 검사 대상 아님 |
| `prereq` | `prereq_terms` | 선수 용어 이름 배열 |
| - | `qtype` | `passage` |
| `prompt` | `prompt` | 질문 문장 |
| `pattern`, `prereq` | `materials` | `{"pattern": "direction", "prereq": [{"term": "지분율", "category": "기업·공시"}]}` (선수 용어 칩의 단어 카드 연결용) |
| `choices` | `choices` | 선택지 4개 배열 |
| `answer` | `answer` | `'1'` ~ `'4'` |
| `explanation` | `explanation` | 정답 해설 + 오답 해설을 합친 화면 표시용 텍스트 |
| `evidence`, `choice_notes` | `evidence` | `{"passage_quote": ..., "choice_notes": {...}}` |
| - | `source_url` | NULL (출처는 세트에 기록) |
| - | `case_key` | `set:C3-001` |
| `generator` | `generator` | 작성자: AI 모델 ID 또는 `admin:<관리자 아이디>` (내부 관리용) |

### ⑥ 용어별 최고 수준 반영
* 적재 스크립트가 출제 조건을 충족한 세트의 검수 완료 문항에서 선수 용어를 집계해 해당 (용어, 분류)의 `glossary.max_level`을 '고수'로 갱신
* 출제 중지나 원본 삭제로 그 용어를 선수 용어로 쓰는 출제 가능 세트가 없어지면 `shared/glossary_terms.csv`의 최고 수준(하수 / 중수)으로 되돌림
* `shared/glossary_terms.csv`에는 `docs/quiz/quiz_prod_plan.md` ①대로 하수 / 중수와 고수 후보만 표시하고, 고수 확정 값은 DB에서 계산 (`docs/quiz/quiz.md`의 '고수 배정 여부는 DB에 탑재된 자료에 따라 달라지므로 자료가 추가되면 재검토' 기준과 일치)

## 6. 원본 세트 파일 형식
* 경로: `shared/challenge_sets/1_stock.jsonl`, `2_finance.jsonl`, `3_disclosure.jsonl` (챕터별 1파일, 1줄 = 세트 1개)
  * 파일 이름은 챕터 이름이며 자료 종류가 아님. 같은 챕터의 공시 세트와 보도자료 세트를 한 파일에 함께 두고 `source.type`으로 구분
  * 1장·2장 파일은 보도자료 세트를 처음 만들 때 생성
* 세트와 문항을 한 줄에 묶어 세트 단위 PR 검수와 문항 간 정답 노출 확인을 쉽게 함
* 예시 (`docs/quiz/quiz.md`의 가상 예시를 형식 참고용으로 옮김, 가독성을 위해 줄바꿈, 실제 파일은 1줄. 출처 값은 자리 표시용)

```json
{
  "set_key": "C3-001",
  "chapter": 3,
  "category": "기업·공시", "subcategory": "자본 변동",
  "title": "한빛소재 유상증자 결정",
  "passage": "2차전지 소재 기업 한빛소재가 2,000억 원 규모의 주주배정 유상증자를 결정했다고 27일 공시했다. ...",
  "passage_format": "text",
  "source": {"type": "disclosure", "key": "<rcept_no>", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=<rcept_no>",
             "title": "주요사항보고서(유상증자결정)", "publisher": "한빛소재", "published_at": "2026-11-27"},
  "generator": "claude-opus-5-5",
  "reviewed": false, "reviewed_by": null, "reviewed_at": null,
  "questions": [
    {
      "question_key": "C3-001-2",
      "seq": 2,
      "category": "기업·공시", "subcategory": "주주·지배구조",
      "stage": "적용", "pattern": "direction",
      "prereq": [{"term": "지분율", "category": "기업·공시"}, {"term": "주주배정", "category": "기업·공시"}],
      "prompt": "한빛소재 주식 400만 주를 가진 주주가 이번 유상증자에 참여하지 않으면, 증자 전과 비교해 이 주주의 지분율은 어떻게 되나?",
      "choices": ["높아짐", "낮아짐", "변하지 않음", "신주 발행가에 따라 달라짐"],
      "answer": 2,
      "evidence": {"passage_quote": "새로 발행하는 주식은 1,000만 주로, 현재 발행 주식 4,000만 주의 4분의 1에 해당한다."},
      "explanation": "증자 후 전체 주식은 4,000만 주에서 5,000만 주로 늘어나지만, 이 주주의 보유 주식은 400만 주 그대로 ...",
      "choice_notes": {"1": {"note": "지분율의 분자와 분모를 거꾸로 생각한 경우"},
                       "3": {"note": "보유 주식 수가 그대로이면 지분율도 그대로라고 착각한 경우"},
                       "4": {"note": "지분율을 금액 기준으로 오해한 경우"}},
      "generator": "claude-opus-5-5",
      "reviewed": false, "reviewed_by": null, "reviewed_at": null
    }
  ]
}
```

* 검수 편의를 위해 `jsonl → xlsx` 변환 스크립트로 세트별 검수 표를 만들 수 있음 (원천은 jsonl 유지)

## 7. 스키마 보완
* 별도 마이그레이션(0006)으로 추가 (0005는 단어 문항 용례 후보 풀). `learn_questions`의 `question_key`·`level`·`subcategory`와 `stage` 값 제한은 Alembic 0004(`docs/quiz/quiz_prod_plan.md` 5장)에서 반영 완료

| 대상 | 변경 | 이유 |
|---|---|---|
| `learn_challenge_sets.set_key` | `VARCHAR(20) UNIQUE` 추가 | 재적재 시 `set_id` 유지, 원본 파일과 1:1 대응 |
| `learn_challenge_sets.title` | `TEXT` 추가 | 자료 목록 카드 제목 (SCR-04-E02) |
| `learn_challenge_sets.category`, `subcategory` | `VARCHAR(20)`, `VARCHAR(30)` 추가 | 세트 분류. 하위 분류별 세트 수 관리 |
| `learn_challenge_sets.passage_format` | `VARCHAR(10)` 추가, CHECK (`text` / `list`) | 공시 표 항목의 목록 렌더링 구분 |
| `learn_challenge_sets.source_key`, `source_title`, `publisher`, `published_at` | 추가 | 원문 대조 검사, 자료 기준일·발행 기관 표시 (CMP-03-E02) |
| `learn_challenge_sets.source_type` | CHECK (`disclosure` / `press`) 추가 | 원문 게재 불가 자료(뉴스) 차단 |
| `learn_challenge_sets.generator`, `auto_check` | 추가 | 작성자와 세트 단위 자동 검사 결과 기록 |

* 함께 수정할 문서: `docs/schema.sql`, `docs/tech_spec.md`(데이터 모델 표의 `learn_challenge_sets`, 6-6 도전)

## 8. 출제·운영 규칙
* 출제 조건: 세트 `reviewed = TRUE`이고 세트 안 `reviewed = TRUE` 문항이 3개 이상. 조건을 충족한 문항만 `set_seq` 순서로 출제
* 관리자 출제 중지로 출제 가능 문항(검수 완료이고 출제 중지 아님)이 3개 미만이 되면 세트 전체를 목록에서 제외
* 도전 문항에는 '건너뛰기' 버튼을 두지 않음 (`docs/screen_spec.md` CMP-03-E03)
* 풀이 기록은 문항 단위로 `user_challenge_attempts`에 저장. 세트 정답률은 문항 기록으로 계산
* 자료 세트는 사용자가 목록에서 직접 고르므로 `case_key` 재출제 간격(30일, 실데이터 문항 기준)을 적용하지 않고 다시 풀기 허용 (제안)
* RAG 임베딩: 자료 세트 문항은 `public_docs`에 넣지 않음 (제안)
  * 자료 원문은 공시·보도자료 청크(`source_type` `disclosure` / `press`)로 이미 검색 대상
  * 도전 풀이 중 챗봇 질문으로 정답·해설이 노출되는 것을 방지
* 품질 기록: 세트별 문항 정답률, 문항별 오답 선택 분포, 이의 신고 건수를 `docs/experiments.md`에 기록하고 정답률이 지나치게 높거나 낮은 문항은 재검토

## 9. 진행 순서

| 단계 | 내용 | 산출물 |
|---|---|---|
| 0 | 스키마 보완, 문서 반영 | 마이그레이션, `schema.sql`·`tech_spec.md` 수정 |
| 1 | 파일럿: 3장 자본 변동 공시로 세트 2개 제작, ①~⑥ 전 과정 시범 | 파일럿 세트 2개(C3-001, C3-002), 형식·검사 기준 확정 (완료) |
| 2 | 스크립트 정리: 자료 후보 선정, 자동 검사, 적재, 현황 집계 | `select_challenge_sources.py`, `challenge_sets.py check / load / status` (완료) |
| 3 | 3장 하위 분류별 5세트: 시가총액 순 후보 상위 5건으로 제작 | C3-003~C3-022 (20세트, 60문항) 제작 완료, 검수 대기 |
| 4 | 보도자료 탑재 후 1장·2장 하위 분류별 5세트 제작 (아래 절차) | 1장 4개·2장 5개 하위 분류 × 5세트 |
| 5 | 최고 수준 반영 확인: 고수 확정 용어 목록 점검 | `glossary.max_level` 고수 용어 목록 |
| 6 | 품질 점검: 사용자 풀이 결과로 정답률·오답 분포 확인 | 품질 기록 (`docs/experiments.md`) |

* 3장을 먼저 진행하는 이유: 공시 원문 본문 추출 단계(`pipeline/process/disclosure_body.py`)가 준비되어 있고, 보도자료(`raw_press_releases`)는 아직 탑재 전

### 보도자료 탑재 후 추가 제작 절차
* `challenge_sets.py status`로 목표에 못 미친 하위 분류 확인 (보도자료 탑재 전에는 1장·2장 9개 하위 분류가 0세트)
* `select_challenge_sources.py export-press --chapter 1` (2장도 같은 방식, 필요하면 `--subcategory`)로 후보 저장
* 후보의 `subcategory`별로 최신순 상위 5건을 골라 세트 작성. 출처는 `source.type = 'press'`, `source.key = '<source>:<source_key>'`
  * 보도자료는 문단 형식이므로 `passage_format = 'text'`로 발췌 (원문 문단을 그대로, 생략은 '(중략)')
* 세트 키는 챕터 파일(`1_stock.jsonl`, `2_finance.jsonl`)의 다음 순번으로 부여. 3장에도 보도자료 세트를 추가할 수 있으며 `3_disclosure.jsonl`에 이어서 기록
* `challenge_sets.py check --db`로 원문 대조까지 검사한 뒤 검수·적재

## 10. 확인 필요 사항
* 2장 금융의 자료 세트 제공 여부: `docs/tech_spec.md` 6-6은 '2장은 도전 자료 세트만 있음', `docs/schema.sql`(`learn_chapters` 주석)과 `docs/screen_spec.md` SCR-04-E02는 '2장은 도전 문항 없음'으로 서로 다름
* 뉴스 자료 사용: 빅카인즈 본문 인용은 저작권 구매가 필요해 현재 제외. `docs/quiz/quiz.md`의 '뉴스나 공시'를 '공시나 보도자료'로 바꿀지, 다른 뉴스 출처를 확보할지
* 금융감독원 자료의 링크 통지 절차 진행 여부
* 공시 자료에 공시 전후 주가 변화(`raw_prices`)를 보조 정보로 붙일지 여부 (`docs/quiz/quiz.md`의 '단일 자료' 기준과의 관계)
* `docs/quiz/quiz.md` 예시 선수 용어 중 사전 미수록 용어 처리: '시설자금'은 사전 추가 또는 선수 용어에서 제외, '발행가'는 '발행가액'으로 통일
* 제작 세트의 사전 추가 후보(`prereq_new`): 시설자금(C3-001-3), 주식매수청구권(C3-014-3), 우리사주조합(C3-017-3)
* 문항 초안 작성 주체 (팀 직접 작성 / LLM 초안 후 검수). `docs/quiz/quiz_prod_plan.md` 8장과 함께 결정
* 선택지 150자 기준의 공백 포함 여부 (현재 공백 포함으로 검사)
* `raw_prices` 적재 여부: 현재 DB가 비어 있어 시가총액은 금융위 일별 시세 CSV(2026-12-02)로 계산
* `raw_press_releases` 적재 시점 (1장·2장 세트 제작 시작 시점)
