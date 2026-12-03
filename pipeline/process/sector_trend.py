'''업종 대장주와 업종 트렌드 지표 (F-33)

- 업종 분류: 한국거래소 정보데이터시스템의 "업종분류 현황" 파일 (KOSPI·KOSDAQ 각각)
  - 담당자가 사이트에서 직접 내려받아 `data/raw/krx/sector/`에 둠 (자동 수집 금지, `docs/data_spec.md` 이용 조건)
  - 필요한 열: 종목코드, 종목명, 시장구분, 업종명, 시가총액 (열 이름이 조금 달라도 아래 COLUMN_ALIASES로 맞춤)
- 업종 단위: (시장, 업종명). 유가증권시장과 코스닥은 업종 체계가 달라 따로 묶음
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
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/sector_trend.py`
  - 기준일 지정: `--base-date 20261127` (없으면 시세 파일의 마지막 거래일)
  - 관심 종목 시험: `--stocks 005930,000660` (서비스에서는 user_watchlist의 종목코드를 넘김)
'''
import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SECTOR_DIR = ROOT / 'data' / 'raw' / 'krx' / 'sector'
PRICE_DIR = ROOT / 'data' / 'raw' / 'krx' / 'daily'
OUT_DIR = ROOT / 'data' / 'processed'

LEADER_COUNT = 3
WINDOWS = {'1m': 20, '3m': 60, '6m': 120}  # 거래일 수
TREND_THRESHOLD = 0.03  # 시장 대비 초과 수익률이 ±3%p 이상이면 강세·약세로 표시 (분포 확인 후 조정)

# 업종분류 현황 파일의 열 이름 후보 -> 내부 이름
COLUMN_ALIASES = {
    'stock_code': ['종목코드', '단축코드'],
    'name': ['종목명', '한글 종목약명', '종목약명'],
    'market': ['시장구분', '시장'],
    'sector': ['업종명', '업종'],
    'market_cap': ['시가총액', '상장시가총액'],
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


def _read_csv_any_encoding(path):
    '''거래소 내려받기 파일은 보통 CP949라 UTF-8 실패 시 CP949로 다시 읽음'''
    for encoding in ('utf-8-sig', 'cp949'):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f'파일 인코딩을 읽을 수 없음: {path}')


def _pick_column(frame, key, path):
    for candidate in COLUMN_ALIASES[key]:
        if candidate in frame.columns:
            return frame[candidate]
    raise ValueError(f'{path.name}: "{COLUMN_ALIASES[key][0]}" 열이 없음 (현재 열: {list(frame.columns)})')


def load_krx_sectors(paths):
    '''업종분류 현황 파일들을 읽어 [stock_code, name, market, sector, market_cap]로 정리'''
    frames = []
    for path in paths:
        path = Path(path)
        raw = _read_csv_any_encoding(path)
        frame = pd.DataFrame({key: _pick_column(raw, key, path) for key in COLUMN_ALIASES})
        frames.append(frame)
    if not frames:
        raise FileNotFoundError('업종분류 현황 파일이 없음')
    sectors = pd.concat(frames, ignore_index=True)
    sectors['stock_code'] = sectors['stock_code'].str.strip().str.zfill(6)
    sectors['market'] = sectors['market'].map(normalize_market)
    sectors['sector'] = sectors['sector'].str.strip()
    sectors['market_cap'] = pd.to_numeric(sectors['market_cap'].str.replace(',', ''), errors='coerce')
    sectors = sectors.dropna(subset=['sector', 'market_cap'])
    sectors = sectors[sectors['sector'] != '']
    return sectors.drop_duplicates(subset=['stock_code'], keep='last').reset_index(drop=True)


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
            row['status'] = '업종 정보 없음'  # 거래소 업종분류 현황에 없는 종목 (우선주, 신규 상장 등)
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


def main():
    parser = argparse.ArgumentParser(description='업종 대장주와 업종 트렌드 지표 계산')
    parser.add_argument('--sector-dir', type=Path, default=SECTOR_DIR, help='업종분류 현황 CSV 폴더')
    parser.add_argument('--price-dir', type=Path, default=PRICE_DIR, help='KRX 일별 시세 CSV 폴더')
    parser.add_argument('--base-date', default=None, help='기준일 YYYYMMDD (기본: 시세 파일 마지막 거래일)')
    parser.add_argument('--out-dir', type=Path, default=OUT_DIR)
    parser.add_argument('--stocks', default='', help='관심 종목 시험용 종목코드 목록 (쉼표 구분)')
    args = parser.parse_args()

    sector_files = sorted(args.sector_dir.glob('*.csv'))
    sectors = load_krx_sectors(sector_files)
    leaders = select_leaders(sectors)
    # 6개월(120거래일) 계산에 충분하도록 기준일 약 9개월 전부터 읽음
    end = args.base_date
    start = None
    if end:
        start = (pd.Timestamp(end) - pd.Timedelta(days=270)).strftime('%Y%m%d')
    caps = load_krx_caps(args.price_dir, start=start, end=end)
    trend = build_trend(leaders, caps, base_date=end)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    leaders_out = leaders.assign(base_date=trend['base_date'].iloc[0] if len(trend) else end)
    leaders_out[['base_date', 'market', 'sector', 'rank', 'stock_code', 'name', 'market_cap', 'sector_size']].to_csv(
        args.out_dir / 'sector_leaders.csv', index=False, encoding='utf-8-sig')
    trend.to_csv(args.out_dir / 'sector_trend.csv', index=False, encoding='utf-8-sig')
    stock_sectors = stock_sector_table(sectors)
    stock_sectors.assign(base_date=leaders_out['base_date'].iloc[0] if len(leaders_out) else end).to_csv(
        args.out_dir / 'stock_sectors.csv', index=False, encoding='utf-8-sig')
    if args.stocks:
        codes = [c for c in args.stocks.split(',') if c.strip()]
        report = watchlist_trend(codes, stock_sectors, trend, caps, base_date=end)
        report.to_csv(args.out_dir / 'watchlist_sector_trend.csv', index=False, encoding='utf-8-sig')
        cols = [c for c in ('stock_code', 'name', 'market', 'sector', 'status', 'sector_trend_1m', 'compare_1m') if c in report]
        print(report[cols].to_string(index=False))
    print(f'업종 {len(trend)}개, 대장주 {len(leaders)}개, 기준일 {trend["base_date"].iloc[0] if len(trend) else "-"}')
    print(trend['trend_1m'].value_counts().to_string())


if __name__ == '__main__':
    main()
