'''한국거래소 KRX Open API 일별 전 종목 시세 수집 (코스피·코스닥)

- 기준일(basDd) 하나에 시장별 1회씩 호출 (`stk_bydd_trd` 코스피, `ksq_bydd_trd` 코스닥)
- 두 시장을 합쳐 날짜별 CSV 하나로 저장. 휴장일·미공개일은 0건이므로 파일을 만들지 않고 건너뜀
  - 거래소는 D일 시세를 D+1일 아침에 공개하므로 당일 0건은 다음 실행에서 다시 조회
- 이미 받은 날짜 파일은 건너뛰므로 중단 후 다시 실행해도 이어서 수집
- 증분 수집: 시작일을 생략하면 마지막으로 저장한 날짜 다음 날부터 오늘까지 수집 (`run_all.py --schedule daily`)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/krx_daily_prices.py [시작일] [종료일] [저장 폴더]`
  - 예: `... krx_daily_prices.py 20261124 20261202`, 인자 생략 시 증분 수집
  - 저장 폴더 기본값 `data/raw/krx/daily/` (git 미포함)
- 키는 `.env`의 KRX_API_KEY 사용 (KRX Open API 서비스별 이용 신청 필요, 일 10,000회 한도)
'''
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

BASE_URL = 'https://data-dbg.krx.co.kr/svc/apis/sto/'
ENDPOINTS = {'KOSPI': 'stk_bydd_trd', 'KOSDAQ': 'ksq_bydd_trd'}
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'data' / 'raw' / 'krx' / 'daily'
COLUMNS = ['BAS_DD', 'ISU_CD', 'ISU_NM', 'MKT_NM', 'SECT_TP_NM', 'TDD_CLSPRC', 'CMPPREVDD_PRC', 'FLUC_RT',
           'TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'ACC_TRDVOL', 'ACC_TRDVAL', 'MKTCAP', 'LIST_SHRS']

load_dotenv(ROOT / '.env')
API_KEY = os.getenv('KRX_API_KEY', '')


def fetch_market(endpoint, bas_dd):
    '''한 시장의 하루치 전 종목 시세 목록. 휴장일이면 빈 목록'''
    for attempt in range(3):  # 일시적인 오류는 재시도
        try:
            res = requests.get(BASE_URL + endpoint, params={'basDd': bas_dd},
                               headers={'AUTH_KEY': API_KEY}, timeout=60)
            res.raise_for_status()
            return res.json()['OutBlock_1']
        except (requests.RequestException, ValueError, KeyError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f'{endpoint} {bas_dd}: 호출 실패')


def fetch_day(bas_dd):
    '''하루치 코스피·코스닥 전 종목 시세. 휴장일이면 빈 DataFrame'''
    items = []
    for endpoint in ENDPOINTS.values():
        items += fetch_market(endpoint, bas_dd)
    return pd.DataFrame(items, columns=COLUMNS) if items else pd.DataFrame()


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
    '''start~end 평일의 전 종목 시세를 날짜별 CSV로 저장. 새로 저장한 날짜 수 반환

    - start 생략: 마지막 저장 날짜 다음 날부터 (증분 수집)
    - end 생략: 오늘까지
    '''
    if not API_KEY:
        raise SystemExit('.env에 KRX_API_KEY가 없음')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    start = start or next_start(out_dir)
    if start is None:
        raise SystemExit('저장된 시세 파일이 없음. 첫 수집은 시작일을 지정해 실행')
    end = end or date.today()
    if start > end:
        print(f'새로 받을 날짜 없음 (마지막 저장일 {start - timedelta(days=1)})', flush=True)
        return 0

    saved = 0
    for day in weekdays(start, end):
        bas_dd = day.strftime('%Y%m%d')
        path = out_dir / f'{bas_dd}.csv'
        if path.exists():
            continue
        frame = fetch_day(bas_dd)
        if not frame.empty:
            frame.to_csv(path, index=False, encoding='utf-8-sig')
            saved += 1
        print(f'{bas_dd}: {len(frame)}건', flush=True)
        time.sleep(0.1)
    print(f'완료: {start}~{end}, 새로 저장 {saved}일', flush=True)
    return saved


def parse_day(text):
    return datetime.strptime(text, '%Y%m%d').date()


if __name__ == '__main__':
    run(start=parse_day(sys.argv[1]) if len(sys.argv) > 1 else None,
        end=parse_day(sys.argv[2]) if len(sys.argv) > 2 else None,
        out_dir=Path(sys.argv[3]) if len(sys.argv) > 3 else OUT_DIR)
