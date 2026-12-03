'''한국은행 ECOS 국고채 금리 수집 (시장금리 일별)

- API: `https://ecos.bok.or.kr/api/StatisticSearch/<키>/json/kr/<시작>/<끝>/817Y002/D/<시작일>/<종료일>/<항목>` (`.env`의 `ECOS_API_KEY`)
- 통계표 `817Y002`(시장금리 일별)의 국고채 8개 만기. 만기 1개 = 1회 호출 (한 번에 최대 100,000행)
- 기간: 최근 5년. 매번 전체 기간을 다시 받아 파일을 덮어씀 (8회 호출, 5초 안팎이라 증분 처리 불필요)
- 결과: `data/raw/ecos/ktb_daily.csv` (git 미포함). 열: indicator_code, obs_date, value, unit, item_code, item_name
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/ecos_rates.py`
'''
import csv
import time
from datetime import date
from pathlib import Path

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
ENV = dotenv_values(ROOT / '.env')
OUT_PATH = ROOT / 'data' / 'raw' / 'ecos' / 'ktb_daily.csv'
STAT_CODE = '817Y002'
YEARS = 5

# ECOS 항목 코드 -> raw_indicators.indicator_code
ITEMS = {
    '010190000': 'KTB1Y', '010195000': 'KTB2Y', '010200000': 'KTB3Y', '010200001': 'KTB5Y',
    '010210000': 'KTB10Y', '010220000': 'KTB20Y', '010230000': 'KTB30Y', '010240000': 'KTB50Y',
}
UNITS = {'연%': '%'}


def fetch(item, start, end, key):
    url = (f'https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/100000/'
           f'{STAT_CODE}/D/{start:%Y%m%d}/{end:%Y%m%d}/{item}')
    for attempt in range(3):
        try:
            data = requests.get(url, timeout=60).json()
            break
        except (requests.RequestException, ValueError):
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f'{item}: 호출 실패')
    if 'StatisticSearch' not in data:  # 오류 응답은 {"RESULT": {"CODE": ..., "MESSAGE": ...}}
        raise RuntimeError(f'{item}: {data.get("RESULT")}')
    return data['StatisticSearch'].get('row', [])


def to_rows(item, rows):
    '''ECOS 응답 행을 CSV 행으로. 값이 비어 있는 날은 제외'''
    for r in rows:
        value = (r.get('DATA_VALUE') or '').strip()
        if not value:
            continue
        yield {
            'indicator_code': ITEMS[item], 'obs_date': r['TIME'], 'value': value,
            'unit': UNITS.get(r.get('UNIT_NAME'), r.get('UNIT_NAME')), 'item_code': item, 'item_name': r.get('ITEM_NAME1'),
        }


def run(today=None):
    key = ENV.get('ECOS_API_KEY')
    if not key:
        raise SystemExit('.env에 ECOS_API_KEY가 없음')
    today = today or date.today()
    start = date(today.year - YEARS, today.month, 1)
    rows = []
    for item in ITEMS:
        got = list(to_rows(item, fetch(item, start, today, key)))
        print(f'{ITEMS[item]}: {len(got):,}행', flush=True)
        rows += got
        time.sleep(0.3)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_PATH.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['indicator_code', 'obs_date', 'value', 'unit', 'item_code', 'item_name'])
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(OUT_PATH)  # 다 받은 뒤에 바꿔 써서 중간 실패 시 이전 파일 유지
    print(f'완료: {start} ~ {today}, {len(rows):,}행', flush=True)


if __name__ == '__main__':
    run()
