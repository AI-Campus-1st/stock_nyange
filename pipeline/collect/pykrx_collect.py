'''pykrx 과거 수정주가·KOSPI·KOSDAQ 지수·KOSPI 투자지표 수집

- 수정주가: 현재 상장 보통주(코스피·코스닥) + 2015년 이후 상장폐지 보통주(코스피·코스닥·코넥스)
  - 종목별 CSV `data/raw/pykrx/adjusted/<종목코드>.csv`, 대상 목록 `adjusted_targets.csv`
  - pykrx가 Naver 금융에서 받는 값 (`adjusted=True`). 상장폐지 종목은 폐지일 전날까지
  - 이미 받은 종목 파일은 건너뜀. 분할·병합으로 과거 수정주가가 바뀌므로 수시로 `--refresh` 실행
  - 받지 못한 종목은 `adjusted_failed.csv`에 기록하고 계속 진행
- 지수: KOSPI(`1001`)·KOSDAQ(`2001`) 일별 OHLCV `index/kospi_ohlcv.csv`, `index/kosdaq_ohlcv.csv`
  - 2015~2019년 과거 지수 보관용 수동 실행. 일 갱신은 `fsc_index.py`(금융위원회_지수시세정보)로 이전
- 투자지표: KOSPI(`1001`) 일별 PER·PBR·배당수익률 `index/kospi_fundamental.csv`
  - 보류: 금융위원회 데이터셋에 대응 항목이 없고 사용하는 곳이 없어 `run_all.py` daily에서 제외 (수동 실행만)
  - 2026-12-25 정보데이터시스템 미구매 회원 정보 파기 후 수집 가능 여부 미확인
- 지수·투자지표는 증분 수집: 파일의 마지막 날짜 다음 날부터 어제까지 받아 뒤에 이어 붙임
- 종료일 기본값은 어제: 장중에 받은 당일 값(거래량 일부, PER 0 등)이 저장되면 증분 수집으로는 다시 고쳐지지 않으므로 확정된 날까지만 수집
- 로그인: `.env`의 KRX_ID·KRX_PW (한국거래소 정보데이터시스템 회원)
  - 로그인 실패 상태로 호출을 계속하면 pykrx가 호출마다 로그인을 다시 시도해 계정이 잠기므로 즉시 종료
  - pykrx가 출력하는 로그인 안내(아이디 포함)는 화면에 내보내지 않음
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/pykrx_collect.py 대상... [--start YYYYMMDD] [--end YYYYMMDD] [--refresh] [--limit N]`
  - 대상: `adjusted`, `index`, `fundamental` 중 하나 이상
  - 예: `... pykrx_collect.py adjusted --limit 5`, `... pykrx_collect.py index fundamental`
- 저장 폴더 `data/raw/pykrx/` (git 미포함), 파일 인코딩 utf-8-sig
'''
import argparse
import contextlib
import io
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'data' / 'raw' / 'pykrx'
START = date(2015, 1, 2)
INDEXES = {'kospi': '1001', 'kosdaq': '2001'}
FUNDAMENTAL_INDEX = '1001'
INTERVAL = 1  # 호출 간격(초)
ENCODING = 'utf-8-sig'

ADJUSTED_COLUMNS = {'시가': 'open', '고가': 'high', '저가': 'low', '종가': 'close', '거래량': 'volume', '등락률': 'change_pct'}
INDEX_COLUMNS = {'시가': 'open', '고가': 'high', '저가': 'low', '종가': 'close', '거래량': 'volume',
                 '거래대금': 'trading_value', '상장시가총액': 'market_cap'}
FUNDAMENTAL_COLUMNS = {'종가': 'close', '등락률': 'change_pct', 'PER': 'per', 'PBR': 'pbr', '배당수익률': 'dividend_yield'}
DECIMAL_COLUMNS = ('open', 'high', 'low', 'close', 'change_pct', 'per', 'pbr', 'dividend_yield')  # float32 오차 제거용 반올림 대상

load_dotenv(ROOT / '.env')  # pykrx가 import 시 환경 변수로 로그인하므로 import보다 먼저 실행
stock = None  # login() 후 pykrx.stock 모듈. 테스트에서는 가짜 객체로 교체


def login():
    '''pykrx 로그인 후 stock 모듈 반환. 실패하면 더 호출하지 않고 종료'''
    global stock
    if stock is not None:
        return stock
    if not (os.getenv('KRX_ID') and os.getenv('KRX_PW')):
        raise SystemExit('.env에 KRX_ID·KRX_PW가 없음')
    with contextlib.redirect_stdout(io.StringIO()):  # 로그인 안내에 아이디가 포함되므로 가림
        from pykrx import stock as module
        from pykrx.website.comm import auth
    if auth._auth_session is None:
        raise SystemExit('KRX 로그인 실패: 반복 시도 시 계정이 잠기므로 종료. 정보데이터시스템에서 아이디·비밀번호 확인')
    stock = module
    return stock


def quiet(func, *args, **kwargs):
    '''pykrx 호출. 세션 갱신 시 다시 출력되는 로그인 안내를 가림'''
    with contextlib.redirect_stdout(io.StringIO()):
        return func(*args, **kwargs)


def default_end():
    '''종료일 기본값: 어제 (당일은 장 마감 전 값이 섞이므로 제외)'''
    return date.today() - timedelta(days=1)


def is_common(code):
    '''보통주 여부 (종목코드 끝자리 0)'''
    return str(code).endswith('0')


def ymd(day):
    return day.strftime('%Y%m%d')


def delisted_listing():
    '''FinanceDataReader 상장폐지 목록 (테스트에서 교체)'''
    import FinanceDataReader as fdr
    return fdr.StockListing('KRX-DELISTING')


def listed_stocks(base_day):
    '''기준일의 코스피·코스닥 상장 종목 (종목코드, 종목명, 시장)'''
    rows = []
    for market in ('KOSPI', 'KOSDAQ'):
        for code in quiet(stock.get_market_ticker_list, ymd(base_day), market=market):
            rows.append({'stock_code': code, 'name': quiet(stock.get_market_ticker_name, code), 'market': market})
    return pd.DataFrame(rows, columns=['stock_code', 'name', 'market'])


def load_targets(base_day, out_dir=OUT_DIR):
    '''현재 상장 보통주 + 2015년 이후 상장폐지 보통주. 같은 종목코드는 상장 쪽 사용. adjusted_targets.csv로 저장'''
    listed = listed_stocks(base_day)
    listed = listed[listed['stock_code'].map(is_common)].assign(status='listed', delisted_on='')

    delisted = delisted_listing()
    delisted_on = pd.to_datetime(delisted['DelistingDate'], errors='coerce')
    mask = (delisted['SecuGroup'] == '주권') & (delisted_on >= pd.Timestamp(START)) & delisted['Symbol'].map(is_common)
    delisted = pd.DataFrame({
        'stock_code': delisted.loc[mask, 'Symbol'],
        'name': delisted.loc[mask, 'Name'],
        'market': delisted.loc[mask, 'Market'],
        'status': 'delisted',
        'delisted_on': delisted_on[mask].dt.strftime('%Y-%m-%d'),
    })
    delisted = delisted[~delisted['stock_code'].isin(listed['stock_code'])]
    delisted = delisted.sort_values('delisted_on').drop_duplicates('stock_code', keep='last')  # 재상장 후 재폐지는 마지막 폐지 기준

    targets = pd.concat([listed, delisted], ignore_index=True)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    targets.to_csv(out_dir / 'adjusted_targets.csv', index=False, encoding=ENCODING)
    return targets


def normalize(frame, columns):
    '''pykrx 한글 칼럼 → 저장 칼럼, 날짜 인덱스 → trade_date(YYYY-MM-DD)'''
    out = frame.rename(columns=columns)[list(columns.values())].copy()
    for column in out.columns:
        if column in DECIMAL_COLUMNS:
            out[column] = out[column].astype(float).round(2)
    out.insert(0, 'trade_date', pd.to_datetime(frame.index).strftime('%Y-%m-%d'))
    return out.reset_index(drop=True)


def fetch_adjusted(code, start, end):
    '''한 종목의 start~end 수정주가 (저장 칼럼). 일시 오류는 3회 재시도'''
    for attempt in range(3):
        try:
            frame = quiet(stock.get_market_ohlcv, ymd(start), ymd(end), code, adjusted=True)
            break
        except Exception:  # noqa: BLE001 - pykrx가 연결·파싱 오류를 여러 종류로 던짐
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    out = normalize(frame, ADJUSTED_COLUMNS)
    out.insert(1, 'stock_code', code)
    return out


def latest_business_day():
    '''어제 이전 가장 가까운 영업일 (상장 종목 목록 기준일). 장 마감 전 당일 목록이 비는 경우를 피함'''
    yesterday = ymd(date.today() - timedelta(days=1))
    return datetime.strptime(quiet(stock.get_nearest_business_day_in_a_week, yesterday), '%Y%m%d').date()


def collect_adjusted(start=START, end=None, refresh=False, limit=None, out_dir=OUT_DIR):
    '''수정주가 대상 종목별 CSV 저장. 새로 저장한 종목 수 반환'''
    end = end or default_end()
    out_dir = Path(out_dir)
    adjusted_dir = out_dir / 'adjusted'
    adjusted_dir.mkdir(parents=True, exist_ok=True)
    targets = load_targets(latest_business_day(), out_dir)
    if limit:
        targets = targets.head(limit)
    print(f'수정주가 대상 {len(targets)}종목 (상장 {(targets["status"] == "listed").sum()}, '
          f'폐지 {(targets["status"] == "delisted").sum()})', flush=True)

    saved, failed = 0, []
    for number, row in enumerate(targets.itertuples(index=False), start=1):
        path = adjusted_dir / f'{row.stock_code}.csv'
        if path.exists() and not refresh:
            continue
        last_day = end
        if row.status == 'delisted':
            last_day = min(end, date.fromisoformat(row.delisted_on) - timedelta(days=1))
        if last_day < start:
            continue
        try:
            frame = fetch_adjusted(row.stock_code, start, last_day)
        except Exception as error:  # noqa: BLE001 - 종목 하나의 실패로 전체를 멈추지 않음
            failed.append({'stock_code': row.stock_code, 'status': row.status, 'error': f'{type(error).__name__}: {error}'[:200]})
            continue
        finally:
            time.sleep(INTERVAL)
        if frame.empty:
            if number == 1 and row.status == 'listed':
                raise RuntimeError('빈 응답: KRX_ID·KRX_PW 확인')
            failed.append({'stock_code': row.stock_code, 'status': row.status, 'error': 'empty'})
            continue
        frame.to_csv(path, index=False, encoding=ENCODING)
        saved += 1
        if number % 100 == 0:
            print(f'{number}/{len(targets)} 진행, 새로 저장 {saved}, 실패 {len(failed)}', flush=True)

    pd.DataFrame(failed, columns=['stock_code', 'status', 'error']).to_csv(
        out_dir / 'adjusted_failed.csv', index=False, encoding=ENCODING)
    print(f'수정주가 완료: 새로 저장 {saved}종목, 실패 {len(failed)}종목', flush=True)
    return saved


def next_start(path):
    '''파일의 마지막 trade_date 다음 날. 파일이 없으면 START'''
    path = Path(path)
    if not path.exists():
        return START
    days = pd.read_csv(path, usecols=['trade_date'], encoding=ENCODING)['trade_date']
    if days.empty:
        return START
    return date.fromisoformat(max(days)) + timedelta(days=1)


def weekday_count(start, end):
    return sum(1 for offset in range((end - start).days + 1) if (start + timedelta(days=offset)).weekday() < 5)


def append_incremental(path, fetch, columns, start=None, end=None):
    '''start(생략 시 증분 시작일)~end를 받아 파일 뒤에 이어 붙임. 새로 붙인 행 수 반환

    - 평일 5일 이상 구간이 0건이면 로그인 실패로 보고 RuntimeError
    '''
    path = Path(path)
    start = start or next_start(path)
    end = end or default_end()
    if start > end:
        print(f'{path.name}: 새로 받을 날짜 없음', flush=True)
        return 0
    frame = fetch(ymd(start), ymd(end))
    time.sleep(INTERVAL)
    if frame.empty:
        if weekday_count(start, end) >= 5:
            raise RuntimeError('빈 응답: KRX_ID·KRX_PW 확인')
        print(f'{path.name}: {start}~{end} 0건', flush=True)
        return 0
    new = normalize(frame, columns)
    if path.exists():
        old = pd.read_csv(path, encoding=ENCODING, dtype={'trade_date': str})
        new = pd.concat([old, new], ignore_index=True).drop_duplicates('trade_date', keep='last')
    new = new.sort_values('trade_date').reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(path, index=False, encoding=ENCODING)
    print(f'{path.name}: {start}~{end} {len(frame)}행 추가, 전체 {len(new)}행', flush=True)
    return len(frame)


def collect_index(start=None, end=None, out_dir=OUT_DIR):
    '''KOSPI·KOSDAQ 지수 증분 수집'''
    for name, ticker in INDEXES.items():
        append_incremental(Path(out_dir) / 'index' / f'{name}_ohlcv.csv',
                           lambda s, e, t=ticker: quiet(stock.get_index_ohlcv, s, e, t), INDEX_COLUMNS, start, end)


def collect_fundamental(start=None, end=None, out_dir=OUT_DIR):
    '''KOSPI 투자지표(PER·PBR·배당수익률) 증분 수집'''
    append_incremental(Path(out_dir) / 'index' / 'kospi_fundamental.csv',
                       lambda s, e: quiet(stock.get_index_fundamental, s, e, FUNDAMENTAL_INDEX),
                       FUNDAMENTAL_COLUMNS, start, end)


def run(targets=('index', 'fundamental'), start=None, end=None, refresh=False, limit=None, out_dir=OUT_DIR):
    '''run_all.py와 명령줄의 공통 진입점'''
    unknown = set(targets) - {'adjusted', 'index', 'fundamental'}
    if unknown:
        raise SystemExit(f'알 수 없는 대상: {sorted(unknown)}')
    login()
    if 'adjusted' in targets:
        collect_adjusted(start or START, end, refresh, limit, out_dir)
    if 'index' in targets:
        collect_index(start, end, out_dir)
    if 'fundamental' in targets:
        collect_fundamental(start, end, out_dir)


def parse_day(text):
    return datetime.strptime(text, '%Y%m%d').date()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='pykrx 수정주가·지수·투자지표 수집')
    parser.add_argument('targets', nargs='+', choices=['adjusted', 'index', 'fundamental'])
    parser.add_argument('--start', type=parse_day, help='시작일 YYYYMMDD (생략 시 2015-01-02 또는 증분 시작일)')
    parser.add_argument('--end', type=parse_day, help='종료일 YYYYMMDD (생략 시 어제)')
    parser.add_argument('--refresh', action='store_true', help='수정주가 기존 파일도 다시 받음')
    parser.add_argument('--limit', type=int, help='수정주가 대상 앞 N종목만 (시험용)')
    args = parser.parse_args()
    run(args.targets, args.start, args.end, args.refresh, args.limit)
