'''업종 대장주와 업종 트렌드 지표 (F-33)

- 업종 분류: 한국거래소 KRICS(KRX Industry Classification Standard) 중분류 24개
  - KRICS 단계: 대분류 9, 중분류 24, 소분류 60, 세분류 129. 업종명(`sector_name`)은 중분류명 (예: 반도체 및 디스플레이)
  - 담당자가 정보데이터시스템에서 중분류별 .xls를 직접 내려받아 `data/raw/krx/krics/`에 둠 (자동 수집 금지, `docs/data_spec.md` 이용 조건)
  - 파일 이름: `대분류-중분류(코드).xls` (예: `정보기술-반도체 및 디스플레이(50-30).xls`). 중분류명은 파일 이름에서 가져옴
  - 필요한 열: 종목코드, 종목명, 상장시가총액 (열 이름이 조금 달라도 아래 COLUMN_ALIASES로 맞춤). 읽기에 `xlrd` 필요
  - 시장 구분: 파일에 없어 KRX 일별 시세의 마지막 거래일 `MKT_NM` 사용. 시세에 없는 종목은 제외
  - KRICS 파일에 없는 종목(스팩, 해외 기업 등)은 업종이 없는 종목으로 처리
  - 업종 구성은 이 파일 기준으로 고정. 새 파일을 받기 전까지 대장주 선정도 이 파일의 시가총액 기준
- 업종 단위: (시장, 중분류명). KRICS는 두 시장 공통 분류지만 대장주·트렌드는 유가증권시장과 코스닥을 따로 묶음
- 대장주: 업종별 시가총액 상위 3개 보통주 (종목코드 끝자리가 0이 아니면 우선주로 보고 제외)
- 트렌드 지표: 대장주 3개 시가총액 합의 1·3·6개월(20·60·120거래일) 변화율과, 같은 시장 전체 시가총액 변화율의 차이
  - 시가총액 합으로 계산하므로 시가총액이 큰 대장주의 비중이 큼 (시가총액 가중)
  - 액면분할·병합은 시가총액이 그대로라 따로 보정하지 않아도 됨. 유상증자·전환사채 전환으로 늘어난 시가총액은 상승으로 잡히는 한계
  - 시장 기준도 같은 방식(시장 전체 보통주 시가총액 합)으로 계산해 비교 기준을 맞춤
- 사용자 관심 종목(수료 후 등록, F-02): 종목코드로 (시장, 업종)을 찾아 그 업종의 트렌드와 내 종목 비교를 보여 줌
  - 대장주는 내 종목을 빼고 다음 순위로 채운 3개 (내 종목이 대장주여도 다른 3개와 비교)
  - 내 종목 비교: 내 종목 시가총액 변화율 - 대장주 3개 시가총액 합 변화율
    - ±3%p 이내 "업종 흐름과 비슷", 그보다 높으면 "업종보다 강함", 낮으면 "업종보다 약함"
- 표시 원칙: 지난 기간의 흐름 요약이며 앞으로의 주가를 예측하지 않음
- 시세: KRX Open API 일별 시세 파일(`data/raw/krx/daily/*.csv`, `krx_daily_prices.py`)의 `MKTCAP`
- 결과 (git 미포함)
  - `data/processed/stock_sectors.csv`: 전체 보통주의 종목코드 -> (시장, 업종) 대응표 (관심 종목의 업종 찾기용)
  - `data/processed/sector_leaders.csv`, `data/processed/sector_trend.csv`: 업종별 대장주와 업종 트렌드
  - `data/processed/watchlist_sector_trend.csv`: `--stocks`를 준 경우 관심 종목별 업종 트렌드와 내 종목 비교
- DB 적재(`--load-db`, `run_all.py` daily의 `sector_trend` 단계): `stock_sectors`, `mart_sector_leaders`, `mart_sector_trend`
  - 기준일(시세 마지막 거래일) 행을 지우고 다시 넣음 → 같은 날 다시 실행해도 중복 없음, 지난 기준일 행은 이력으로 남음
  - `mart_sector_leaders.market_cap`은 기준일 시세의 시가총액 (시세에 없으면 KRICS 파일 값)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/sector_trend.py`
  - 기준일 지정: `--base-date 20261127` (없으면 시세 파일의 마지막 거래일)
  - DB 적재: `--load-db`
  - 관심 종목 시험: `--stocks 005930,000660` (서비스에서는 user_watchlist의 종목코드를 넘김)
'''
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
KRICS_DIR = ROOT / 'data' / 'raw' / 'krx' / 'krics'
PRICE_DIR = ROOT / 'data' / 'raw' / 'krx' / 'daily'
OUT_DIR = ROOT / 'data' / 'processed'

LEADER_COUNT = 3
WINDOWS = {'1m': 20, '3m': 60, '6m': 120}  # 거래일 수
TREND_THRESHOLD = 0.03  # 시장 대비 초과 수익률이 ±3%p 이상이면 강세·약세로 표시 (분포 확인 후 조정)

MARKETS = ('KOSPI', 'KOSDAQ')  # 업종 대장주·트렌드 대상 시장 (KONEX 제외)

# KRICS 파일 이름 "대분류-중분류(코드)". 대분류에 '-'가 없어 첫 '-'로 나눔
KRICS_NAME = re.compile(r'^(?P<major>[^-]+)-(?P<sector>.+)\((?P<code>\d{2}-\d{2})\)$')

# KRICS 파일의 열 이름 후보 -> 내부 이름
COLUMN_ALIASES = {
    'stock_code': ['종목코드', '단축코드'],
    'name': ['종목명', '한글 종목약명', '종목약명'],
    'market_cap': ['상장시가총액(원)', '상장시가총액', '시가총액'],
}


def normalize_market(value):
    '''시장 표기 통일: KOSDAQ GLOBAL 등은 KOSDAQ으로, 유가증권은 KOSPI로'''
    text = str(value).strip().upper()
    if 'KOSDAQ' in text or '코스닥' in text:
        return 'KOSDAQ'
    if 'KOSPI' in text or '유가' in text:
        return 'KOSPI'
    if 'KONEX' in text or '코넥스' in text:
        return 'KONEX'
    return text


def is_common_stock(code):
    '''보통주 여부: 6자리 종목코드 끝자리가 0이면 보통주'''
    code = str(code).strip()
    return len(code) == 6 and code.endswith('0')


def parse_krics_name(file_name):
    '''파일 이름 "대분류-중분류(코드).xls" -> (대분류, 중분류, 코드). 예: "정보기술-반도체 및 디스플레이(50-30)"'''
    match = KRICS_NAME.match(Path(file_name).stem)
    if not match:
        raise ValueError(f'KRICS 파일 이름 형식이 아님 ("대분류-중분류(코드).xls"): {file_name}')
    return match.group('major').strip(), match.group('sector').strip(), match.group('code')


def _pick_column(frame, key, file_name):
    for candidate in COLUMN_ALIASES[key]:
        if candidate in frame.columns:
            return frame[candidate]
    raise ValueError(f'{file_name}: "{COLUMN_ALIASES[key][0]}" 열이 없음 (현재 열: {list(frame.columns)})')


def read_krics_file(path):
    '''KRICS 중분류 .xls 한 개를 문자열 표로 읽음 (첫 행이 열 이름)'''
    import xlrd  # .xls 읽을 때만 필요 (계산·테스트는 xlrd 없이 실행)
    sheet = xlrd.open_workbook(str(path)).sheet_by_index(0)
    rows = [[str(v).strip() for v in sheet.row_values(r)] for r in range(sheet.nrows)]
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows[1:], columns=rows[0])


def krics_sectors(tables, markets):
    '''KRICS 표들을 [stock_code, name, market, sector, market_cap]로 정리

    - tables: [(파일 이름, 표)], 파일 이름에서 중분류명을 업종명으로 사용
    - markets: {종목코드: 시장} (시세 파일 기준). 시장을 모르는 종목은 제외
    '''
    frames = []
    for file_name, raw in tables:
        _, sector, _ = parse_krics_name(file_name)
        frame = pd.DataFrame({key: _pick_column(raw, key, file_name) for key in ('stock_code', 'name', 'market_cap')})
        frame['sector'] = sector
        frames.append(frame)
    if not frames:
        raise FileNotFoundError('KRICS 업종 파일이 없음')
    sectors = pd.concat(frames, ignore_index=True)
    sectors['stock_code'] = sectors['stock_code'].str.strip().str.zfill(6)
    sectors['market'] = sectors['stock_code'].map(markets)
    sectors['market_cap'] = pd.to_numeric(sectors['market_cap'].str.replace(',', ''), errors='coerce')
    sectors = sectors.dropna(subset=['market', 'market_cap'])
    sectors = sectors[sectors['market'].isin(MARKETS)]
    sectors = sectors.drop_duplicates(subset=['stock_code'], keep='last')
    return sectors[['stock_code', 'name', 'market', 'sector', 'market_cap']].reset_index(drop=True)


def load_krics_sectors(krics_dir, markets):
    '''KRICS 폴더의 중분류 .xls 파일을 모두 읽어 krics_sectors로 정리'''
    paths = sorted(Path(krics_dir).glob('*.xls'))
    return krics_sectors([(p.name, read_krics_file(p)) for p in paths], markets)


def latest_markets(caps):
    '''시세에서 종목별 마지막 거래일의 시장 {종목코드: 시장}'''
    last = caps.sort_values('date').drop_duplicates('stock_code', keep='last')
    return dict(zip(last['stock_code'], last['market']))


def select_leaders(sectors, count=LEADER_COUNT):
    '''(시장, 업종)별 시가총액 상위 보통주 count개. 업종 종목이 적으면 있는 만큼'''
    common = sectors[sectors['stock_code'].map(is_common_stock)]
    ranked = common.sort_values(['market', 'sector', 'market_cap', 'stock_code'], ascending=[True, True, False, True])
    ranked['rank'] = ranked.groupby(['market', 'sector']).cumcount() + 1
    leaders = ranked[ranked['rank'] <= count].copy()
    sizes = common.groupby(['market', 'sector']).size().rename('sector_size')
    return leaders.merge(sizes, left_on=['market', 'sector'], right_index=True).reset_index(drop=True)


def load_krx_caps(price_dir=PRICE_DIR, start=None, end=None):
    '''KRX 일별 시세 파일에서 [date, stock_code, market, market_cap] 읽기 (start~end 날짜 파일만)'''
    rows = []
    for path in sorted(Path(price_dir).glob('*.csv')):
        day = path.stem
        if (start and day < start) or (end and day > end):
            continue
        frame = pd.read_csv(path, dtype={'ISU_CD': str, 'BAS_DD': str}, usecols=['BAS_DD', 'ISU_CD', 'MKT_NM', 'MKTCAP'])
        rows.append(pd.DataFrame({
            'date': frame['BAS_DD'],
            'stock_code': frame['ISU_CD'].str.strip().str.zfill(6),
            'market': frame['MKT_NM'].map(normalize_market),
            'market_cap': pd.to_numeric(frame['MKTCAP'], errors='coerce'),
        }))
    if not rows:
        raise FileNotFoundError(f'시세 파일이 없음: {price_dir}')
    return pd.concat(rows, ignore_index=True).dropna(subset=['market_cap'])


def _window_change(cap_table, codes, end_date, start_date):
    '''codes 시가총액 합의 start_date -> end_date 변화율. 두 날짜에 모두 값이 있는 종목만 사용'''
    if start_date not in cap_table.index or end_date not in cap_table.index:
        return None, 0
    usable = [c for c in codes if c in cap_table.columns
              and pd.notna(cap_table.at[start_date, c]) and pd.notna(cap_table.at[end_date, c])]
    if not usable:
        return None, 0
    before = cap_table.loc[start_date, usable].sum()
    after = cap_table.loc[end_date, usable].sum()
    if before <= 0:
        return None, 0
    return after / before - 1, len(usable)


def trend_label(excess, threshold=TREND_THRESHOLD):
    '''시장 대비 초과 수익률로 표시 문구 결정 (예측이 아닌 지난 흐름 요약)'''
    if excess is None or pd.isna(excess):
        return '데이터 부족'
    if excess >= threshold:
        return '시장보다 강함'
    if excess <= -threshold:
        return '시장보다 약함'
    return '시장과 비슷'


def build_trend(leaders, caps, base_date=None, windows=WINDOWS, threshold=TREND_THRESHOLD):
    '''업종별 대장주 수익률, 시장 수익률, 초과 수익률, 표시 문구 계산'''
    caps = caps[caps['stock_code'].map(is_common_stock)]
    dates = sorted(caps['date'].unique())
    if base_date is None:
        base_date = dates[-1]
    dates = [d for d in dates if d <= base_date]
    if not dates:
        raise ValueError(f'기준일 {base_date} 이전 시세가 없음')
    base_date = dates[-1]
    cap_table = caps.pivot_table(index='date', columns='stock_code', values='market_cap', aggfunc='last')
    market_total = caps.groupby(['date', 'market'])['market_cap'].sum().unstack('market')

    rows = []
    for (market, sector), group in leaders.groupby(['market', 'sector']):
        codes = group.sort_values('rank')['stock_code'].tolist()
        row = {'base_date': base_date, 'market': market, 'sector': sector, 'sector_size': int(group['sector_size'].iloc[0]),
               'leader_codes': ' '.join(codes), 'leader_names': ' '.join(group.sort_values('rank')['name'])}
        for label, lookback in windows.items():
            if len(dates) <= lookback:
                leader_ret, used, market_ret = None, 0, None
            else:
                start_date = dates[-1 - lookback]
                leader_ret, used = _window_change(cap_table, codes, base_date, start_date)
                market_ret = None
                if market in market_total.columns and pd.notna(market_total.at[start_date, market]):
                    market_ret = market_total.at[base_date, market] / market_total.at[start_date, market] - 1
            excess = leader_ret - market_ret if leader_ret is not None and market_ret is not None else None
            row[f'leader_return_{label}'] = leader_ret
            row[f'market_return_{label}'] = market_ret
            row[f'excess_return_{label}'] = excess
            row[f'leaders_used_{label}'] = used
            row[f'trend_{label}'] = trend_label(excess, threshold)
        rows.append(row)
    return pd.DataFrame(rows).sort_values(['market', 'sector']).reset_index(drop=True)


def stock_sector_table(sectors):
    '''전체 보통주의 종목코드 -> (시장, 업종, 시가총액) 대응표'''
    common = sectors[sectors['stock_code'].map(is_common_stock)]
    return common[['stock_code', 'name', 'market', 'sector', 'market_cap']].reset_index(drop=True)


def leaders_excluding(stock_code, stock_sectors, count=LEADER_COUNT):
    '''내 종목과 같은 (시장, 업종)의 시가총액 상위 count개. 내 종목은 빼고 다음 순위로 채움'''
    mine = stock_sectors[stock_sectors['stock_code'] == stock_code]
    if mine.empty:
        return None, None, []
    market, sector = mine.iloc[0]['market'], mine.iloc[0]['sector']
    peers = stock_sectors[(stock_sectors['market'] == market) & (stock_sectors['sector'] == sector)
                          & (stock_sectors['stock_code'] != stock_code)]
    peers = peers.sort_values(['market_cap', 'stock_code'], ascending=[False, True]).head(count)
    return market, sector, peers['stock_code'].tolist()


def compare_label(diff, threshold=TREND_THRESHOLD):
    '''내 종목과 업종 대장주의 수익률 차이로 표시 문구 결정'''
    if diff is None or pd.isna(diff):
        return '데이터 부족'
    if diff >= threshold:
        return '업종보다 강함'
    if diff <= -threshold:
        return '업종보다 약함'
    return '업종 흐름과 비슷'


def watchlist_trend(stock_codes, stock_sectors, trend, caps, base_date=None, windows=WINDOWS, threshold=TREND_THRESHOLD):
    '''관심 종목별 업종, 업종 트렌드(시장 대비), 내 종목 vs 대장주 비교'''
    caps = caps[caps['stock_code'].map(is_common_stock)]
    dates = sorted(d for d in caps['date'].unique() if base_date is None or d <= base_date)
    if not dates:
        raise ValueError(f'기준일 {base_date} 이전 시세가 없음')
    base_date = dates[-1]
    cap_table = caps.pivot_table(index='date', columns='stock_code', values='market_cap', aggfunc='last')
    names = dict(zip(stock_sectors['stock_code'], stock_sectors['name']))

    rows = []
    for code in stock_codes:
        code = str(code).strip().zfill(6)
        market, sector, peers = leaders_excluding(code, stock_sectors)
        row = {'base_date': base_date, 'stock_code': code, 'name': names.get(code, ''), 'market': market, 'sector': sector,
               'peer_codes': ' '.join(peers), 'peer_names': ' '.join(names.get(p, p) for p in peers)}
        if market is None:
            row['status'] = '업종 정보 없음'  # KRICS 파일에 없는 종목 (우선주, 스팩, 해외 기업, 신규 상장 등)
            rows.append(row)
            continue
        row['status'] = 'ok' if peers else '같은 업종 종목 없음'
        sector_row = trend[(trend['market'] == market) & (trend['sector'] == sector)]
        for label, lookback in windows.items():
            sector_trend = sector_row[f'trend_{label}'].iloc[0] if len(sector_row) and f'trend_{label}' in sector_row else '데이터 부족'
            mine_ret = peer_ret = None
            if len(dates) > lookback:
                start_date = dates[-1 - lookback]
                mine_ret, _ = _window_change(cap_table, [code], base_date, start_date)
                peer_ret, _ = _window_change(cap_table, peers, base_date, start_date)
            diff = mine_ret - peer_ret if mine_ret is not None and peer_ret is not None else None
            row[f'sector_trend_{label}'] = sector_trend
            row[f'stock_return_{label}'] = mine_ret
            row[f'peer_return_{label}'] = peer_ret
            row[f'stock_vs_peer_{label}'] = diff
            row[f'compare_{label}'] = compare_label(diff, threshold)
        rows.append(row)
    return pd.DataFrame(rows)


def _num(value):
    '''NaN·None은 None, 숫자는 파이썬 float (DB에 넣을 수 있는 형태)'''
    return None if value is None or pd.isna(value) else float(value)


def _day(text):
    return datetime.strptime(str(text), '%Y%m%d').date()


def stock_sector_rows(stock_sectors, base_date):
    '''stock_sectors 행: (기준일, 종목코드, 종목명, 시장, 업종명, 시가총액)'''
    for r in stock_sectors.itertuples(index=False):
        cap = _num(r.market_cap)
        yield _day(base_date), r.stock_code, r.name, r.market, r.sector, None if cap is None else int(cap)


def leader_rows(leaders, caps, base_date, windows=WINDOWS):
    '''mart_sector_leaders 행: 대장주별 기준일 시가총액과 1·6개월 시가총액 변화율'''
    common = caps[caps['stock_code'].map(is_common_stock)]
    cap_table = common.pivot_table(index='date', columns='stock_code', values='market_cap', aggfunc='last')
    dates = [d for d in cap_table.index if d <= base_date]

    def change(code, lookback):
        if len(dates) <= lookback:
            return None
        value, _ = _window_change(cap_table, [code], base_date, dates[-1 - lookback])
        return _num(value)

    for r in leaders.itertuples(index=False):
        cap = None
        if base_date in cap_table.index and r.stock_code in cap_table.columns:
            cap = _num(cap_table.at[base_date, r.stock_code])
        cap = r.market_cap if cap is None else cap  # 기준일 시세에 없으면 KRICS 파일 값
        yield (_day(base_date), r.market, r.sector, int(r.rank), r.stock_code, int(cap),
               change(r.stock_code, windows['1m']), change(r.stock_code, windows['6m']))


def trend_rows(trend):
    '''mart_sector_trend 행 (sector_trend.csv와 같은 값, 열 이름만 테이블에 맞춤)'''
    for r in trend.to_dict('records'):
        yield (_day(r['base_date']), r['market'], r['sector'], int(r['sector_size']),
               *(_num(r[f'{kind}_return_{label}']) for label in ('1m', '3m', '6m')
                 for kind in ('leader', 'market', 'excess')),
               r['trend_1m'], r['trend_3m'], r['trend_6m'])


TABLES = {
    'stock_sectors': ['base_date', 'stock_code', 'stock_name', 'market', 'sector_name', 'market_cap'],
    'mart_sector_leaders': ['base_date', 'market', 'sector_name', 'rank', 'stock_code', 'market_cap',
                            'return_1m', 'return_6m'],
    'mart_sector_trend': ['base_date', 'market', 'sector_name', 'sector_size',
                          'leader_return_1m', 'market_return_1m', 'excess_return_1m',
                          'leader_return_3m', 'market_return_3m', 'excess_return_3m',
                          'leader_return_6m', 'market_return_6m', 'excess_return_6m',
                          'trend_1m', 'trend_3m', 'trend_6m'],
}


def save_db(conn, base_date, rows_by_table):
    '''테이블마다 기준일 행을 지우고 새로 넣음 (한 트랜잭션: 중간에 실패하면 세 테이블 모두 이전 상태 유지)'''
    with conn.cursor() as cur:
        for table, rows in rows_by_table.items():
            columns = TABLES[table]
            cur.execute(f'DELETE FROM {table} WHERE base_date = %s', (_day(base_date),))
            cur.executemany(f'INSERT INTO {table} ({", ".join(columns)}) VALUES ({", ".join(["%s"] * len(columns))})',
                            list(rows))
    conn.commit()


def compute(krics_dir=KRICS_DIR, price_dir=PRICE_DIR, base_date=None):
    '''KRICS 업종 파일과 시세로 (sectors, leaders, caps, trend, 실제 기준일) 계산'''
    # 6개월(120거래일) 계산에 충분하도록 기준일 약 9개월 전부터 읽음
    start = (pd.Timestamp(base_date) - pd.Timedelta(days=270)).strftime('%Y%m%d') if base_date else None
    caps = load_krx_caps(price_dir, start=start, end=base_date)
    sectors = load_krics_sectors(krics_dir, latest_markets(caps))
    leaders = select_leaders(sectors)
    trend = build_trend(leaders, caps, base_date=base_date)
    actual = trend['base_date'].iloc[0] if len(trend) else base_date
    return sectors, leaders, caps, trend, actual


def write_csv(out_dir, sectors, leaders, trend, base_date):
    out_dir.mkdir(parents=True, exist_ok=True)
    leaders.assign(base_date=base_date)[
        ['base_date', 'market', 'sector', 'rank', 'stock_code', 'name', 'market_cap', 'sector_size']].to_csv(
        out_dir / 'sector_leaders.csv', index=False, encoding='utf-8-sig')
    trend.to_csv(out_dir / 'sector_trend.csv', index=False, encoding='utf-8-sig')
    stock_sector_table(sectors).assign(base_date=base_date).to_csv(
        out_dir / 'stock_sectors.csv', index=False, encoding='utf-8-sig')


def load_db(sectors, leaders, caps, trend, base_date):
    sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
    from load_raw import connect  # DB 적재할 때만 불러옴 (계산·테스트는 DB 설정 없이 실행)
    rows = {
        'stock_sectors': stock_sector_rows(stock_sector_table(sectors), base_date),
        'mart_sector_leaders': leader_rows(leaders, caps, base_date),
        'mart_sector_trend': trend_rows(trend),
    }
    with connect() as conn:
        save_db(conn, base_date, rows)
        counts = {t: conn.execute(f'SELECT count(*) FROM {t} WHERE base_date = %s', (_day(base_date),)).fetchone()[0]
                  for t in TABLES}
    print(f'DB 적재 (기준일 {base_date}): ' + ', '.join(f'{t} {n:,}행' for t, n in counts.items()))


def run(load=True):
    '''run_all.py daily 단계: 최신 시세 기준으로 다시 계산해 CSV 저장과 DB 적재'''
    sectors, leaders, caps, trend, base_date = compute()
    write_csv(OUT_DIR, sectors, leaders, trend, base_date)
    if load:
        load_db(sectors, leaders, caps, trend, base_date)


def main():
    parser = argparse.ArgumentParser(description='업종 대장주와 업종 트렌드 지표 계산')
    parser.add_argument('--krics-dir', type=Path, default=KRICS_DIR, help='KRICS 중분류 .xls 폴더')
    parser.add_argument('--price-dir', type=Path, default=PRICE_DIR, help='KRX 일별 시세 CSV 폴더')
    parser.add_argument('--base-date', default=None, help='기준일 YYYYMMDD (기본: 시세 파일 마지막 거래일)')
    parser.add_argument('--out-dir', type=Path, default=OUT_DIR)
    parser.add_argument('--stocks', default='', help='관심 종목 시험용 종목코드 목록 (쉼표 구분)')
    parser.add_argument('--load-db', action='store_true', help='stock_sectors·mart_sector_leaders·mart_sector_trend 적재')
    args = parser.parse_args()

    sectors, leaders, caps, trend, base_date = compute(args.krics_dir, args.price_dir, args.base_date)
    write_csv(args.out_dir, sectors, leaders, trend, base_date)
    if args.stocks:
        codes = [c for c in args.stocks.split(',') if c.strip()]
        report = watchlist_trend(codes, stock_sector_table(sectors), trend, caps, base_date=args.base_date)
        report.to_csv(args.out_dir / 'watchlist_sector_trend.csv', index=False, encoding='utf-8-sig')
        cols = [c for c in ('stock_code', 'name', 'market', 'sector', 'status', 'sector_trend_1m', 'compare_1m') if c in report]
        print(report[cols].to_string(index=False))
    print(f'업종 {len(trend)}개, 대장주 {len(leaders)}개, 기준일 {base_date or "-"}')
    print(trend['trend_1m'].value_counts().to_string())
    if args.load_db:
        load_db(sectors, leaders, caps, trend, base_date)


if __name__ == '__main__':
    main()
