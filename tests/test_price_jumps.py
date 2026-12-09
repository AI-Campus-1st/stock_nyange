'''주가 급변일 탐지 테스트 (합성 데이터)'''
import importlib.util
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'price_jumps.py'
spec = importlib.util.spec_from_file_location('price_jumps', MODULE_PATH)
pj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pj)

START = date(2022, 1, 3)
N = 200


def day(i):
    return START + timedelta(days=i)


def make_prices(code='000001', jump_at=150, jump=0.10, seed=0, volume=None, shares=None, closes=None):
    '''하루 ±1% 안팎으로 움직이다 jump_at일에 jump만큼 움직이는 종가'''
    rng = np.random.default_rng(seed)
    if closes is None:
        rets = rng.normal(0, 0.01, N)
        rets[jump_at] = jump
        closes = 10000 * np.cumprod(1 + rets)
    return pd.DataFrame({
        'stock_code': code, 'trade_date': [day(i) for i in range(N)], 'close': closes,
        'volume': volume if volume is not None else [1000] * N,
        'listed_shares': shares if shares is not None else [100] * N,
        'market': 'KOSPI', 'market_cap': 1,
    })


def flat_kospi(move_at=None, move=0.0):
    values = [2500.0] * N
    if move_at is not None:
        values = values[:move_at] + [2500.0 * (1 + move)] * (N - move_at)
    return pd.DataFrame({'trade_date': [day(i) for i in range(N)], 'kospi_close': values})


def test_jump_detected_and_usable():
    jumps = pj.find_jumps(make_prices(), flat_kospi(), set())
    row = jumps[jumps['jump_date'] == day(150)]
    assert len(row) == 1
    assert bool(row.iloc[0]['date_usable'])
    assert row.iloc[0]['prev_date'] == day(149)
    assert row.iloc[0]['multiple'] >= 3


def test_market_wide_day_excluded():
    jumps = pj.find_jumps(make_prices(), flat_kospi(move_at=150, move=-0.03), set())
    row = jumps[jumps['jump_date'] == day(150)].iloc[0]
    assert row['exclude_reason'] == 'market'
    assert not row['date_usable']


def test_adjust_event_excluded():
    jumps = pj.find_jumps(make_prices(), flat_kospi(), {('000001', day(150))})
    assert jumps[jumps['jump_date'] == day(150)].iloc[0]['exclude_reason'] == 'adjust_event'


def test_split_excluded_and_not_in_volatility():
    # 120일째 5:1 분할(주가 1/5, 주식 수 5배), 150일째 실제 급변(+10%)
    rng = np.random.default_rng(1)
    rets = rng.normal(0, 0.01, N)
    rets[150] = 0.10
    closes = 50000 * np.cumprod(1 + rets)
    closes[120:] = closes[120:] / 5
    shares = [100] * 120 + [500] * (N - 120)
    jumps = pj.find_jumps(make_prices(closes=closes, shares=shares), flat_kospi(), set())
    split_row = jumps[jumps['jump_date'] == day(120)].iloc[0]
    assert 'split_merge' in split_row['exclude_reason']
    # 분할일 -80%가 변동성에 들어가지 않아 150일째 급변을 그대로 잡음
    assert bool(jumps[jumps['jump_date'] == day(150)].iloc[0]['date_usable'])


def test_after_halt_first_day_excluded():
    volume = [1000] * N
    volume[148] = volume[149] = 0  # 이틀 거래정지 후 150일째 재개
    jumps = pj.find_jumps(make_prices(volume=volume), flat_kospi(), set())
    row = jumps[jumps['jump_date'] == day(150)].iloc[0]
    assert row['exclude_reason'] == 'after_halt'
    assert row['prev_date'] == day(149)  # 직전 거래일은 거래정지일


def link_case(rows):
    '''급변일 2024-03-08(금), 직전 거래일 2024-03-07. rows: (rcept_no, rcept_dt, rcept_time, use)'''
    jumps = pd.DataFrame({'stock_code': ['000001'], 'jump_date': [pd.Timestamp('2024-03-08')],
                          'prev_date': [pd.Timestamp('2024-03-07')]})
    d = pd.DataFrame(rows, columns=['rcept_no', 'rcept_dt', 'rcept_time', 'use'])
    d['stock_code'] = '000001'
    d['rcept_dt'] = pd.to_datetime(d['rcept_dt'])
    d['risk_type'] = d['use'].map({'risk': '자금조달'}).fillna('해당 없음')
    calendar = pd.bdate_range('2024-01-02', '2024-05-31')
    return pj.link_candidates(jumps, d, calendar).iloc[0]


DISTRACTORS = [('d1', '2024-02-20', '16:00', 'distractor'), ('d2', '2024-02-27', '16:00', 'distractor'),
               ('d3', '2024-03-20', '16:00', 'distractor')]


def test_link_one_candidate_usable():
    row = link_case([
        ('c1', '2024-03-07', '16:10', 'risk'),  # 직전 거래일 장 마감 후 -> 후보
        ('x1', '2024-03-07', '10:00', 'risk'),  # 직전 거래일 장중 -> 구간 밖
        ('x2', '2024-03-08', '16:00', 'risk'),  # 급변일 장 마감 후 -> 구간 밖
        ('n1', '2024-03-08', '09:00', 'no_distractor'),  # 구간 안이지만 위험 공시 아님
    ] + DISTRACTORS)
    assert row['candidate_count'] == 1 and row['cause_rcept_no'] == 'c1'
    assert row['unresolved_count'] == 0 and row['distractor_count'] == 3
    assert bool(row['usable_rule'])


def test_link_unknown_time_and_needs_body_block_usable():
    row = link_case([('c1', '2024-03-08', '08:00', 'risk'), ('u1', '2024-03-07', None, 'risk')] + DISTRACTORS)
    assert row['candidate_count'] == 1 and row['unresolved_count'] == 1  # 시각 모르는 당일 위험 공시
    assert not row['usable_rule']
    row = link_case([('c1', '2024-03-08', '08:00', 'risk'), ('b1', '2024-03-08', '09:30', 'needs_body')] + DISTRACTORS)
    assert row['unresolved_count'] == 1 and not row['usable_rule']


def test_link_two_candidates_and_few_distractors():
    row = link_case([('c1', '2024-03-08', '08:00', 'risk'), ('c2', '2024-03-07', '17:00', 'risk')] + DISTRACTORS)
    assert row['candidate_count'] == 2 and row['cause_rcept_no'] == '' and not row['usable_rule']
    row = link_case([('c1', '2024-03-08', '08:00', 'risk'), ('d9', '2024-01-05', '16:00', 'distractor')])  # 20거래일 밖
    assert row['distractor_count'] == 0 and not row['usable_rule']


def test_not_enough_history():
    jumps = pj.find_jumps(make_prices(jump_at=50), flat_kospi(), set())
    assert jumps[jumps['jump_date'] == day(50)].empty  # 유효 수익률 100개 미만이라 변동성 없음
