'''공공데이터포털 금융위원회_기업기본정보(기업개요조회) 수집 → raw_corp_info

- API: https://apis.data.go.kr/1160100/service/GetCorpBasicInfoService_V2/getCorpOutline_V2
  - 조회 조건은 법인등록번호(crno) 또는 법인명(corpNm)뿐이라, 종목코드가 있는 DART 회사(raw_corp_codes)마다 회사명으로 조회
  - 응답의 fssCorpUnqNo(금융감독원 고유번호)가 DART corp_code와 같은 기업만 저장 (같은 이름의 다른 법인 제외)
- 저장 항목 (2026-12-02 공공데이터포털 API 명세에서 항목 확인)
  | raw_corp_info | 응답 항목 |
  | market | corpRegMrktDcdNm (유가증권 → KOSPI, 코스닥 → KOSDAQ, 코넥스 → KONEX, 그 밖은 NULL) |
  | sector_name | sicNm (표준산업분류명). 업종 코드는 제공되지 않아 NULL |
  | fiscal_month | enpStacMm (결산월) |
  - 대표자·주소·전화번호 등은 저장하지 않음
- 이미 저장한 회사는 건너뜀 (--refresh로 전체 다시 조회). 찾지 못한 회사는 data/raw/data_go_kr/corp_info_not_found.csv에 기록
- 키: .env의 DATA_GO_KR_API_KEY (주식시세 수집과 같은 키, 디코딩 키)
- 실행 (저장소 루트): python pipeline/collect/corp_basic_info.py [--max-calls 20]
'''
import argparse
import csv
import sys
import time
from pathlib import Path
from urllib.parse import unquote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from load_raw import ENV, ROOT, connect, log  # noqa: E402

URL = 'https://apis.data.go.kr/1160100/service/GetCorpBasicInfoService_V2/getCorpOutline_V2'
NOT_FOUND_PATH = ROOT / 'data' / 'raw' / 'data_go_kr' / 'corp_info_not_found.csv'
MARKETS = {'유가증권': 'KOSPI', '코스닥': 'KOSDAQ', '코넥스': 'KONEX'}
NUM_OF_ROWS = 100
CALL_INTERVAL = 0.1
RETRIES = 3


class ApiError(Exception):
    pass


def parse_items(payload: dict) -> list[dict]:
    '''응답 JSON → 기업 목록. 결과가 1건이면 item이 객체로, 없으면 빈 문자열로 오는 경우까지 처리'''
    response = payload.get('response', payload)
    header = response.get('header', {})
    if header.get('resultCode') not in (None, '00'):
        raise ApiError(f'{header.get("resultCode")} {header.get("resultMsg")}')
    items = (response.get('body') or {}).get('items') or {}
    item = items.get('item', []) if isinstance(items, dict) else []
    return [item] if isinstance(item, dict) else list(item)


def market_code(name: str | None) -> str | None:
    if not name:
        return None
    return next((code for key, code in MARKETS.items() if key in name), None)


def to_row(corp_code: str, stock_code: str | None, item: dict) -> tuple:
    month = str(item.get('enpStacMm') or '').strip()
    return (corp_code, stock_code, market_code(item.get('corpRegMrktDcdNm')), None,
            (item.get('sicNm') or '').strip() or None, int(month) if month.isdigit() and 1 <= int(month) <= 12 else None)


def pick(items: list[dict], corp_code: str) -> dict | None:
    return next((i for i in items if str(i.get('fssCorpUnqNo', '')).strip() == corp_code), None)


def fetch(session, key, corp_name):
    params = {'serviceKey': key, 'resultType': 'json', 'numOfRows': NUM_OF_ROWS, 'pageNo': 1, 'corpNm': corp_name}
    for attempt in range(1, RETRIES + 1):
        try:
            response = session.get(URL, params=params, timeout=60)
            response.raise_for_status()
            try:
                return parse_items(response.json())
            except ValueError:  # 인증 오류 등은 JSON 대신 XML로 응답
                raise ApiError(response.text[:200]) from None
        except requests.RequestException as exc:
            if attempt == RETRIES:
                raise ApiError(type(exc).__name__) from None  # 예외 메시지의 주소에 키가 있어 종류만 출력
            time.sleep(3 * attempt)


def main():
    parser = argparse.ArgumentParser(description='금융위원회_기업기본정보 수집')
    parser.add_argument('--refresh', action='store_true', help='이미 저장한 회사도 다시 조회')
    parser.add_argument('--max-calls', type=int, help='최대 호출 수 (시험 실행, 일일 한도 확인용)')
    args = parser.parse_args()
    key = unquote(ENV.get('DATA_GO_KR_API_KEY') or '')
    if not key:
        sys.exit('.env에 DATA_GO_KR_API_KEY가 없음')
    session = requests.Session()
    with connect() as conn:
        targets = conn.execute(
            '''SELECT c.corp_code, c.corp_name, c.stock_code FROM raw_corp_codes c
               WHERE c.stock_code IS NOT NULL''' + ('' if args.refresh else
               ' AND NOT EXISTS (SELECT 1 FROM raw_corp_info i WHERE i.corp_code = c.corp_code)') +
            ' ORDER BY c.corp_code').fetchall()
        log(f'조회 대상 {len(targets)}개')
        saved, not_found, calls = 0, [], 0
        for corp_code, corp_name, stock_code in targets:
            if args.max_calls is not None and calls >= args.max_calls:
                log(f'시험 실행 {calls}회 호출에서 멈춤')
                break
            items = fetch(session, key, corp_name)
            calls += 1
            item = pick(items, corp_code)
            if item is None:
                not_found.append((corp_code, corp_name, stock_code, len(items)))
            else:
                conn.execute(
                    '''INSERT INTO raw_corp_info (corp_code, stock_code, market, sector_code, sector_name, fiscal_month,
                                                  source, collected_at)
                       VALUES (%s, %s, %s, %s, %s, %s, 'data_go_kr', now())
                       ON CONFLICT (corp_code) DO UPDATE SET stock_code = EXCLUDED.stock_code, market = EXCLUDED.market,
                           sector_name = EXCLUDED.sector_name, fiscal_month = EXCLUDED.fiscal_month, collected_at = now()''',
                    to_row(corp_code, stock_code, item))
                conn.commit()
                saved += 1
            if calls % 200 == 0:
                log(f'{calls}회 호출 (저장 {saved}, 못 찾음 {len(not_found)})')
            time.sleep(CALL_INTERVAL)
    NOT_FOUND_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(NOT_FOUND_PATH, 'w', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerows([('corp_code', 'corp_name', 'stock_code', 'same_name_results'), *not_found])
    log(f'완료: 저장 {saved}, 못 찾음 {len(not_found)} ({NOT_FOUND_PATH.relative_to(ROOT).as_posix()})')


if __name__ == '__main__':
    main()
