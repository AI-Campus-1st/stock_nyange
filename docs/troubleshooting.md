# 트러블슈팅

- 개발 중 발생한 주요 문제를 문제 상황 → 원인 분석 → 해결 방법 → 결과 순서로 정리
- 수치는 각 Issue·PR에 기록된 측정값이며, 측정 조건이 다른 수치는 서로 비교하지 않음

## 1. 사례 목록

| 번호 | 분야 | 문제 | 결과 |
|---|---|---|---|
| TS-01 | 챗봇 검색 | 벡터 인덱스 검색이 관련 문서를 찾지 못함 | 확인 질문의 상위 5개가 정확 검색과 일치 |
| TS-02 | 챗봇 검색 | 회사명 없는 제도 질문에서 공시가 보도자료를 밀어냄 | 시장·제도 15문항 정답률 40% → 80% |
| TS-03 | 챗봇 검색 | 회사를 찾지 못해 다른 회사 공시로 답변 | 공시 질문 5개 중 정확한 답변 3개 → 5개 |
| TS-04 | 데이터 수집 | 정책브리핑 첨부 텍스트 추출 실패 반복 | 추출 실패(`failed`) 첨부 61건 → 0건 |
| TS-05 | 데이터 적재 | Windows에서 DB 접속이 오래 멈춤 | 접속 2.8초 |
| TS-06 | 데이터 갱신 | 커뮤니티 스캔 실행 기록이 남지 않음 | 실행 기록 저장 가능, 재발 방지 테스트 추가 |
| TS-07 | 백엔드 | 관심 종목 동시 추가 시 500 오류 | `409`로 응답, 목록에는 1개만 저장 |
| TS-08 | 백엔드 | 레슨 동시 완료 시 배지 누락 | 다른 요청이 저장한 배지 유지 |
| TS-09 | 보안 | 프록시 뒤에서 로그인 잠금이 전체 사용자에게 적용됨 | 실패한 클라이언트만 잠금 |
| TS-10 | 프론트엔드 | 냥이 꾸미기 화면 진입 시 앱 중단 | 아이템 목록 정상 계산 |

## 2. 챗봇 검색

### TS-01. 벡터 인덱스 검색이 관련 문서를 찾지 못함

| 항목 | 내용 |
|---|---|
| 문제 상황 | "불공정거래 신고 포상금은 얼마까지 받을 수 있어?" 질문의 인덱스 검색 상위 5개가 모두 무관한 공시(유사도 0.522~0.538) |
| 원인 분석 | 같은 질문을 인덱스 없이 정확 검색하면 상위 5개가 관련 보도자료(0.603~0.627)이므로 데이터와 임베딩이 아닌 HNSW 인덱스의 문제로 판단. 탐색 폭 `hnsw.ef_search`를 1,000으로 올려도 결과가 같아 설정값 문제도 아님. 인덱스가 부정확해진 계기는 확인하지 못함 |
| 해결 방법 | 마이그레이션 0014에서 `REINDEX INDEX CONCURRENTLY`로 인덱스 재생성. 서버 계정이 테이블 소유자가 아니라 직접 실행할 수 없어 마이그레이션으로 적용했고, 재생성 중에도 기존 인덱스로 검색 가능 |
| 결과 | 로컬 DB 시험 후 서버 DB에 적용. 서버에서도 위 질문의 인덱스 검색 상위 5개가 정확 검색과 일치. 로컬 기준 인덱스 크기 3,499MB → 2,796MB ([Issue #317](https://github.com/AI-Campus-1st/stock_nyange/issues/317), [PR #347](https://github.com/AI-Campus-1st/stock_nyange/pull/347)) |

### TS-02. 회사명 없는 제도 질문에서 공시가 보도자료를 밀어냄

| 항목 | 내용 |
|---|---|
| 문제 상황 | "공매도 금지 기간"처럼 회사명이 없는 질문의 검색 후보가 매매거래정지 공시로 채워져, 관련 보도자료를 찾지 못하고 답변을 거절 |
| 원인 분석 | 공시 청크가 약 25만 개, 보도자료 청크가 약 4만 개로 공시가 훨씬 많음. 질문과 같은 단어가 든 공시가 검색 후보 자리를 차지 |
| 해결 방법 | (1) 회사를 찾지 못한 질문은 근거 6개 중 공시를 2개까지로 제한 (2) 공시를 뺀 검색을 추가하고, 핵심 단어를 2개 이상 담은 보도자료를 후보에 추가 (3) 공시 제한을 2개에서 0개로 낮추고, 같은 보도자료는 근거 청크 2개까지로 제한 |
| 결과 | (1) 적용 후 시장·제도 15문항 정답률 40% → 80%. (3) 적용 후 별도의 시장·제도 20문항 정답률 70% → 75%, 평균 응답 시간 5.1초 → 6.0초. 공매도 금지 기간 질문은 시작 보도자료가 근거에 포함되지만 답변이 연장 기간만 설명하는 문제가 남음 ([Issue #307](https://github.com/AI-Campus-1st/stock_nyange/issues/307), [PR #316](https://github.com/AI-Campus-1st/stock_nyange/pull/316), [Issue #327](https://github.com/AI-Campus-1st/stock_nyange/issues/327), [PR #340](https://github.com/AI-Campus-1st/stock_nyange/pull/340), [Issue #428](https://github.com/AI-Campus-1st/stock_nyange/issues/428), [PR #429](https://github.com/AI-Campus-1st/stock_nyange/pull/429)) |

### TS-03. 회사를 찾지 못해 다른 회사 공시로 답변

| 항목 | 내용 |
|---|---|
| 문제 상황 | "SK 감사보고서 감사의견" 질문에 SKC 공시로 답변. "아이엘 자기전환사채 매도" 질문은 근거 없음으로 처리 |
| 원인 분석 | 회사명을 찾는 기준 테이블 `corp_master`가 0행이라 회사 식별에 실패. 종목 필터 없이 전체 공시를 검색해 이름이 비슷한 다른 회사 공시가 선택됨 |
| 해결 방법 | `corp_master`에서 찾지 못하면 `raw_disclosures`에서 회사명 또는 종목코드가 같은 회사 중 가장 최근에 공시한 회사의 `corp_code` 사용 |
| 결과 | 실제 LLM으로 공시 질문 5개를 비교해 정확한 답변 3개 → 5개. SK는 SK 공시로, 아이엘은 아이엘 공시로 답변 ([Issue #282](https://github.com/AI-Campus-1st/stock_nyange/issues/282), [PR #283](https://github.com/AI-Campus-1st/stock_nyange/pull/283)) |

## 3. 데이터 수집과 적재

### TS-04. 정책브리핑 첨부 텍스트 추출 실패 반복

| 항목 | 내용 |
|---|---|
| 문제 상황 | 정책브리핑 보도자료 첨부 61건의 텍스트 추출이 실패했고, 수집할 때마다 다시 시도해도 계속 실패 |
| 원인 분석 | (1) 서버에 파일이 없으면 "첨부파일이 존재하지 않습니다" HTML 페이지를 돌려주는데, 이를 `.hwpx`·`.hwp` 파일로 저장 (2) 이름은 `.hwpx`이지만 내용은 HWP 5.0인 첨부가 30건 (3) 손상·DRM 문서처럼 다시 받아도 결과가 같은 파일까지 재시도 |
| 해결 방법 | 확장자 대신 파일 앞부분(매직 바이트)으로 형식 판별. 같은 문서의 다른 형식(HWPX > HWP > PDF)으로 대체 추출하고, 텍스트가 없으면 상세 페이지 본문 저장. 실패 상태를 `missing`, `empty`, `unreadable`, `failed`로 나누고 내려받기 실패인 `failed`만 재시도 |
| 결과 | `failed` 첨부 61건 → 10건 → 0건, 읽을 수 없는 4건은 `unreadable`로 기록. 첨부는 있으나 텍스트와 본문이 모두 없는 게시물 62건 → 0건 ([Issue #161](https://github.com/AI-Campus-1st/stock_nyange/issues/161), [PR #164](https://github.com/AI-Campus-1st/stock_nyange/pull/164), [Issue #165](https://github.com/AI-Campus-1st/stock_nyange/issues/165), [PR #167](https://github.com/AI-Campus-1st/stock_nyange/pull/167)) |

### TS-05. Windows에서 DB 접속이 오래 멈춤

| 항목 | 내용 |
|---|---|
| 문제 상황 | Windows에서 `load_raw.py`를 실행하면 DB 접속 단계에서 오래 멈춤 |
| 원인 분석 | Windows는 `localhost`를 IPv6 주소(`::1`)로 먼저 시도하지만, Docker Compose는 DB 포트를 IPv4 주소 `127.0.0.1`에만 열어 둠 |
| 해결 방법 | `localhost`와 호스트에서 찾지 못하는 `db`는 `127.0.0.1`로 접속하도록 변경. 접속 대기 시간을 10초로 제한 |
| 결과 | 로컬 접속 2.8초. 접속할 수 없을 때도 무한 대기하지 않음 ([Issue #115](https://github.com/AI-Campus-1st/stock_nyange/issues/115), [PR #116](https://github.com/AI-Campus-1st/stock_nyange/pull/116)) |

### TS-06. 커뮤니티 스캔 실행 기록이 남지 않음

| 항목 | 내용 |
|---|---|
| 문제 상황 | 30분 간격 커뮤니티 스캔의 실행 기록이 로컬·서버 DB 모두 0건이고, 관리자 웹의 데이터 갱신 상태에도 나타나지 않음 |
| 원인 분석 | `run_all.py`에 `community` 주기를 추가했지만 `pipeline_runs.schedule`의 CHECK 제약은 `daily`, `weekly`, `local`만 허용해 기록 저장이 거부됨. 기록 실패는 경고 로그로만 처리하므로 스캔 자체는 정상으로 보임 |
| 해결 방법 | 마이그레이션 0016으로 허용 목록에 `community` 추가. `run_all.py`의 모든 주기가 허용 목록에 있는지 확인하는 테스트 추가 |
| 결과 | 로컬 DB에서 같은 형식의 기록 저장과 관리자 웹 조회 확인. 주기를 추가하고 제약을 바꾸지 않으면 테스트가 실패 ([Issue #370](https://github.com/AI-Campus-1st/stock_nyange/issues/370), [PR #371](https://github.com/AI-Campus-1st/stock_nyange/pull/371)) |

## 4. 백엔드와 보안

### TS-07. 관심 종목 동시 추가 시 500 오류

| 항목 | 내용 |
|---|---|
| 문제 상황 | 관심 종목 추가 버튼을 빠르게 두 번 누르면 두 번째 요청이 500 오류로 응답 |
| 원인 분석 | 두 요청이 모두 "아직 추가되지 않음" 검사를 통과한 뒤 저장. 두 번째 저장이 기본 키 중복(`IntegrityError`)으로 거부되지만 이 오류를 처리하지 않음 |
| 해결 방법 | 저장 단계의 `IntegrityError`를 잡아 롤백하고 `409 ALREADY_IN_WATCHLIST`로 응답 |
| 결과 | 동시 추가 상황을 재현한 테스트에서 `409` 응답과 목록 1개 확인 ([Issue #268](https://github.com/AI-Campus-1st/stock_nyange/issues/268), [PR #269](https://github.com/AI-Campus-1st/stock_nyange/pull/269)) |

### TS-08. 레슨 동시 완료 시 배지 누락

| 항목 | 내용 |
|---|---|
| 문제 상황 | 같은 회원의 레슨 완료 요청이 동시에 오면 먼저 저장된 배지가 사라질 수 있음 |
| 원인 분석 | 배지 목록을 읽고, 덧붙이고, 다시 저장하는 구조라 두 요청이 같은 목록을 읽으면 나중 저장이 앞의 배지를 덮어씀. 요청 세션에 이미 불러온 행이 있으면 DB를 다시 읽지 않아 예전 목록을 사용 |
| 해결 방법 | `SELECT ... FOR UPDATE`로 행을 잠가 뒤 요청이 앞 요청의 저장을 기다리게 하고, `populate_existing`으로 DB의 최신 값을 다시 읽음 |
| 결과 | 다른 세션이 저장한 배지가 레슨 완료 후에도 유지됨을 테스트로 확인. 수정 부분을 빼면 이 테스트가 실패. SQLite는 행 잠금을 지원하지 않아 PostgreSQL 동시 요청은 시험하지 않음 ([Issue #334](https://github.com/AI-Campus-1st/stock_nyange/issues/334), [PR #335](https://github.com/AI-Campus-1st/stock_nyange/pull/335)) |

### TS-09. 프록시 뒤에서 로그인 잠금이 전체 사용자에게 적용됨

| 항목 | 내용 |
|---|---|
| 문제 상황 | nginx를 거치는 배포 구성에서 누구든 15분 안에 로그인을 20번 틀리면 전체 사용자의 로그인과 비밀번호 변경이 `429`로 거부됨 |
| 원인 분석 | 로그인 시도 제한이 접속 주소(`request.client.host`)를 기준으로 하는데, nginx 뒤에서는 모든 요청의 접속 주소가 nginx 주소 |
| 해결 방법 | 신뢰 프록시 설정 `TRUSTED_PROXIES` 추가. 신뢰 프록시에서 온 요청만 `X-Forwarded-For`를 오른쪽부터 확인해 신뢰 프록시가 아닌 첫 주소를 사용. 클라이언트가 위조할 수 있는 왼쪽 값은 사용하지 않음 |
| 결과 | nginx 주소로 들어온 요청 중 20회 실패한 클라이언트만 `429`, 다른 클라이언트의 가입과 로그인은 정상임을 테스트로 확인. 배포 서버의 `.env`에 nginx 대역 지정 필요 ([Issue #397](https://github.com/AI-Campus-1st/stock_nyange/issues/397), [PR #398](https://github.com/AI-Campus-1st/stock_nyange/pull/398)) |

## 5. 프론트엔드

### TS-10. 냥이 꾸미기 화면 진입 시 앱 중단

| 항목 | 내용 |
|---|---|
| 문제 상황 | 로그인 후 프로필에서 냥이 꾸미기 화면에 들어가면 앱 전체가 멈춤 |
| 원인 분석 | `StorePage.jsx`의 줄 끝 주석(`//`)이 같은 줄의 두 번째 `.filter(...)`와 쉼표까지 주석으로 처리. 다음 줄의 `[items, tab, slotFilter]`가 배열 인덱스로 해석되어 목록이 `undefined`가 되고, `visible.length`에서 오류 발생. 문법 오류가 아니라 실행할 때만 드러남 |
| 해결 방법 | 주석을 위 줄로 옮기고 두 필터를 줄을 나누어 복구 |
| 결과 | 수정 전 식은 `undefined`, 수정 후 식은 판매 중 아이템 목록을 반환함을 확인. 빌드 통과 ([Issue #393](https://github.com/AI-Campus-1st/stock_nyange/issues/393), [PR #394](https://github.com/AI-Campus-1st/stock_nyange/pull/394)) |
