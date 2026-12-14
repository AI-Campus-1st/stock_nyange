'''주가 급변일 탐지 (6-1의 9단계 `price_jumps` 중 날짜 탐지, `docs/quiz/quiz_pipeline_spec.md` 5장)

- 이 모듈의 현재 범위: 급변일 날짜 탐지와 제외 조건 판정까지
  - 원인 후보 공시 연결(`cause_rcept_no`, `candidate_count`, `usable`)과 `mart_price_jumps` 적재는
    공시 접수 시각(KIND)과 위험 유형 라벨이 준비된 뒤 추가
- 급변일: 일 수익률 절댓값 ≥ 그 종목 직전 120거래일 일 변동성 × 3
  - 일 수익률: KRX 원 종가(`raw_prices.source = 'krx'`) 기준 전 거래일 대비 등락률
  - 거래량 0인 날(거래정지)은 행에서 빼고 계산 (`docs/tech_spec.md` 7-4). 따라서 거래정지 직후 첫 거래일의 수익률은 정지 전 마지막 거래일 대비
  - 일 변동성: 오늘을 뺀 직전 120개 수익률의 표준편차. 120개 중 100개 이상이 유효할 때만 계산 (제안)
  - 아래 '가짜 수익률' 날은 변동성 계산에서 뺌: 분할·병합·권리락일, 거래정지 직후 첫 거래일, 가격제한폭 초과일
    - 예: 5:1 분할일의 -80%가 들어가면 이후 120거래일 변동성이 부풀어 실제 급변일을 놓침
- 제외 조건 (`exclude_reason`, 여러 개면 `;`로 연결)
  - `market`: KOSPI(`KS11`) 일 수익률 절댓값 2% 이상인 날
  - `adjust_event`: 수정주가 이벤트일 (`price_adjust_events.py` 결과: 분할·병합·권리락·주식배당 등)
  - `split_merge`: 상장주식수가 바뀌고 주가가 그 반대 비율(±10%)로 움직인 날 (명세 3장. pykrx가 보정하지 않은 병합 보완)
  - `after_halt`: 거래정지 직후 첫 거래일
  - `over_limit`: 일 수익률 절댓값이 가격제한폭(30%)을 넘는 날. 위 사유로 설명되지 않으면 정리매매·데이터 오류로 봄
- 결과 열
  - `prev_date`: 직전 거래일(거래량 0인 날 포함). 원인 후보 공시 구간과 KIND 접수 시각 수집 범위가 `prev_date` ~ `jump_date`
  - `multiple`: |일 수익률| ÷ 변동성
  - `disclosure_covered`: `prev_date`가 공시 수집 시작일(2021-12-01) 이후인지
  - `kospi_top200`: 기준일(시세 마지막 거래일) KOSPI 시가총액 상위 200개 종목인지 (명세 3장 출제 대상과 같은 기준)
  - `date_usable`: 제외 사유가 없는 급변일
- 결과: `data/processed/price_jumps_dates.csv` (git 미포함)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/price_jumps.py [--stocks 005930,000660]`
  - `price_adjust_events.py`를 먼저 실행해 `data/processed/price_adjust_events.csv`가 있어야 함
- 원인 후보 연결 (`--link`): 날짜 탐지 결과 중 제외 사유 없음·공시 수집 기간·KOSPI 상위 200 급변일만 대상
  - 입력: `disclosure_times.csv`(KIND 접수 시각, `kind_disclosure_times.py`), `disclosure_rule_labels.csv`(보고서명 규칙 판정)
  - 원인 후보 구간: 직전 거래일 15:30 초과 ~ 급변일 15:30 미만. 그 사이 휴일 접수 공시는 시각과 관계없이 포함
  - `candidate_count`: 구간 안 `use = risk` 공시 수. 1건이면 `cause_rcept_no`·`cause_risk_type` 기록
  - `unresolved_count`: 판정이 남은 공시 수. 구간 안 `needs_body`·`unmatched` 공시와,
    직전 거래일·급변일 당일 접수인데 접수 시각을 찾지 못해 구간 안팎을 가를 수 없는 공시(`risk`·`needs_body`·`unmatched`)
  - `distractor_count`: 급변일 전후 20거래일 안 같은 종목의 `use = distractor` 공시 수 (원인 후보 구간 공시 제외)
  - `usable_rule`: 후보 1건, 판정 남은 공시 0건, 오답 공시 3건 이상. 규칙 판정 기준의 미리보기이며,
    `mart_price_jumps.usable`은 사람이 검수한 라벨로 다시 판정
  - 판정표: 보고서명 규칙 판정 위에 본문 판정(`disclosure_body_labels.csv`), 사람 검수(`needs_body_review.csv`의 use와 reviewer를 채운 행) 순으로 덮어씀
  - 결과: `data/processed/price_jumps_candidates.csv`, 본문 판정 대상 `body_targets.csv`
  - 실행 순서: `disclosure_rule_labels.py` → `price_jumps.py --link` → `disclosure_rule_labels.py --body` → `price_jumps.py --link`
'''
import argparse
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
ADJUST_EVENTS_PATH = ROOT / 'data' / 'processed' / 'price_adjust_events.csv'
OUT_PATH = ROOT / 'data' / 'processed' / 'price_jumps_dates.csv'
TIMES_PATH = ROOT / 'data' / 'processed' / 'disclosure_times.csv'
LABELS_PATH = ROOT / 'data' / 'processed' / 'disclosure_rule_labels.csv'
CANDIDATES_PATH = ROOT / 'data' / 'processed' / 'price_jumps_candidates.csv'
BODY_TARGETS_PATH = ROOT / 'data' / 'processed' / 'body_targets.csv'
BODY_LABELS_PATH = ROOT / 'data' / 'processed' / 'disclosure_body_labels.csv'
REVIEW_PATH = ROOT / 'data' / 'processed' / 'needs_body_review.csv'
MARKET_CLOSE = pd.Timedelta(hours=15, minutes=30)
DISTRACTOR_DAYS = 20  # 오답 공시를 찾는 급변일 전후 거래일 수
MIN_DISTRACTORS = 3
UNRESOLVED_USES = {'needs_body', 'unmatched'}

VOL_WINDOW = 120  # 변동성 계산 구간(유효 수익률 개수)
VOL_MIN_PERIODS = 100  # 구간 안 최소 유효 수익률 수 (제안)
JUMP_MULTIPLE = 3  # 급변일 기준: 변동성의 몇 배
MARKET_MOVE = 0.02  # 시장 전체 급변일 기준: KOSPI 일 수익률 절댓값
PRICE_LIMIT = 0.30  # 가격제한폭
SHARES_CHANGE_MIN = 0.01  # 주식 수가 바뀌었다고 볼 최소 변화
SPLIT_TOLERANCE = 0.1  # 분할·병합 판별: 주식 수 비율 × 가격 비율이 1에서 벗어나도 되는 폭
DISCLOSURE_START = date(2021, 12, 1)  # raw_disclosures 수집 시작일
TOP_N = 200

OUT_COLUMNS = ['stock_code', 'market', 'jump_date', 'prev_date', 'daily_return', 'vol_120', 'multiple',
               'kospi_return', 'exclude_reason', 'date_usable', 'disclosure_covered', 'kospi_top200']

PRICE_QUERY = '''
SELECT stock_code, trade_date, close::float AS close, volume, listed_shares, market, market_cap
FROM raw_prices WHERE source = 'krx' {where}
ORDER BY stock_code, trade_date
'''
KOSPI_QUERY = "SELECT obs_date, value::float FROM raw_indicators WHERE indicator_code = 'KS11' ORDER BY obs_date"


def load_inputs(stocks=None):
    '''KRX 일별 시세와 KOSPI 지수 읽기 (읽기 전용)'''
    import load_raw
    where, params = '', None
    if stocks:
        where, params = 'AND stock_code = ANY(%s)', (list(stocks),)
    with load_raw.connect() as conn:
        conn.read_only = True
        prices = pd.DataFrame(conn.execute(PRICE_QUERY.format(where=where), params).fetchall(),
                              columns=['stock_code', 'trade_date', 'close', 'volume', 'listed_shares', 'market', 'market_cap'])
        kospi = pd.DataFrame(conn.execute(KOSPI_QUERY).fetchall(), columns=['trade_date', 'kospi_close'])
    return prices, kospi


def load_adjust_events(path=ADJUST_EVENTS_PATH):
    '''수정주가 이벤트일 (종목코드, 날짜) 집합'''
    if not path.exists():
        raise SystemExit(f'{path} 없음: price_adjust_events.py를 먼저 실행')
    events = pd.read_csv(path, dtype={'stock_code': str}, parse_dates=['event_date'])
    return set(zip(events['stock_code'], events['event_date'].dt.date))


def kospi_returns(kospi):
    '''KOSPI 일 수익률 (날짜 -> 수익률)'''
    k = kospi.sort_values('trade_date')
    return dict(zip(k['trade_date'], k['kospi_close'].pct_change()))


def top_codes(prices, n=TOP_N):
    '''시세 마지막 거래일 KOSPI 시가총액 상위 n개 종목코드'''
    last = prices['trade_date'].max()
    day = prices[(prices['trade_date'] == last) & (prices['market'] == 'KOSPI')]
    return set(day.nlargest(n, 'market_cap')['stock_code'])


def compute_returns(prices, adjust_events):
    '''거래량 0인 날을 뺀 일 수익률과 가짜 수익률 사유 계산'''
    df = prices.sort_values(['stock_code', 'trade_date']).reset_index(drop=True)
    # 직전 거래일과 거래정지 직후 여부는 거래량 0인 날을 빼기 전에 구함
    df['prev_date'] = df.groupby('stock_code')['trade_date'].shift(1)
    df['after_halt'] = df.groupby('stock_code')['volume'].shift(1).eq(0)
    df = df[df['volume'] > 0].copy()
    grouped = df.groupby('stock_code')
    df['daily_return'] = df['close'] / grouped['close'].shift(1) - 1
    shares_ratio = df['listed_shares'] / grouped['listed_shares'].shift(1)
    price_ratio = df['close'] / grouped['close'].shift(1)
    df['split_merge'] = ((shares_ratio - 1).abs() > SHARES_CHANGE_MIN) & ((shares_ratio * price_ratio - 1).abs() <= SPLIT_TOLERANCE)
    df['adjust_event'] = [(c, d) in adjust_events for c, d in zip(df['stock_code'], df['trade_date'])]
    df['over_limit'] = df['daily_return'].abs() > PRICE_LIMIT + 0.005  # 호가 단위 반올림 여유 0.5%p
    return df


def add_volatility(df, window=VOL_WINDOW, min_periods=VOL_MIN_PERIODS):
    '''가짜 수익률을 뺀 직전 window개 수익률의 표준편차 (오늘 제외)'''
    fake = df['adjust_event'] | df['split_merge'] | df['after_halt'] | df['over_limit']
    clean = df['daily_return'].where(~fake)
    df['vol_120'] = clean.groupby(df['stock_code']).transform(
        lambda s: s.shift(1).rolling(window, min_periods=min_periods).std())
    return df


def exclude_reasons(row, kospi_ret):
    reasons = []
    k = kospi_ret.get(row['trade_date'])
    if k is not None and pd.notna(k) and abs(k) >= MARKET_MOVE:
        reasons.append('market')
    for flag in ('adjust_event', 'split_merge', 'after_halt', 'over_limit'):
        if row[flag]:
            reasons.append(flag)
    return ';'.join(reasons)


def find_jumps(prices, kospi, adjust_events, top=None, multiple=JUMP_MULTIPLE):
    '''급변일 후보 표 생성. 제외 사유가 있는 날도 기록 (재생성·분석용)'''
    df = add_volatility(compute_returns(prices, adjust_events))
    df['multiple'] = df['daily_return'].abs() / df['vol_120']
    jumps = df[(df['vol_120'] > 0) & (df['multiple'] >= multiple)].copy()
    kospi_ret = kospi_returns(kospi)
    jumps['kospi_return'] = jumps['trade_date'].map(kospi_ret)
    jumps['exclude_reason'] = [exclude_reasons(r, kospi_ret) for _, r in jumps.iterrows()]
    jumps['date_usable'] = jumps['exclude_reason'] == ''
    jumps['disclosure_covered'] = jumps['prev_date'] >= DISCLOSURE_START
    jumps['kospi_top200'] = jumps['stock_code'].isin(top or set())
    out = jumps.rename(columns={'trade_date': 'jump_date'})[OUT_COLUMNS]
    return out.round({'daily_return': 6, 'vol_120': 6, 'multiple': 3, 'kospi_return': 6}).reset_index(drop=True)


def summarize(jumps):
    usable = jumps[jumps['date_usable'] & jumps['disclosure_covered']]
    print(f'급변일 후보 {len(jumps):,}건, 제외 사유 없음 {int(jumps["date_usable"].sum()):,}건, '
          f'그중 공시 수집 기간 {len(usable):,}건')
    reasons = jumps['exclude_reason'].str.split(';').explode()
    print('제외 사유별 건수:', reasons[reasons != ''].value_counts().to_dict())
    scopes = {'전체': usable, 'KOSPI': usable[usable['market'] == 'KOSPI'], 'KOSPI 상위 200': usable[usable['kospi_top200']]}
    for name, part in scopes.items():
        print(f'  {name}: {len(part):,}건, 종목 {part["stock_code"].nunique():,}개')


def window_masks(d, jump_date, prev_date, cal):
    '''한 종목 공시 d의 (원인 후보 구간, 접수 시각 모르는 경계일, 급변일 전후 DISTRACTOR_DAYS 거래일) 여부

    - 원인 후보 구간: 전 거래일 15:30 초과 ~ 급변일 15:30 미만. 사이 휴일 접수 공시는 시각과 관계없이 포함
    - cal: 거래일 DatetimeIndex 오름차순
    '''
    known = d['rcept_time'].notna()
    ts = d['rcept_dt'] + pd.to_timedelta(d['rcept_time'].fillna('00:00') + ':00')
    holiday = (d['rcept_dt'] > prev_date) & (d['rcept_dt'] < jump_date)
    in_window = holiday | (known & (ts > prev_date + MARKET_CLOSE) & (ts < jump_date + MARKET_CLOSE))
    edge_unknown = ~known & d['rcept_dt'].isin([prev_date, jump_date])
    pos = cal.searchsorted(jump_date)
    lo, hi = cal[max(pos - DISTRACTOR_DAYS, 0)], cal[min(pos + DISTRACTOR_DAYS, len(cal) - 1)]
    return in_window, edge_unknown, (d['rcept_dt'] >= lo) & (d['rcept_dt'] <= hi)


def link_candidates(jumps, disclosures, calendar):
    '''급변일마다 원인 후보·판정 남은 공시·오답 공시 수 계산

    - jumps: stock_code, jump_date, prev_date (Timestamp)
    - disclosures: rcept_no, stock_code, rcept_dt(Timestamp), rcept_time('HH:MM' 또는 빈 값), risk_type, use
    - calendar: 거래일 Timestamp 오름차순 목록 (전후 20거래일 계산용)
    '''
    cal = pd.DatetimeIndex(calendar)
    by_stock = dict(tuple(disclosures.groupby('stock_code')))
    empty = disclosures.iloc[0:0]
    rule_col = 'rule_use' if 'rule_use' in disclosures else 'use'
    rows = []
    for j in jumps.itertuples(index=False):
        d = by_stock.get(j.stock_code, empty)
        in_window, edge_unknown, near = window_masks(d, j.jump_date, j.prev_date, cal)
        cands = d[in_window & (d['use'] == 'risk')]
        unresolved = (in_window & d['use'].isin(UNRESOLVED_USES)) | (edge_unknown & d['use'].isin(UNRESOLVED_USES | {'risk'}))
        distractors = d[near & (d['use'] == 'distractor') & ~in_window]
        one = len(cands) == 1
        rows.append({
            'stock_code': j.stock_code, 'jump_date': j.jump_date.date(), 'prev_date': j.prev_date.date(),
            'candidate_count': len(cands), 'cause_rcept_no': cands['rcept_no'].iloc[0] if one else '',
            'cause_risk_type': cands['risk_type'].iloc[0] if one else '',
            'unresolved_count': int(unresolved.sum()), 'distractor_count': len(distractors),
            'usable_rule': one and not unresolved.any() and len(distractors) >= MIN_DISTRACTORS,
            # 본문 판정 대상: 보고서명 규칙에서 needs_body인 구간 공시 (본문 판정 후에도 대상 목록이 줄지 않게 규칙 판정 기준)
            'body_targets': ';'.join(d.loc[(in_window | edge_unknown) & (d[rule_col] == 'needs_body'), 'rcept_no']),
        })
    return pd.DataFrame(rows)


def load_link_inputs(dates_path=OUT_PATH):
    '''원인 후보 연결 입력: 대상 급변일, 대상 종목 공시(접수 시각·규칙 판정 포함), 거래일 목록'''
    import load_raw
    jumps = pd.read_csv(dates_path, dtype={'stock_code': str}, parse_dates=['jump_date', 'prev_date'])
    jumps = jumps[jumps['date_usable'] & jumps['disclosure_covered'] & jumps['kospi_top200']]
    with load_raw.connect() as conn:
        conn.read_only = True
        disclosures = pd.DataFrame(conn.execute(
            'SELECT rcept_no, stock_code, rcept_dt FROM raw_disclosures WHERE stock_code = ANY(%s) AND rcept_dt >= %s',
            (list(jumps['stock_code'].unique()), DISCLOSURE_START)).fetchall(), columns=['rcept_no', 'stock_code', 'rcept_dt'])
        calendar = [r[0] for r in conn.execute(KOSPI_QUERY).fetchall()]
    disclosures['rcept_dt'] = pd.to_datetime(disclosures['rcept_dt'])
    times = pd.read_csv(TIMES_PATH, dtype=str)[['rcept_no', 'rcept_time']]
    disclosures = disclosures.merge(load_labels(), on='rcept_no', how='left').merge(times, on='rcept_no', how='left')
    return jumps, disclosures, pd.to_datetime(calendar)


def load_labels():
    '''보고서명 규칙 판정 위에 본문 판정, 사람 검수 결과(use와 reviewer를 채운 행) 순서로 덮어쓴 판정표'''
    cols = ['rcept_no', 'risk_type', 'use']
    labels = pd.read_csv(LABELS_PATH, dtype=str)[cols]
    rule_use = labels.set_index('rcept_no')['use']
    overrides = []
    if BODY_LABELS_PATH.exists():
        overrides.append(pd.read_csv(BODY_LABELS_PATH, dtype=str)[cols])
    if REVIEW_PATH.exists():
        review = pd.read_csv(REVIEW_PATH, dtype=str)
        if not review['rcept_no'].str.fullmatch(r'\d{14}').all():
            raise ValueError(f'{REVIEW_PATH}의 rcept_no가 14자리 숫자가 아님. Excel로 저장하면 공시번호가 지수 표기(2.02E+13)로 바뀌므로 메모장 등 텍스트 편집기로 수정')
        overrides.append(review.loc[review['reviewer'].fillna('') != '', cols])  # 초안(검수자 미기재)은 반영하지 않음
    for o in overrides:
        o = o[o['use'].notna() & (o['use'] != '')]
        labels = pd.concat([labels[~labels['rcept_no'].isin(o['rcept_no'])], o], ignore_index=True)
    labels['rule_use'] = labels['rcept_no'].map(rule_use)  # 덮어쓰기 전 보고서명 규칙 판정
    return labels


def run_link(out_path=CANDIDATES_PATH):
    jumps, disclosures, calendar = load_link_inputs()
    linked = link_candidates(jumps, disclosures, calendar)
    linked.to_csv(out_path, index=False, encoding='utf-8-sig')
    targets = sorted({no for s in linked['body_targets'] if s for no in s.split(';')})
    pd.DataFrame({'rcept_no': targets}).to_csv(BODY_TARGETS_PATH, index=False, encoding='utf-8-sig')
    print(f'저장: {out_path} (급변일 {len(linked):,}건), 본문 판정 대상 {len(targets):,}건 -> {BODY_TARGETS_PATH}')
    print('원인 후보 수:', linked['candidate_count'].clip(upper=3).value_counts().sort_index().to_dict(), '(3은 3건 이상)')
    one = linked[linked['candidate_count'] == 1]
    print(f'후보 1건 {len(one):,}건 중 판정 남은 공시 없음 {int((one["unresolved_count"] == 0).sum()):,}건, '
          f'오답 공시 3건 이상 {int((one["distractor_count"] >= MIN_DISTRACTORS).sum()):,}건, usable_rule {int(linked["usable_rule"].sum()):,}건')
    print('usable_rule 위험 유형:', linked.loc[linked['usable_rule'], 'cause_risk_type'].value_counts().to_dict())
    return linked


def run(stocks=None, out_path=OUT_PATH):
    prices, kospi = load_inputs(stocks)
    jumps = find_jumps(prices, kospi, load_adjust_events(), top=top_codes(prices))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    jumps.to_csv(out_path, index=False, encoding='utf-8-sig')
    print(f'저장: {out_path}')
    summarize(jumps)
    return jumps


def main():
    parser = argparse.ArgumentParser(description='주가 급변일 탐지 (날짜 탐지와 제외 조건 판정)')
    parser.add_argument('--stocks', default='', help='종목코드 목록 (쉼표 구분, 없으면 전체)')
    parser.add_argument('--out', type=Path, default=OUT_PATH)
    parser.add_argument('--link', action='store_true', help='날짜 탐지 대신 원인 후보 연결만 실행')
    args = parser.parse_args()
    if args.link:
        run_link()
        return
    stocks = [c.strip() for c in args.stocks.split(',') if c.strip()] or None
    run(stocks, args.out)


if __name__ == '__main__':
    main()
