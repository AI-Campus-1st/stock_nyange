'''KOSPI·KOSDAQ 지수 일별 시세 수집 (공공데이터포털 금융위원회_지수시세정보)

- 출처: 공공데이터포털 `GetMarketIndexInfoService_V2/getStockMarketIndex_V2` (한국거래소 자료를 금융위원회가 개방)
  - pykrx 지수(정보데이터시스템 로그인)는 2026-12-25 미구매 회원 정보 파기로 로그인할 수 없게 되어 교체
  - KOSPI 투자지표(PER·PBR·배당수익률)는 이 데이터셋에 없어 `pykrx_collect.py fundamental` 유지
- 지수: 지수명(`idxNm`) `코스피`·`코스닥`. 응답 지수명이 정확히 같은 행만 사용
- 제공 기간: 2020-01-02부터. D일 시세는 다음 영업일 13시 이후 공개
- 증분 수집: 파일의 마지막 날짜 다음 날부터 오늘까지 기간 조회(`beginBasDt`·`endBasDt`)로 받아 뒤에 이어 붙임
  - `endBasDt`는 그 날짜를 포함하지 않으므로 종료일 다음 날을 넘김 (2026-12-16 확인)
  - 파일이 없으면 2020-01-02부터
  - 같은 날짜는 새로 받은 값으로 교체
- 저장: `data/raw/fsc/index/kospi_ohlcv.csv`, `kosdaq_ohlcv.csv` (git 미포함, utf-8-sig)
  - 열: trade_date(YYYY-MM-DD), open, high, low, close, volume, trading_value, market_cap (pykrx 지수 파일과 같은 열)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/fsc_index.py [--start YYYYMMDD] [--end YYYYMMDD]`
- 키는 `.env`의 DATA_GO_KR_API_KEY 사용
'''
import argparse
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import requests
from dotenv import load_dotenv

URL = 'https://apis.data.go.kr/1160100/GetMarketIndexInfoService_V2/getStockMarketIndex_V2'
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'data' / 'raw' / 'fsc' / 'index'
START = date(2020, 1, 2)
INDEXES = {'kospi': '코스피', 'kosdaq': '코스닥'}
FIELD_MAP = {'basDt': 'trade_date', 'mkp': 'open', 'hipr': 'high', 'lopr': 'low', 'clpr': 'close',
             'trqu': 'volume', 'trPrc': 'trading_value', 'lstgMrktTotAmt': 'market_cap'}
COLUMNS = list(FIELD_MAP.values())
PAGE_SIZE = 1000
ENCODING = 'utf-8-sig'

load_dotenv(ROOT / '.env')
API_KEY = unquote(os.getenv('DATA_GO_KR_API_KEY', ''))  # 포털의 인코딩 키를 그대로 넘기면 이중 인코딩


def ymd(day):
    return day.strftime('%Y%m%d')


def fetch_page(index_name, begin, end, page):
    '''한 쪽의 (전체 건수, 항목 목록). 일시적인 오류는 3회 재시도'''
    params = {'serviceKey': API_KEY, 'resultType': 'json', 'numOfRows': PAGE_SIZE, 'pageNo': page,
              'idxNm': index_name, 'beginBasDt': begin, 'endBasDt': end}
    for attempt in range(3):
        try:
            res = requests.get(URL, params=params, timeout=60)
            res.raise_for_status()
            body = res.json()['response']['body']
            return int(body['totalCount']), (body['items']['item'] if body['items'] else [])
        except (requests.RequestException, ValueError, KeyError, TypeError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f'{index_name} {begin}~{end} {page}쪽: 호출 실패')


def fetch_range(index_name, begin, end):
    '''begin~end(YYYYMMDD) 지수 응답 항목 전체. 쪽 단위로 나눠 받음'''
    items, page = [], 1
    while True:
        total, chunk = fetch_page(index_name, begin, end, page)
        items += chunk
        if not chunk or len(items) >= total:
            return items
        page += 1
        time.sleep(0.1)


def to_frame(items, index_name):
    '''응답 항목 → 저장 열 DataFrame. 지수명이 정확히 같은 행만, 날짜 오름차순'''
    rows = [{FIELD_MAP[k]: it.get(k) for k in FIELD_MAP} for it in items if it.get('idxNm') == index_name]
    frame = pd.DataFrame(rows, columns=COLUMNS)
    if frame.empty:
        return frame
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], format='%Y%m%d').dt.strftime('%Y-%m-%d')
    for column in COLUMNS[1:]:
        frame[column] = pd.to_numeric(frame[column], errors='coerce')
    return frame.sort_values('trade_date').reset_index(drop=True)


def next_start(path):
    '''파일의 마지막 trade_date 다음 날. 파일이 없거나 비어 있으면 START'''
    path = Path(path)
    if not path.exists():
        return START
    days = pd.read_csv(path, usecols=['trade_date'], encoding=ENCODING)['trade_date']
    if days.empty:
        return START
    return date.fromisoformat(max(days)) + timedelta(days=1)


def append_incremental(path, index_name, start=None, end=None):
    '''start(생략 시 증분 시작일)~end를 받아 파일 뒤에 이어 붙임. 새로 받은 행 수 반환'''
    path = Path(path)
    start = start or next_start(path)
    end = end or date.today()
    if start > end:
        print(f'{path.name}: 새로 받을 날짜 없음', flush=True)
        return 0
    new = to_frame(fetch_range(index_name, ymd(start), ymd(end + timedelta(days=1))), index_name)  # endBasDt는 미포함
    if new.empty:
        print(f'{path.name}: {start}~{end} 0건', flush=True)
        return 0
    count = len(new)
    if path.exists():
        old = pd.read_csv(path, encoding=ENCODING, dtype={'trade_date': str})
        new = pd.concat([old, new], ignore_index=True).drop_duplicates('trade_date', keep='last')
    new = new.sort_values('trade_date').reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(path, index=False, encoding=ENCODING)
    print(f'{path.name}: {start}~{end} {count}행 추가, 전체 {len(new)}행', flush=True)
    return count


def run(start=None, end=None, out_dir=OUT_DIR):
    '''run_all.py와 명령줄의 공통 진입점. KOSPI·KOSDAQ 지수 증분 수집'''
    if not API_KEY:
        raise SystemExit('.env에 DATA_GO_KR_API_KEY가 없음')
    for name, index_name in INDEXES.items():
        append_incremental(Path(out_dir) / f'{name}_ohlcv.csv', index_name, start, end)


def parse_day(text):
    return datetime.strptime(text, '%Y%m%d').date()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='KOSPI·KOSDAQ 지수 일별 시세 수집 (금융위원회_지수시세정보)')
    parser.add_argument('--start', type=parse_day, help='시작일 YYYYMMDD (생략 시 증분 시작일, 파일이 없으면 2020-01-02)')
    parser.add_argument('--end', type=parse_day, help='종료일 YYYYMMDD (생략 시 오늘)')
    args = parser.parse_args()
    run(args.start, args.end)
