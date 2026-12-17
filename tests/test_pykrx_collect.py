'''pykrx 수집기 테스트 (pykrx·FinanceDataReader 호출을 가짜 DataFrame으로 바꿔 네트워크 없이 실행)'''
import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

COLLECT_DIR = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'
sys.path.insert(0, str(COLLECT_DIR))


def load(name):
    spec = importlib.util.spec_from_file_location(name, COLLECT_DIR / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pk = load('pykrx_collect')
load_raw = load('load_raw')


class FakeStock:
    '''pykrx.stock 대신 쓰는 가짜 객체. 지수 호출 결과를 생성자로 받음'''

    def __init__(self, index_frame=None):
        self.index_frame = index_frame if index_frame is not None else pd.DataFrame()
        self.calls = []

    def get_market_ticker_list(self, day, market='KOSPI'):
        return {'KOSPI': ['005930', '005935'], 'KOSDAQ': ['035720']}[market]

    def get_market_ticker_name(self, code):
        return {'005930': '삼성전자', '005935': '삼성전자우', '035720': '카카오'}[code]

    def get_index_ohlcv(self, start, end, ticker):
        self.calls.append((start, end, ticker))
        return self.index_frame


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(pk, 'INTERVAL', 0)


def delisted_frame():
    return pd.DataFrame({
        'Symbol': ['111110', '222220', '333335', '035720', '444440'],
        'Name': ['폐지보통', '오래된폐지', '폐지우선주', '카카오', '코넥스폐지'],
        'Market': ['KOSDAQ', 'KOSPI', 'KOSPI', 'KOSDAQ', 'KONEX'],
        'SecuGroup': ['주권', '주권', '주권', '주권', '주권'],
        'DelistingDate': ['2020-03-02', '2014-12-30', '2021-01-04', '2019-05-01', '2023-07-10'],
    })


def test_load_targets_filters_and_prefers_listed(tmp_path, monkeypatch):
    monkeypatch.setattr(pk, 'stock', FakeStock())
    monkeypatch.setattr(pk, 'delisted_listing', delisted_frame)
    targets = pk.load_targets(date(2026, 12, 4), tmp_path).set_index('stock_code')

    assert sorted(targets.index) == ['005930', '035720', '111110', '444440']  # 우선주·2015년 이전 폐지 제외
    assert targets.loc['035720', 'status'] == 'listed'  # 상장·폐지 중복 시 상장 쪽
    assert targets.loc['444440', 'market'] == 'KONEX'
    assert targets.loc['111110', 'delisted_on'] == '2020-03-02'
    assert (tmp_path / 'adjusted_targets.csv').exists()


def test_normalize_columns_and_trade_date():
    frame = pd.DataFrame(
        {'시가': [100], '고가': [110], '저가': [90], '종가': [105], '거래량': [1000], '등락률': [5.000000123]},
        index=pd.DatetimeIndex(['2026-11-25'], name='날짜'))
    out = pk.normalize(frame, pk.ADJUSTED_COLUMNS)
    assert list(out.columns) == ['trade_date', 'open', 'high', 'low', 'close', 'volume', 'change_pct']
    assert out.loc[0, 'trade_date'] == '2026-11-25'
    assert out.loc[0, 'change_pct'] == 5.0


def test_normalize_rounds_float32_ratio():
    frame = pd.DataFrame({'종가': [4697.51], '등락률': [0.5], 'PER': [9.760000228881836], 'PBR': [1.0],
                          '배당수익률': [1.8]}, index=pd.DatetimeIndex(['2026-11-25']))
    assert pk.normalize(frame, pk.FUNDAMENTAL_COLUMNS).loc[0, 'per'] == 9.76


def test_next_start_without_file(tmp_path):
    assert pk.next_start(tmp_path / 'none.csv') == pk.START


def test_next_start_after_last_date(tmp_path):
    path = tmp_path / 'kospi_ohlcv.csv'
    pd.DataFrame({'trade_date': ['2026-11-24', '2026-11-25']}).to_csv(path, index=False, encoding=pk.ENCODING)
    assert pk.next_start(path) == date(2026, 11, 26)


def test_empty_index_response_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(pk, 'stock', FakeStock())
    with pytest.raises(RuntimeError, match='빈 응답'):
        pk.collect_index(date(2026, 11, 2), date(2026, 11, 6), tmp_path)


def test_index_appends_without_duplicates(tmp_path, monkeypatch):
    frame = pd.DataFrame({'시가': [1.0], '고가': [1.0], '저가': [1.0], '종가': [4697.51], '거래량': [1],
                          '거래대금': [1], '상장시가총액': [1]}, index=pd.DatetimeIndex(['2026-11-25']))
    fake = FakeStock(frame)
    monkeypatch.setattr(pk, 'stock', fake)
    pk.collect_index(date(2026, 11, 25), date(2026, 11, 25), tmp_path)
    pk.collect_index(date(2026, 11, 25), date(2026, 11, 25), tmp_path)
    saved = pd.read_csv(tmp_path / 'index' / 'kospi_ohlcv.csv', encoding=pk.ENCODING)
    assert len(saved) == 1 and saved.loc[0, 'close'] == 4697.51
    assert {ticker for _, _, ticker in fake.calls} == {'1001', '2001'}


def test_index_skips_when_up_to_date(tmp_path, monkeypatch):
    path = tmp_path / 'index' / 'kospi_ohlcv.csv'
    path.parent.mkdir()
    pd.DataFrame({'trade_date': ['2026-11-25']}).to_csv(path, index=False, encoding=pk.ENCODING)
    fake = FakeStock()
    monkeypatch.setattr(pk, 'stock', fake)
    assert pk.append_incremental(path, lambda s, e: fake.get_index_ohlcv(s, e, '1001'),
                                 pk.INDEX_COLUMNS, end=date(2026, 11, 25)) == 0
    assert fake.calls == []


def test_default_end_is_yesterday():
    assert pk.default_end() == date.today() - timedelta(days=1)


def test_indicator_rows_codes_units_and_blank(tmp_path):
    pd.DataFrame({'trade_date': ['2026-11-25', '2026-11-26'], 'close': [4697.51, 4700.0], 'change_pct': [0.5, 0.1],
                  'per': [7.76, None], 'pbr': [1.16, 1.17], 'dividend_yield': [0.0, 1.8]}).to_csv(
        tmp_path / 'kospi_fundamental.csv', index=False, encoding=pk.ENCODING)
    pd.DataFrame({'trade_date': ['2026-11-25'], 'close': [4697.51]}).to_csv(
        tmp_path / 'kospi_ohlcv.csv', index=False, encoding=pk.ENCODING)
    rows = {(code, str(day)): (str(value), unit, freq, source)
            for code, day, value, unit, freq, source in load_raw.pykrx_indicator_rows(tmp_path)}
    assert rows[('KOSPI_PER', '2026-11-25')] == ('7.76', '배', 'D', 'pykrx')
    assert ('KOSPI_PER', '2026-11-26') not in rows  # 빈 값 제외
    assert rows[('KOSPI_DY', '2026-11-25')][:2] == ('0.0', '%')  # 0은 그대로
    assert not any(code in ('KS11', 'KQ11') for code, _ in rows)  # 지수는 금융위 지수시세로 이전


def test_market_index_rows_source_fsc(tmp_path):
    pd.DataFrame({'trade_date': ['2026-12-15'], 'open': [5105.12], 'high': [5105.4], 'low': [4899.99],
                  'close': [5010.04], 'volume': [1], 'trading_value': [1], 'market_cap': [1]}).to_csv(
        tmp_path / 'kospi_ohlcv.csv', index=False, encoding=pk.ENCODING)
    rows = list(load_raw.market_index_rows(tmp_path))
    assert [(r[0], str(r[1]), str(r[2]), r[3], r[5]) for r in rows] == [('KS11', '2026-12-15', '5010.04', 'pt', 'fsc')]


def test_price_rows_source_and_market(tmp_path):
    path = tmp_path / '444440.csv'
    pd.DataFrame({'trade_date': ['2023-07-07'], 'stock_code': ['444440'], 'open': [1000.0], 'high': [1100.0],
                  'low': [900.0], 'close': [950.0], 'volume': [0], 'change_pct': [-5.0]}).to_csv(
        path, index=False, encoding=pk.ENCODING)
    (row,) = load_raw.pykrx_price_rows(path, 'KONEX')
    assert row[:3] == ('444440', date(2023, 7, 7), 'pykrx')
    assert row[6] == 950 and row[7] == 0  # 종가, 거래량 0(거래정지)
    assert row[8:] == (None, None, None, 'KONEX')
