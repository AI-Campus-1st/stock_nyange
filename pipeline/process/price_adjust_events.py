'''주가 수정 이벤트일(분할·병합·권리락) 산출: 급변일 탐지 제외 조건용 (`docs/quiz/quiz_pipeline_spec.md` 3장·5장)

- 원리: 수정주가(pykrx) ÷ 원 주가(KRX) 비율은 수정 사유가 없는 기간에는 일정하고, 수정 사유가 생긴 날(이벤트일)에만 바뀜
  - 수정주가는 이벤트일 이전 가격을 이벤트 비율만큼 일괄 조정한 값이므로, 이벤트일 전후로 비율이 계단처럼 한 번 변함
  - 계단 크기(수정 계수) = 이벤트일 이후 비율 ÷ 이전 비율. 1보다 크면 원 주가가 그만큼 낮아진 이벤트(분할·무상증자·유상증자 권리락), 1보다 작으면 병합·감자
  - 현금배당 배당락은 수정주가에 반영되지 않아 잡히지 않음 (명세의 제외 조건에도 없음)
- 비율 계산에 시가를 사용 (종가가 아님)
  - 2026-09-14부터 pykrx 종가가 KRX 공식 종가와 종목의 약 80%에서 매일 조금씩 다름. 시가는 99.5% 일치
  - 거래량 0인 날(거래정지)과 시가 0인 날은 제외
- 계단 판정: 날짜 t마다 직전 10거래일 로그 비율 중앙값과 t부터 10거래일 중앙값의 차이(step)를 구하고,
  |step| > 0.3%인 연속 구간에서 하루 비율 변화가 가장 큰 날을 이벤트일로 봄
  - 중앙값을 쓰므로 하루짜리 값 오류(한쪽 출처만 틀린 날)는 계단으로 잡히지 않음
- 종류(kind)
  - `split` / `merge`: 같은 날 KRX 상장주식수가 수정 계수와 같은 비율(±10%)로 바뀜 (명세 3장 분할·병합 판별 기준)
  - `rights`: 수정 계수 > 1이고 같은 날 주식 수 변화 없음. 유상·무상증자 권리락, 주식배당 (무상증자는 늘어난 주식이 몇 주 뒤 상장)
  - `other`: 수정 계수 < 1이고 같은 날 주식 수 변화 없음. 주식 수 변화가 다른 날 반영된 병합·감자 등
- 한계
  - pykrx 수정주가는 수집 시점 기준 값. 수집 이후 생긴 이벤트는 `pykrx_collect.py adjusted --refresh` 재수집 전까지 잡히지 않음
  - pykrx가 병합·감자를 보정하지 않은 종목은 비율이 변하지 않아 잡히지 않음 (`docs/data_spec.md` 4-8). 이 경우는 명세 3장의 상장주식수 기준 판별로 보완
  - KRX와 pykrx에 모두 있는 기간(2020-01-02 이후)만 계산
- 결과: `data/processed/price_adjust_events.csv` (git 미포함). DB 적재는 테이블 정의 후 추가
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/price_adjust_events.py [--stocks 005930,035720]`
'''
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT_PATH = ROOT / 'data' / 'processed' / 'price_adjust_events.csv'
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

WINDOW = 10  # 계단 전후 비교 구간(거래일)
MIN_PERIODS = 3  # 구간 안 최소 관측 수 (상장 직후·거래정지 직후)
STEP_THRESHOLD = np.log(1.003)  # 계단으로 볼 최소 비율 변화 (0.3%)
SHARES_TOLERANCE = 0.1  # 분할·병합 판별: 주식 수 비율과 수정 계수의 허용 차이 (±10%)
SHARES_CHANGE_MIN = 0.01  # 같은 날 주식 수가 바뀌었다고 볼 최소 변화 (1%)

QUERY = '''
SELECT k.stock_code, k.trade_date, k.open::float AS raw_open, p.open::float AS adj_open,
       k.close::float AS raw_close, k.listed_shares
FROM raw_prices k
JOIN raw_prices p ON p.stock_code = k.stock_code AND p.trade_date = k.trade_date AND p.source = 'pykrx'
WHERE k.source = 'krx' AND k.open > 0 AND p.open > 0 AND k.volume > 0 {where}
ORDER BY k.stock_code, k.trade_date
'''

OUT_COLUMNS = ['stock_code', 'event_date', 'kind', 'factor', 'shares_ratio', 'raw_return',
               'ratio_before', 'ratio_after', 'raw_close_prev', 'raw_close']


def load_prices(stocks=None):
    '''KRX 원 주가와 pykrx 수정주가를 같은 날짜로 붙여 읽음 (읽기 전용)'''
    import load_raw
    where, params = '', None
    if stocks:
        where, params = 'AND k.stock_code = ANY(%s)', (list(stocks),)
    with load_raw.connect() as conn:
        conn.read_only = True
        rows = conn.execute(QUERY.format(where=where), params).fetchall()
    return pd.DataFrame(rows, columns=['stock_code', 'trade_date', 'raw_open', 'adj_open', 'raw_close', 'listed_shares'])


def add_steps(prices, window=WINDOW, min_periods=MIN_PERIODS):
    '''종목별 로그 비율과 전후 구간 중앙값 차이(step), 하루 변화(jump) 계산'''
    df = prices.sort_values(['stock_code', 'trade_date']).reset_index(drop=True)
    df['log_ratio'] = np.log(df['adj_open'] / df['raw_open'])
    grouped = df.groupby('stock_code')['log_ratio']
    # 직전 window일 중앙값: 하루 밀어(shift) 오늘을 빼고 계산
    df['med_before'] = grouped.transform(lambda s: s.shift(1).rolling(window, min_periods=min_periods).median())
    # 오늘부터 window일 중앙값: 순서를 뒤집어 rolling한 뒤 다시 뒤집음
    df['med_after'] = grouped.transform(lambda s: s[::-1].rolling(window, min_periods=min_periods).median()[::-1])
    df['step'] = df['med_after'] - df['med_before']
    df['jump'] = df['log_ratio'] - grouped.shift(1)
    df['shares_prev'] = df.groupby('stock_code')['listed_shares'].shift(1)
    df['raw_close_prev'] = df.groupby('stock_code')['raw_close'].shift(1)
    return df


def classify(factor, shares_ratio):
    '''수정 계수와 같은 날 주식 수 비율로 이벤트 종류 판별'''
    if pd.notna(shares_ratio) and abs(shares_ratio - 1) > SHARES_CHANGE_MIN \
            and abs(shares_ratio / factor - 1) <= SHARES_TOLERANCE:
        return 'split' if factor > 1 else 'merge'
    return 'rights' if factor > 1 else 'other'


def find_events(df, threshold=STEP_THRESHOLD):
    '''|step|이 기준을 넘는 연속 구간마다 하루 변화가 가장 큰 날 1개를 이벤트일로 선택'''
    cand = df[df['step'].abs() > threshold].copy()
    if cand.empty:
        return pd.DataFrame(columns=OUT_COLUMNS)
    cand['row'] = cand.index
    # 종목이 바뀌거나 행 번호가 이어지지 않으면 새 구간
    new_group = (cand['stock_code'] != cand['stock_code'].shift()) | (cand['row'] - cand['row'].shift() > 1)
    cand['group'] = new_group.cumsum()
    picked = cand.loc[cand.groupby('group')['jump'].apply(lambda s: s.abs().idxmax())].copy()
    picked = picked[picked['jump'].notna()]
    picked['factor'] = np.exp(picked['jump'])
    picked['shares_ratio'] = picked['listed_shares'] / picked['shares_prev']
    picked['raw_return'] = picked['raw_close'] / picked['raw_close_prev'] - 1
    picked['ratio_before'] = np.exp(picked['log_ratio'] - picked['jump'])
    picked['ratio_after'] = np.exp(picked['log_ratio'])
    picked['kind'] = [classify(f, s) for f, s in zip(picked['factor'], picked['shares_ratio'])]
    out = picked.rename(columns={'trade_date': 'event_date'})[OUT_COLUMNS]
    return out.round({'factor': 6, 'shares_ratio': 6, 'raw_return': 6, 'ratio_before': 6, 'ratio_after': 6}).reset_index(drop=True)


def run(stocks=None, out_path=OUT_PATH):
    prices = load_prices(stocks)
    events = find_events(add_steps(prices))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    events.to_csv(out_path, index=False, encoding='utf-8-sig')
    print(f'비교 행 {len(prices):,}, 종목 {prices["stock_code"].nunique():,}, 이벤트 {len(events):,} -> {out_path}')
    print(events['kind'].value_counts().to_string())
    return events


def main():
    parser = argparse.ArgumentParser(description='분할·병합·권리락 이벤트일 산출 (수정주가 ÷ 원 주가 비율 변화)')
    parser.add_argument('--stocks', default='', help='종목코드 목록 (쉼표 구분, 없으면 전체)')
    parser.add_argument('--out', type=Path, default=OUT_PATH)
    args = parser.parse_args()
    stocks = [c.strip() for c in args.stocks.split(',') if c.strip()] or None
    run(stocks, args.out)


if __name__ == '__main__':
    main()
