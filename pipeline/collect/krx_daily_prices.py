'''한국거래소 일별 전 종목 시세 수집 (코스피·코스닥, 공공데이터포털 금융위원회_주식시세정보)

- 출처: 공공데이터포털 `GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2` (한국거래소 자료를 금융위원회가 개방)
  - KRX Open API(`stk_bydd_trd`·`ksq_bydd_trd`)는 2026-12-25 신규 발급·연장 중단, 2027-01-29 종료로 교체
  - 응답을 기존 KRX Open API 일별 시세 열(`COLUMNS`)로 바꿔 저장 → 적재(`load_raw.py prices`)·업종 트렌드·KOSPI PBR은 그대로 사용
  - 코스피·코스닥만 저장 (코넥스 제외). 업종 구분(`SECT_TP_NM`)은 응답에 없어 빈 값
- 기준일(basDt) 하나를 한 번에 조회 (`numOfRows=5000`으로 하루치 전 종목이 한 쪽에 들어옴)
- 휴장일·미공개일은 0건이므로 파일을 만들지 않고 건너뜀
  - D일 시세는 다음 영업일 13시 이후 공개되므로 0건인 날은 다음 실행에서 다시 조회
- 이미 받은 날짜 파일은 건너뛰므로 중단 후 다시 실행해도 이어서 수집
- 증분 수집: 시작일을 생략하면 마지막으로 저장한 날짜 다음 날부터 오늘까지 수집 (`run_all.py --schedule daily`)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/krx_daily_prices.py [시작일] [종료일] [저장 폴더]`
  - 예: `... krx_daily_prices.py 20200102 20261215`, 인자 생략 시 증분 수집
  - 저장 폴더 기본값 `data/raw/krx/daily/` (git 미포함)
- 키는 `.env`의 DATA_GO_KR_API_KEY 사용 (개발계정 일 10,000회, 하루치 1회 호출)
'''
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import requests
from dotenv import load_dotenv

URL = 'https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2'
MARKETS = ('KOSPI', 'KOSDAQ')
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'data' / 'raw' / 'krx' / 'daily'
COLUMNS = ['BAS_DD', 'ISU_CD', 'ISU_NM', 'MKT_NM', 'SECT_TP_NM', 'TDD_CLSPRC', 'CMPPREVDD_PRC', 'FLUC_RT',
           'TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'ACC_TRDVOL', 'ACC_TRDVAL', 'MKTCAP', 'LIST_SHRS']
# 금융위 응답 항목 → KRX Open API 열 (SECT_TP_NM은 대응 항목 없음)
FIELD_MAP = {'basDt': 'BAS_DD', 'srtnCd': 'ISU_CD', 'itmsNm': 'ISU_NM', 'mrktCtg': 'MKT_NM', 'clpr': 'TDD_CLSPRC',
             'vs': 'CMPPREVDD_PRC', 'fltRt': 'FLUC_RT', 'mkp': 'TDD_OPNPRC', 'hipr': 'TDD_HGPRC', 'lopr': 'TDD_LWPRC',
             'trqu': 'ACC_TRDVOL', 'trPrc': 'ACC_TRDVAL', 'mrktTotAmt': 'MKTCAP', 'lstgStCnt': 'LIST_SHRS'}
PAGE_SIZE = 5000

load_dotenv(ROOT / '.env')
API_KEY = unquote(os.getenv('DATA_GO_KR_API_KEY', ''))  # 포털의 인코딩 키를 그대로 넘기면 이중 인코딩


def fetch_items(bas_dd):
    '''하루치 전 시장 시세 응답 항목 목록. 휴장일·미공개일이면 빈 목록'''
    params = {'serviceKey': API_KEY, 'resultType': 'json', 'numOfRows': PAGE_SIZE, 'pageNo': 1, 'basDt': bas_dd}
    for attempt in range(3):  # 일시적인 오류는 재시도
        try:
            res = requests.get(URL, params=params, timeout=60)
            res.raise_for_status()
            body = res.json()['response']['body']
            items = body['items']['item'] if body['items'] else []
            if int(body['totalCount']) > len(items):
                raise RuntimeError(f'{bas_dd}: 한 쪽에 다 들어오지 않음 ({body["totalCount"]}건)')
            return items
        except (requests.RequestException, ValueError, KeyError, TypeError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f'{bas_dd}: 호출 실패')


def to_krx_frame(items):
    '''금융위 응답 항목을 KRX Open API 열의 DataFrame으로. 코스피·코스닥만, 항목이 없으면 빈 DataFrame'''
    rows = [{FIELD_MAP.get(key, key): value for key, value in it.items()} for it in items if it.get('mrktCtg') in MARKETS]
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows).reindex(columns=COLUMNS)
    frame['SECT_TP_NM'] = ''
    return frame


def fetch_day(bas_dd):
    '''하루치 코스피·코스닥 전 종목 시세 (KRX Open API 열). 휴장일이면 빈 DataFrame'''
    return to_krx_frame(fetch_items(bas_dd))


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
        raise SystemExit('.env에 DATA_GO_KR_API_KEY가 없음')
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
