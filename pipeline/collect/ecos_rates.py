'''한국은행 ECOS 국고채 금리(일별) 수집 → raw_indicators

- 통계표 817Y002 "1.3.2.1. 시장금리(일별)", 단위 연% (2026-12-02 StatisticItemList로 항목 코드 확인)
  | 지표 코드 | 항목 코드 | 항목 |
  | KTB1Y | 010190000 | 국고채(1년) |
  | KTB3Y | 010200000 | 국고채(3년) |
  | KTB5Y | 010200001 | 국고채(5년) |
  | KTB10Y | 010210000 | 국고채(10년) |
- 호출: https://ecos.bok.or.kr/api/StatisticSearch/{키}/json/kr/{시작 번호}/{끝 번호}/{통계표}/D/{시작일}/{종료일}/{항목}
  - 한 번에 PAGE_ROWS행씩 나눠 조회. 데이터가 없으면 RESULT.CODE = INFO-200
- 증분: 지표마다 마지막 관측일 다음 날부터 오늘까지. 처음에는 최근 5년
- 키: .env의 ECOS_API_KEY. 키가 주소에 들어가므로 오류 메시지에서 키를 지워 출력
- 실행 (저장소 루트): python pipeline/collect/ecos_rates.py [--start 2021-12-01]
'''
import argparse
import sys
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from load_raw import ENV, connect, log  # noqa: E402

BASE_URL = 'https://ecos.bok.or.kr/api/StatisticSearch'
STAT_CODE = '817Y002'
SERIES = {'KTB1Y': '010190000', 'KTB3Y': '010200000', 'KTB5Y': '010200001', 'KTB10Y': '010210000'}
UNIT = '연%'
PAGE_ROWS = 1000
CALL_INTERVAL = 0.3
NO_DATA = 'INFO-200'


class EcosError(Exception):
    pass


def page_url(key, start_no, end_no, item_code, start, end):
    return (f'{BASE_URL}/{key}/json/kr/{start_no}/{end_no}/{STAT_CODE}/D/'
            f'{start:%Y%m%d}/{end:%Y%m%d}/{item_code}')


def parse_rows(payload: dict) -> tuple[int, list[tuple[date, Decimal]]]:
    '''응답 JSON → (전체 행 수, [(관측일, 값)]). 데이터 없음(INFO-200)은 (0, []), 그 밖의 오류는 EcosError'''
    if 'RESULT' in payload:
        result = payload['RESULT']
        if result.get('CODE') == NO_DATA:
            return 0, []
        raise EcosError(f'{result.get("CODE")} {result.get("MESSAGE")}')
    search = payload['StatisticSearch']
    rows = []
    for row in search.get('row', []):
        try:
            value = Decimal(str(row['DATA_VALUE']).replace(',', ''))
        except (InvalidOperation, KeyError, TypeError):
            continue  # 값이 비어 있는 날은 건너뜀
        t = row['TIME']
        rows.append((date(int(t[:4]), int(t[4:6]), int(t[6:8])), value))
    return int(search.get('list_total_count', 0)), rows


def fetch_series(session, key, item_code, start, end):
    out, start_no = [], 1
    while True:
        url = page_url(key, start_no, start_no + PAGE_ROWS - 1, item_code, start, end)
        try:
            response = session.get(url, timeout=60)
            response.raise_for_status()
            total, rows = parse_rows(response.json())
        except (requests.RequestException, ValueError) as exc:
            raise EcosError(str(exc).replace(key, '***')) from None  # 주소에 든 키가 출력되지 않게
        out += rows
        time.sleep(CALL_INTERVAL)
        if start_no + PAGE_ROWS > total:
            return out
        start_no += PAGE_ROWS


def last_dates(conn) -> dict[str, date]:
    rows = conn.execute("SELECT indicator_code, max(obs_date) FROM raw_indicators WHERE source = 'ecos' GROUP BY 1").fetchall()
    return dict(rows)


def save(conn, code, rows):
    with conn.cursor() as cur:
        cur.executemany(
            '''INSERT INTO raw_indicators (indicator_code, obs_date, value, unit, frequency, source, collected_at)
               VALUES (%s, %s, %s, %s, 'D', 'ecos', now())
               ON CONFLICT (indicator_code, obs_date) DO UPDATE SET value = EXCLUDED.value, collected_at = now()''',
            [(code, d, v, UNIT) for d, v in rows])
    conn.commit()


def main():
    parser = argparse.ArgumentParser(description='한국은행 ECOS 국고채 금리 수집')
    parser.add_argument('--start', type=date.fromisoformat, help='시작일 (생략 시 지표별 마지막 관측일 다음 날, 처음은 5년 전)')
    parser.add_argument('--end', type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    key = ENV.get('ECOS_API_KEY')
    if not key:
        sys.exit('.env에 ECOS_API_KEY가 없음')
    session = requests.Session()
    with connect() as conn:
        last = last_dates(conn)
        for code, item in SERIES.items():
            start = args.start or (last[code] + timedelta(days=1) if code in last else args.end - timedelta(days=5 * 365))
            if start > args.end:
                log(f'{code}: 새 기간 없음')
                continue
            rows = fetch_series(session, key, item, start, args.end)
            save(conn, code, rows)
            log(f'{code}: {start} ~ {args.end} {len(rows)}건 저장')


if __name__ == '__main__':
    main()
