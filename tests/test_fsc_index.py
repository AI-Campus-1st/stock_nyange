'''금융위원회_지수시세정보 수집기 테스트 (API 호출을 가짜 응답으로 바꿔 네트워크 없이 실행)'''
import importlib.util
import sys
from datetime import date
from pathlib import Path

import pandas as pd

COLLECT_DIR = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'
sys.path.insert(0, str(COLLECT_DIR))


def load(name):
    spec = importlib.util.spec_from_file_location(name, COLLECT_DIR / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fi = load('fsc_index')


def item(day, close, name='코스피'):
    return {'basDt': day, 'idxNm': name, 'idxCsf': 'KOSPI시리즈', 'clpr': str(close), 'mkp': '1', 'hipr': '2',
            'lopr': '0.5', 'trqu': '10', 'trPrc': '20', 'lstgMrktTotAmt': '30'}


def test_to_frame_exact_name_sorted_and_numeric():
    items = [item('20261215', 5010.04), item('20261212', 5131.24), item('20261215', 900, name='코스피 200')]
    frame = fi.to_frame(items, '코스피')
    assert list(frame.columns) == fi.COLUMNS
    assert list(frame['trade_date']) == ['2026-12-12', '2026-12-15']  # 다른 지수명 제외, 날짜 오름차순
    assert frame['close'].tolist() == [5131.24, 5010.04]


def test_next_start_without_file_is_start(tmp_path):
    assert fi.next_start(tmp_path / 'kospi_ohlcv.csv') == fi.START


def test_append_incremental_appends_after_last_date(tmp_path, monkeypatch):
    path = tmp_path / 'kospi_ohlcv.csv'
    pd.DataFrame([{'trade_date': '2026-12-11', 'open': 1, 'high': 2, 'low': 0.5, 'close': 5100.0, 'volume': 10,
                   'trading_value': 20, 'market_cap': 30}]).to_csv(path, index=False, encoding=fi.ENCODING)
    calls = []

    def fake_range(name, begin, end):
        calls.append((name, begin, end))
        return [item('20261212', 5131.24), item('20261215', 5010.04)]
    monkeypatch.setattr(fi, 'fetch_range', fake_range)
    assert fi.append_incremental(path, '코스피', end=date(2026, 12, 16)) == 2
    assert calls == [('코스피', '20261212', '20261217')]  # endBasDt 미포함이라 종료일 다음 날
    saved = pd.read_csv(path, encoding=fi.ENCODING)
    assert saved['trade_date'].tolist() == ['2026-12-11', '2026-12-12', '2026-12-15']


def test_append_incremental_nothing_new_makes_no_call(tmp_path, monkeypatch):
    path = tmp_path / 'kospi_ohlcv.csv'
    pd.DataFrame([{'trade_date': '2026-12-16'}]).to_csv(path, index=False, encoding=fi.ENCODING)
    monkeypatch.setattr(fi, 'fetch_range', lambda *a: (_ for _ in ()).throw(AssertionError('호출되면 안 됨')))
    assert fi.append_incremental(path, '코스피', end=date(2026, 12, 16)) == 0


def test_fetch_range_reads_all_pages(monkeypatch):
    pages = {1: (3, [item('20261211', 1), item('20261212', 2)]), 2: (3, [item('20261215', 3)])}
    monkeypatch.setattr(fi, 'fetch_page', lambda name, b, e, page: pages[page])
    monkeypatch.setattr(fi, 'time', type('T', (), {'sleep': staticmethod(lambda s: None)}))
    assert [it['basDt'] for it in fi.fetch_range('코스피', '20261211', '20261215')] == ['20261211', '20261212', '20261215']
