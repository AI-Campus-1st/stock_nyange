'''분할·병합·권리락 이벤트일 산출 테스트 (합성 데이터)'''
import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'price_adjust_events.py'
spec = importlib.util.spec_from_file_location('price_adjust_events', MODULE_PATH)
pae = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pae)


def series(code, raw, adj, shares, start=date(2024, 1, 2)):
    '''하루씩 늘어나는 날짜로 원 시가·수정 시가·주식 수 행 생성 (종가는 원 시가와 같게 둠)'''
    days = [start + timedelta(days=i) for i in range(len(raw))]
    return pd.DataFrame({'stock_code': code, 'trade_date': days, 'raw_open': raw, 'adj_open': adj,
                         'raw_close': raw, 'listed_shares': shares})


def test_split_detected_on_event_day():
    # 5:1 분할: 21번째 날부터 원 주가가 1/5, 주식 수 5배. 수정주가는 이전 가격을 1/5로 조정해 연속
    raw = [50000.0] * 20 + [10000.0] * 20
    adj = [10000.0] * 40
    shares = [100] * 20 + [500] * 20
    events = pae.find_events(pae.add_steps(series('000001', raw, adj, shares)))
    assert len(events) == 1
    row = events.iloc[0]
    assert row['event_date'] == date(2024, 1, 2) + timedelta(days=20)
    assert row['kind'] == 'split'
    assert abs(row['factor'] - 5) < 1e-6


def test_rights_without_share_change():
    # 유상증자 권리락: 원 주가가 3% 낮아지고 같은 날 주식 수 변화 없음
    raw = [10000.0] * 20 + [9700.0] * 20
    adj = [9700.0] * 40
    events = pae.find_events(pae.add_steps(series('000002', raw, adj, [100] * 40)))
    assert list(events['kind']) == ['rights']
    assert abs(events.iloc[0]['factor'] - 10000 / 9700) < 1e-6


def test_single_day_error_ignored():
    # 수정주가가 하루만 틀린 경우는 중앙값 비교에서 계단으로 잡히지 않음
    raw = [10000.0] * 40
    adj = [10000.0] * 40
    adj[15] = 12000.0
    events = pae.find_events(pae.add_steps(series('000003', raw, adj, [100] * 40)))
    assert events.empty


def test_merge_and_two_stocks():
    # 병합(10:1)과 변화 없는 종목이 섞여 있어도 종목별로 따로 계산
    raw = [500.0] * 20 + [5000.0] * 20
    adj = [5000.0] * 40
    merged = series('000004', raw, adj, [1000] * 20 + [100] * 20)
    flat = series('000005', [7000.0] * 40, [7000.0] * 40, [100] * 40)
    events = pae.find_events(pae.add_steps(pd.concat([flat, merged])))
    assert list(events['stock_code']) == ['000004']
    assert events.iloc[0]['kind'] == 'merge'


def test_classify_other_when_shares_change_elsewhere():
    assert pae.classify(0.5, 1.0) == 'other'
    assert pae.classify(2.0, 1.0) == 'rights'
    assert pae.classify(2.0, 2.05) == 'split'
