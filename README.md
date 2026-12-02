# DART 재무제표·감사의견 원본 데이터

- 수집 기간: 2026-11-26 ~ 2026-12-01
- 수집 스크립트: 저장소 `pipeline/collect/dart_full_collect.py` (develop 브랜치, PR #49)
- 출처: DART OpenAPI (금융감독원 전자공시시스템)
- 공유 범위: 팀 내부용. 저장소에 커밋하지 않음 (`data/`는 git 제외 대상)

## 1. 압축 해제 위치

- 저장소 루트(`stock_canary/`)에서 압축 해제. 아래 경로대로 놓이면 수집·정제 코드가 같은 경로로 읽음

```
data/
  raw/dart/
    corp_codes.csv
    full/
      audit_opinions.jsonl
      financials.jsonl
```

## 2. 수집 범위

| 항목 | 값 |
|---|---|
| 대상 회사 | `corp_codes.csv`에서 종목코드(`stock_code`)가 있는 회사 4,021개 (현재 상장사 + 상장폐지사) |
| 사업연도 | 2015 ~ 2025 (11개년) |
| 보고서 | 사업보고서 (`reprt_code` = 11011) |
| 전체 건수 | 4,021 x 11 = 44,231건 (회사 1곳의 사업연도 1개 = 1건) |

## 3. 파일 설명

### 3-1. `corp_codes.csv`

- DART 전체 회사 고유번호 목록 (비상장사 포함). 수집 대상은 `stock_code`가 비어 있지 않은 행만
- 열: `corp_code`(DART 고유번호 8자리), `corp_name`, `corp_eng_name`, `stock_code`(종목코드 6자리), `modify_date`

### 3-2. JSONL 형식

- 한 줄에 JSON 객체 1개, 1줄 = 1건
- 두 파일 모두 44,231줄이며 (`corp_code`, `bsns_year`) 조합이 줄마다 고유
- Python 읽기 예시

```python
import json

with open('data/raw/dart/full/financials.jsonl', encoding='utf-8') as f:
    for line in f:
        record = json.loads(line)
```

- 파일이 커서(재무제표 약 2.2GB) 한 번에 읽지 말고 한 줄씩 처리 권장

### 3-3. `audit_opinions.jsonl` (감사의견, API `accnutAdtorNmNdAdtOpinion`)

| 키 | 설명 |
|---|---|
| `corp_code`, `stock_code` | 회사 식별 |
| `bsns_year` | 사업연도 (정수) |
| `status` | `000` 정상, `013` 해당 연도 사업보고서 없음 |
| `list` | API 응답 원본 목록. 주요 키: `adtor`(감사인), `adt_opinion`(감사의견: 적정·한정·부적정·의견거절), `adt_reprt_spcmnt_matter`(강조사항 등), `stlm_dt`(결산일), `rcept_no`(접수번호) |

- `list`에 당기·전기·전전기 행이 함께 들어 있음. 행의 `bsns_year`가 "제 N기(당기)"처럼 표기되어 있으니 당기 행을 골라 사용

### 3-4. `financials.jsonl` (재무제표 전체 계정, API `fnlttSinglAcntAll`)

| 키 | 설명 |
|---|---|
| `corp_code`, `stock_code`, `bsns_year` | 회사·사업연도 |
| `fs_div` | `CFS` 연결재무제표, `OFS` 별도재무제표, `null` 호출 생략 |
| `status` | 아래 표 참고 |
| `list` | 계정 행 목록 (회사·연도당 수십~수백 행) |

- `fs_div` 결정 방식: 연결(CFS)을 먼저 요청하고, 없으면(013) 별도(OFS) 요청
- `list` 행의 주요 키
  - `sj_div`: 재무제표 구분 (`BS` 재무상태표, `IS` 손익계산서, `CIS` 포괄손익계산서, `CF` 현금흐름표, `SCE` 자본변동표)
  - `account_id`: 표준 계정 ID (예: `ifrs_CurrentAssets`). 회사 자체 계정은 `-표준계정코드 미사용-`
  - `account_nm`: 계정명 (회사마다 표기가 다를 수 있음)
  - `thstrm_amount`, `frmtrm_amount`, `bfefrmtrm_amount`: 당기·전기·전전기 금액 (문자열, 원 단위)
  - `ord`: 계정 표시 순서, `currency`: 통화

## 4. 건수 요약

| 구분 | 건수 |
|---|---|
| 사업보고서 없음 (감사의견 `013`, 재무제표 `skipped_no_report`) | 16,023 |
| 연결재무제표 있음 (`CFS`, `000`) | 19,738 |
| 별도재무제표만 있음 (`OFS`, `000`) | 5,134 |
| 보고서는 있으나 재무제표 없음 (`OFS`, `013`) | 3,336 |
| 합계 | 44,231 |

- 재무제표 확보: 24,872건
- 사업보고서 없음: 상장 전·상장폐지 후 연도가 대부분
- 보고서는 있으나 재무제표 없음 3,336건: 원인 미확인 (금융업 등 양식 차이, API 미지원 기간 등 추정). 라벨·학습 데이터 구성 시 확인 필요

## 5. 사용 시 주의

- 금액은 문자열. 숫자 변환 시 빈 값·`-` 처리 필요
- 같은 계정도 회사마다 `account_nm`이 다를 수 있어 `account_id` 기준 매칭 권장
- 원본 데이터이므로 직접 수정하지 말고, 정제 결과는 별도 파일·DB 테이블로 저장
