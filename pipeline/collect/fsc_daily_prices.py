"""금융위원회 주식시세정보 일별 전 종목 시세 수집

- 기준일(basDt) 하나를 한 번에 조회 (`numOfRows=5000`으로 하루치 전 종목이 한 쪽에 들어옴)
- 휴장일은 0건이므로 파일을 만들지 않고 건너뜀
- 이미 받은 날짜 파일은 건너뛰므로 중단 후 다시 실행해도 이어서 수집
- 증분 수집: 시작일을 생략하면 마지막으로 저장한 날짜 다음 날부터 오늘까지 수집 (`run_all.py --schedule daily`)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/fsc_daily_prices.py [시작일] [종료일] [저장 폴더]`
  - 예: `... fsc_daily_prices.py 20210501 20261124`, 인자 생략 시 증분 수집
  - 저장 폴더 기본값 `data/raw/fsc/daily/` (git 미포함)
- 키는 `.env`의 DATA_GO_KR_API_KEY 사용
"""
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import requests
from dotenv import load_dotenv

URL = 'https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo'
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'data' / 'raw' / 'fsc' / 'daily'
COLUMNS = ['basDt', 'srtnCd', 'itmsNm', 'mrktCtg', 'clpr', 'mkp', 'hipr', 'lopr', 'trqu', 'trPrc',
           'lstgStCnt', 'mrktTotAmt']

load_dotenv(ROOT / '.env')
API_KEY = unquote(os.getenv('DATA_GO_KR_API_KEY', ''))


def fetch_day(bas_dt):
    """하루치 전 종목 시세. 휴장일이면 빈 DataFrame"""
    params = {'serviceKey': API_KEY, 'resultType': 'json', 'numOfRows': 5000, 'pageNo': 1, 'basDt': bas_dt}
    for attempt in range(3):  # 일시적인 오류는 재시도
        try:
            res = requests.get(URL, params=params, timeout=60)
            res.raise_for_status()
            body = res.json()['response']['body']
            items = body['items']['item'] if body['items'] else []
            if body['totalCount'] > len(items):
                raise RuntimeError(f'{bas_dt}: 한 쪽에 다 들어오지 않음 ({body["totalCount"]}건)')
            return pd.DataFrame(items, columns=COLUMNS) if items else pd.DataFrame()
        except (requests.RequestException, ValueError, KeyError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f'{bas_dt}: 호출 실패')


def weekdays(start, end):
    day = start
    while day <= end:
        if day.weekday() < 5:  # 주말 제외. 공휴일은 응답 0건으로 걸러짐
            yield day
        day += timedelta(days=1)


def next_start(out_dir):
    '''저장된 날짜 파일 중 가장 늦은 날짜의 다음 날. 파일이 없으면 None'''
    days = [p.stem for p in Path(out_dir).glob('*.csv') if p.stem.isdigit() and len(p.stem) == 8]
    if not days:
        return None
    return datetime.strptime(max(days), '%Y%m%d').date() + timedelta(days=1)


def run(start=None, end=None, out_dir=OUT_DIR):
    '''start~end 평일의 전 종목 시세를 날짜별 CSV로 저장

    - start 생략: 마지막 저장 날짜 다음 날부터 (증분 수집)
    - end 생략: 오늘까지
    '''
    if not API_KEY:
        raise SystemExit('.env에 DATA_GO_KR_API_KEY가 없음')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    start = start or next_start(out_dir)
    if start is None:
        raise SystemExit('저장된 시세 파일이 없음. 첫 수집은 시작일을 지정해 실행')
    end = end or date.today()
    if start > end:
        print(f'새로 받을 날짜 없음 (마지막 저장일 {start - timedelta(days=1)})', flush=True)
        return

    saved = 0
    for day in weekdays(start, end):
        bas_dt = day.strftime('%Y%m%d')
        path = out_dir / f'{bas_dt}.csv'
        if path.exists():
            continue
        frame = fetch_day(bas_dt)
        if not frame.empty:
            frame.to_csv(path, index=False, encoding='utf-8-sig')
            saved += 1
        if day.day == 1 or frame.empty:
            print(f'{bas_dt}: {len(frame)}건', flush=True)
        time.sleep(0.1)
    print(f'완료: {start}~{end}, 새로 저장 {saved}일', flush=True)


def parse_day(text):
    return datetime.strptime(text, '%Y%m%d').date()


if __name__ == '__main__':
    run(start=parse_day(sys.argv[1]) if len(sys.argv) > 1 else None,
        end=parse_day(sys.argv[2]) if len(sys.argv) > 2 else None,
        out_dir=Path(sys.argv[3]) if len(sys.argv) > 3 else OUT_DIR)
