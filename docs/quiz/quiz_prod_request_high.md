# 고수 문항 제작 의뢰서
* 다른 작업 세션이 이 문서만 읽고 '도전' 탭 고수 문항(자료 세트)을 바로 제작·검사할 수 있도록 정리한 작업 지시서
* 근거 문서: 출제 기준 `docs/quiz/quiz.md` ('문항 난이도', ''도전' 탭'), 제작 절차·데이터 구조 `docs/quiz/quiz_prod_plan_high.md`, 테이블 정의 `docs/schema.sql`
* 작업 규칙은 저장소 루트 `CLAUDE.md`를 따름 (git 작업은 매번 사용자 허락, '~다' 종결 금지, 이모지 금지, 모호하면 질문)

## 1. 의뢰 내용

| 항목 | 내용 |
|---|---|
| 작업 | 하위 분류별 자료 세트 5개 제작(실제 자료 1건 + 문항 3~5개), 자동 검사, 검수용 자료 작성 |
| 현재 상태 | 서버 DB에 42세트 적재, 모두 검수 완료. 3장 22세트(68문항, 하위 분류 4개 모두 5세트 이상), 1장 10세트(35문항), 2장 10세트(36문항). 1·2장 세트의 원본 파일은 `shared/challenge_sets/`에 없음 |
| 다음 배치 | 1장 주식·시장에서 5세트에 못 미친 하위 분류부터 1개씩: 매매·거래제도(3세트) → 수급·투자 주체(2세트) → 지수·시장(3세트) → 투자지표(2세트) |
| 이후 배치 | 2장 금융·경제(금리·통화정책, 금융상품·대출, 물가·고용, 성장·경기, 환율·국제수지, 각 2세트) |
| 배치 단위 | 하위 분류 1개 = 세트 5개. 배치마다 사용자에게 결과를 보고하고 다음 배치 진행 여부 확인 |
| 산출물 | `shared/challenge_sets/<챕터 파일>.jsonl`에 세트 추가, 검수용 자료 |
| 하지 않는 것 | 검수 확정(`reviewed = true`)은 사람이 함. DB 적재(`challenge_sets.py load`)는 사용자가 지시할 때만 함 |

* 챕터 파일: 1장 `1_stock.jsonl`, 2장 `2_finance.jsonl`, 3장 `3_disclosure.jsonl` (없으면 새로 만듦)
  * 파일 이름은 챕터 이름이며 자료 종류가 아님. 공시 세트와 보도자료 세트를 같은 챕터 파일에 함께 두고 `source.type`으로 구분
* 2장 '보도자료 확인' 결과가 0건이면 제작할 수 없으므로 사용자에게 알리고 중단
* 새 세트 키는 DB에 있는 C1-010, C2-010, C3-022 다음 번호부터 부여
* 1장·2장 파일을 새로 만들 때는 기존 세트(C1-001~C1-010, C2-001~C2-010. 현재 서버 DB와 병합 전 PR #227에만 있음)를 먼저 원본 파일에 넣음. 기존 세트가 빠진 파일을 적재하면 해당 챕터의 기존 세트가 `reviewed = FALSE`로 바뀌어 출제에서 제외됨

## 2. 작업 전 준비

### 환경
* Windows, 저장소를 clone한 폴더의 루트에서 실행
* 브랜치: 작업 Issue를 먼저 만들고 최신 `develop`에서 새 브랜치 생성 (사용자 허락 후)
* DB: Docker의 `finance_final_prj-db-1` (pgvector/pg16, `127.0.0.1:5432`). 꺼져 있으면 사용자에게 Docker 실행 요청
* Python 가상환경: 저장소 루트 `.venv`가 없으면 생성 후 의존성 설치

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements.txt -r pipeline/requirements.txt -r admin/requirements.txt
```

* 한글 출력이 깨지면 실행 전 환경변수 `PYTHONIOENCODING=utf-8` 지정

### DB 상태 확인
* 마이그레이션이 최신이어야 함: `.venv\Scripts\alembic current` 출력에 `(head)` 표시
* 보도자료 확인: 원문 게재 가능 출처의 본문 있는 보도자료 건수

```sql
SELECT source, count(*), count(body) FROM raw_press_releases
WHERE source IN ('fsc', 'korea_kr', 'fss', 'fss_alert') GROUP BY source;
```

* 공시 세트를 추가로 만들 때만: 시가총액 자료 확인
  * `raw_prices`가 비어 있으면 `.venv\Scripts\python pipeline/collect/fsc_daily_prices.py <시작일> <종료일>`로 최근 거래일 CSV를 `data/raw/fsc/daily/`에 저장 (금융위 API, `.env`의 `DATA_GO_KR_API_KEY` 사용)

## 3. 작업 절차

### ① 현황 확인
* `.venv\Scripts\python pipeline/process/challenge_sets.py status`
  * 용어 사전의 모든 하위 분류를 공시·보도자료별 세트 수로 표시하고, 목표 5세트 대비 부족분 출력
  * 부족한 하위 분류 중 1장 다음 순서부터 배치로 진행

### ② 자료 후보 선정
* 보도자료 (1~3장): `.venv\Scripts\python pipeline/process/select_challenge_sources.py export-press --chapter 1 --subcategory 매매·거래제도 --limit 20`
  * 결과: `data/processed/challenge_sources/1_press_candidates.jsonl` (git 제외 폴더)
  * 후보 필드: `source_type`, `source_key`(`<source>:<source_key>`), `title`, `publisher`, `published_at`, `url`, `subcategory`, `terms`, `paragraphs`
  * 하위 분류는 본문에 나온 해당 챕터 용어의 하위 분류 중 가장 많이 나온 것으로 자동 지정. `--subcategory`를 빼면 모든 하위 분류 후보를 최신순으로 저장
  * 선정 순서: 최신순. 상위부터 3장 '자료 조건'에 맞는 5건 사용, 맞지 않으면 다음 순위
* 공시 (3장, 추가 제작을 지시받은 경우만): `.venv\Scripts\python pipeline/process/select_challenge_sources.py export-ranked --kind capital --limit 10`
  * `--kind`: capital 자본 변동 / finance 재무·실적 / governance 주주·지배구조 / notice 공시 제도
  * 선정 순서: 최신 거래일 시가총액이 큰 회사부터 (회사당 1건). 후보 파일에는 이미 세트로 만든 공시도 나오므로, 원본 파일의 `source.key`와 같은 후보는 건너뛰고 다음 순위 사용
* 자료 조건 (`docs/quiz/quiz_prod_plan_high.md` 3장)
  * 업종 도메인 지식 없이 이해할 수 있음. 업종이 소재로 나오는 것은 허용
  * 출제 범위 용어가 서로 다른 것으로 3개 이상 (후보 단계에서 이미 걸러짐)
  * 확정된 사실. 전망·예측만 담긴 문단 제외
  * 개인 이름이 핵심인 자료, 특정 종목의 매매 판단으로 오해될 소지가 큰 자료(구조조정·상장폐지 진행 중 등) 제외
* 쓰지 않은 상위 후보는 보고 때 사유와 함께 알림

### ③ 자료 발췌와 세트 정보
* 원문 줄을 수정하지 않고 그대로 복사. 후보 파일의 줄(`paragraphs` 또는 `items`)을 손으로 다시 입력하지 않음
  * 보도자료: `passage_format = 'text'`, 후보의 `paragraphs`에서 문단을 골라 줄바꿈으로 이어 붙임
  * 공시: `passage_format = 'list'`, 후보의 `items`('항목: 값')에서 골라 이어 붙임. 공시 서술 문장(`notes`)은 ': '가 없어 list 형식에 넣을 수 없음
  * 고른 줄 사이를 건너뛰면 그 자리에 `(중략)` 한 줄을 넣음
* 분량: 줄바꿈을 뺀 공백 포함 300~800자. 300자에 못 미치면 인접 줄을 더함
* 세트 키: `C<챕터>-<3자리 순번>`, 챕터 파일의 마지막 순번 다음부터 (자료 종류와 관계없이 이어서)
* 세트 분류: `category`는 챕터의 분류(1 주식·시장 / 2 금융·경제 / 3 기업·공시), `subcategory`는 배치의 하위 분류
* 세트 제목(`title`): 기관·회사명과 자료 주제. 평가 표현 금지 (예: '금융위원회 공매도 제도 개선 보도자료', 'SK하이닉스 자기주식 취득 결정 공시')
* 출처(`source`): 후보 줄의 값을 그대로 복사
  * 보도자료: `{"type": "press", "key": "<source>:<source_key>", "url", "title", "publisher", "published_at"}`
  * 공시: `{"type": "disclosure", "key": "<rcept_no>", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=<rcept_no>", "title": 보고서명, "publisher": 회사명, "published_at"}`

### ④ 문항 작성
* 세트당 3~5문항. 문항 순서는 자료 흐름을 따름
* 단계와 패턴: 문항마다 패턴 1개 지정, 단계는 패턴으로 정해짐

| 패턴 | 단계 | 묻는 것 |
|---|---|---|
| `cause` 원인 파악 | 해석 | 자료 속 결과·변경의 원인 |
| `basis` 근거 찾기 | 해석 | 자료 속 평가·판단·계산의 근거 |
| `meaning` 의미 파악 | 해석 | 자료 속 항목·표현이 뜻하는 상황 |
| `direction` 방향 판단 | 적용 | 개념을 자료 수치에 대입한 증감·대소·유무 |
| `purpose` 목적·이유 | 적용 | 자료 속 조건·제도를 둔 이유를 개념으로 설명 |

* 세트 구성 규칙
  * 해석·적용 단계 각 1개 이상, 같은 패턴은 세트 안에서 2개까지
  * 세트의 하위 분류(`subcategory`)를 다루는 문항이 1개 이상
  * 정답 번호가 세트 안에서 모두 같지 않게, 연속한 문항의 정답 번호도 다르게
  * 문항 간 정답 노출 금지: 한 문항의 질문·선택지에서 다른 문항의 정답을 알 수 없게 작성
* 질문문(`prompt`)
  * 물음표로 끝내고, 문장 중간에도 '~다.'를 쓰지 않음 (예: '~이다. 이를 바르게…' 대신 '~인 상황을 바르게 해석한 것은?')
  * 정확한 수치를 묻지 않고 대소·증감·유무만 물음 ('몇 %가 되나?' 금지). 풀이 연산은 사칙연산 이내
  * 결과 방향을 미리 드러내지 않는 중립 표현. 시장 상황에 따라 달라지는 결과는 '~요인이 됨'으로 표현
* 선택지
  * 4개, 4개 글자 수 합계 150자 미만 (공백 포함)
  * 정답만 눈에 띄게 길지 않게 길이를 맞춤 (자동 검사 경고: 정답 길이 > 오답 평균 × 1.5). 3장 제작 때 경고의 대부분이 이 항목이었으므로 작성 단계에서 미리 맞춤
  * 숫자는 가능하면 빼고 말로 표현 (숫자가 있으면 검수 확인 경고)
  * 오답 구성: 자료와 반대되는 내용, 용어를 잘못 이해한 경우, 자료에 나오지 않는 내용
* 정답 근거(`evidence.passage_quote`): 정답을 뒷받침하는 자료 속 줄 또는 그 일부를 글자 그대로 복사
* 선수 용어(`prereq`): 문항마다 1~3개, `shared/glossary_terms.csv`에 있는 (용어, 분류)만, 용어 챕터가 세트 챕터 이하
  * 사전에 없지만 풀이에 필요한 용어는 `prereq_new`(문자열 목록)에 적고 보고 때 사전 추가 후보로 알림
* 해설(`explanation`)
  * 첫 줄: 정답 근거(자료 내용과 개념). 계산이 필요하면 확인용 계산을 적음
  * 이후 줄마다 오답 설명을 `N번은 ...`으로 시작. 오답 번호 3개를 모두 다룸
  * 모든 줄을 '~음' 또는 명사로 끝냄 ('~다' 종결 금지), 이모지 금지
* `choice_notes`: 오답 번호마다 `{"term": 혼동 용어 또는 null, "note": 짧은 설명}` (정답 번호에는 쓰지 않음)
* 출제 금지: 매매 판단을 묻는 문항, 미래 예측 문항, 자료에 없는 사실이나 업종 지식이 있어야 풀리는 문항, 특정 종목을 좋게·나쁘게 평가하는 해설
* 작성자(`generator`): 세트와 문항마다 만든 주체를 기록 (`docs/quiz/quiz.md` '문항 작성자 기록')
  * AI가 작성하면 작성한 모델 ID (예: `claude-opus-5-5`). 다른 모델이면 그 모델 ID를 그대로 사용
  * 관리자가 직접 작성하면 `admin:<관리자 아이디>` (관리자 웹 로그인 아이디)
  * 내부 관리용이며 문항 화면에 표시하지 않음. 기존 문항을 고쳐도 작성자는 바꾸지 않음
  * 규칙에 맞지 않는 표기(예: `team`)는 자동 검사에서 오류
* 공통 필드: 세트와 문항 모두 `reviewed: false`, `reviewed_by: null`, `reviewed_at: null`

### ⑤ 자동 검사
* `.venv\Scripts\python pipeline/process/challenge_sets.py check --db` → `오류 0건, 경고 0건`과 `DB 원천·발췌 검사 통과`가 나올 때까지 수정
  * `--db`는 원천(보도자료·공시)이 DB에 있는지, 자료의 각 줄이 원문에 그대로 있는지 대조
  * `[사전 추가 후보]` 줄은 오류가 아니며 보고 때 목록으로 전달
* `.venv\Scripts\python pipeline/process/challenge_sets.py status`로 배치 하위 분류가 5세트가 되었는지 확인
* 테스트: `.venv\Scripts\python -m pytest -q tests/test_challenge_sets.py tests/test_select_challenge_sources.py` (원본 파일 전체 검사 테스트 포함)

### ⑥ 검수용 자료와 보고
* 사람 검수용으로 배치 세트를 읽기 좋게 정리한 파일을 `data/processed/challenge_sources/<챕터>_review.md`에 만듦 (git 제외 폴더)
  * 세트마다: 세트 키, 제목, 출처와 원문 링크, 자료(그대로), 문항마다 단계·패턴·분류·선수 용어, 질문, 선택지(정답 표시), 정답 근거, 해설
* 사용자 보고: 배치 하위 분류, 사용한 자료 5건과 선정 순위, 건너뛴 후보와 사유, 문항 수, 자동 검사 결과, 사전 추가 후보, 확인이 필요한 문항
* git 작업(add, commit 등)과 DB 적재는 보고 후 사용자 허락을 받은 뒤에만 진행

## 4. 원본 파일 형식
* 1줄 = 세트 1개 (JSON Lines, UTF-8). 세트 안 `questions` 배열에 문항을 담음. 아래는 보기 좋게 줄바꿈한 예시이며 실제 파일은 한 줄
* 공시 세트 (`shared/challenge_sets/3_disclosure.jsonl`의 `C3-004`, 문항은 1개만 표시)

```json
{"set_key": "C3-004", "chapter": 3, "category": "기업·공시", "subcategory": "자본 변동",
 "title": "SK하이닉스 자기주식 취득 결정 공시",
 "passage": "1. 취득예정주식(주): 보통주식 14,920,000\n2. 취득예정금액(원): 보통주식 20,007,720,000,000\n...\n6. 취득방법: 장내매수\n(중략)\n8. 취득 전 자기주식 보유현황: ...\n(중략)\n10. 1일 매수 주문수량 한도: 보통주식 1,492,000",
 "passage_format": "list",
 "source": {"type": "disclosure", "key": "20261028000014",
            "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261028000014",
            "title": "주요사항보고서(자기주식취득결정)", "publisher": "SK하이닉스", "published_at": "2026-10-28"},
 "generator": "claude-opus-5-5", "reviewed": false, "reviewed_by": null, "reviewed_at": null,
 "questions": [
  {"question_key": "C3-004-2", "seq": 2, "category": "주식·시장", "subcategory": "수급·투자 주체",
   "stage": "적용", "pattern": "direction",
   "prereq": [{"term": "매수", "category": "주식·시장"}, {"term": "수급", "category": "주식·시장"}],
   "prompt": "취득방법이 '장내매수'일 때, 취득 기간 동안 이 회사 주식에 대한 시장의 매수 수요는 어떻게 되나?",
   "choices": ["늘어나는 요인이 됨", "줄어드는 요인이 됨", "영향이 없음", "매도 수요만 늘어남"],
   "answer": 1,
   "evidence": {"passage_quote": "6. 취득방법: 장내매수"},
   "explanation": "장내매수는 증권시장에서 다른 투자자와 같이 주문을 내 주식을 사는 방식. 회사가 매수 주체로 들어오므로 시장의 매수 수요가 늘어나는 요인이 됨\n2번은 회사가 주식을 파는 경우와 혼동한 경우\n3번은 장내매수가 시장에서 주식을 사는 방식이라는 점을 놓친 경우\n4번은 회사는 파는 쪽이 아닌 사는 쪽으로 참여",
   "choice_notes": {"2": {"term": "자기주식 처분", "note": "회사가 주식을 파는 경우와 혼동한 경우"},
                    "3": {"term": null, "note": "장내매수가 시장에서 주식을 사는 방식이라는 점을 놓친 경우"},
                    "4": {"term": "매도", "note": "회사는 파는 쪽이 아닌 사는 쪽으로 참여"}},
   "generator": "claude-opus-5-5", "reviewed": false, "reviewed_by": null, "reviewed_at": null}
 ]}
```

* 보도자료 세트 (형식 예시, 값은 자리 표시용): 공시 세트와 다른 필드만 표시

```json
{"set_key": "C1-001", "chapter": 1, "category": "주식·시장", "subcategory": "매매·거래제도",
 "title": "<기관명> <주제> 보도자료",
 "passage": "<후보 paragraphs의 문단 1>\n<문단 2>\n(중략)\n<문단 3>",
 "passage_format": "text",
 "source": {"type": "press", "key": "fsc:<게시물 번호>", "url": "<후보 url>",
            "title": "<보도자료 제목>", "publisher": "<발행 기관>", "published_at": "<YYYY-MM-DD>"}}
```

* 필드 값 규칙

| 필드 | 값 |
|---|---|
| `set_key` / `question_key` | `C<챕터>-<3자리 순번>` / `<set_key>-<seq>` |
| `chapter`·`category` (세트) | 1 주식·시장 / 2 금융·경제 / 3 기업·공시 (세트 분류는 챕터 분류와 같아야 함) |
| `subcategory` (세트·문항) | `glossary_terms.csv`의 하위 분류와 같은 값. 문항 분류는 챕터와 달라도 됨 (예: 3장 세트의 주식·시장 문항) |
| `passage_format` | 보도자료 `text`, 공시 `list` ('항목: 값' 줄) |
| `source.type` | `press` / `disclosure` (뉴스·예문은 사용 불가) |
| `stage`·`pattern` | 해석: `cause`·`basis`·`meaning` / 적용: `direction`·`purpose` |
| `answer` | 정답 번호 1~4 (정수) |
| `seq` | 세트 안에서 1부터 연속 |

## 5. 완료 기준 (배치 1개)
* 배치 하위 분류에 세트 5개 추가 (`status`에서 해당 하위 분류 5세트 이상)
* 세트마다 3~5문항, 해석·적용 단계 각 1개 이상
* `challenge_sets.py check --db` 오류·경고 0건, 원천·발췌 검사 통과, 테스트 통과
* 검수용 파일 작성, 사용자 보고 완료
* 모든 세트·문항 `reviewed = false` (검수 확정은 사람이 함)

## 6. 주의 사항
* 기존 세트 C3-001 ~ C3-022(파일럿 C3-001·C3-002 포함, 사용자 결정으로 유지)와 검수 확정된 세트·문항은 수정하지 않음. 수정이 필요해 보이면 사용자에게 보고
* `set_key`·`question_key`는 한 번 정하면 바꾸거나 지우지 않음 (적재 후 사용자 풀이 기록이 참조). 세트를 빼려면 사용자와 상의
* 사용할 수 없는 자료
  * 한국거래소 보도자료(`krx`): 원문 재게시 금지 (후보 단계에서 제외됨)
  * 빅카인즈 뉴스: 본문 인용에 저작권 구매 필요
  * 금융감독원 보도자료·소비자경보(`fss`, `fss_alert`): 다른 사이트에서 링크할 때 통지가 필요한 출처라, 통지 절차가 정해지기 전에는 쓰기 전에 사용자에게 확인 (`export-press` 후보에는 포함됨)
* 2장 금융·경제는 자료 세트만 제공하고 실데이터 문항은 없음 (`docs/tech_spec.md` 6-6)
* 사전 추가 후보로 보고된 용어: 시설자금(C3-001-3), 주식매수청구권(C3-014-3), 우리사주조합(C3-017-3). 사전 추가 여부는 사용자가 결정
* `select_challenge_sources.py`·`challenge_sets.py`의 검사·선정 규칙을 바꿔야 할 상황이면 바꾸기 전에 사용자에게 확인
* 모호한 판단(자료 적합성, 정답 유일성, 하위 분류 배정)은 임의로 정하지 말고 보고 시 질문
* 참고: 3장 20세트(60문항)는 후보 저장부터 검사 통과까지 약 10분 반이 걸렸음 (구조 수정 포함, 사람 검수 제외)
