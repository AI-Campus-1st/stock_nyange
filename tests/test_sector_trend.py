'''업종 대장주·업종 트렌드 지표 테스트 (합성 데이터)'''
import importlib.util
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'sector_trend.py'
spec = importlib.util.spec_from_file_location('sector_trend', MODULE_PATH)
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)


SECTOR_ROWS = [
    ('000010', '가전자', 'KOSPI', '전기·전자', '9,000'),
    ('000020', '나전자', 'KOSPI', '전기·전자', '5,000'),
    ('000030', '다전자', 'KOSPI', '전기·전자', '3,000'),
    ('000040', '라전자', 'KOSPI', '전기·전자', '1,000'),
    ('000015', '가전자우', 'KOSPI', '전기·전자', '20,000'),  # 우선주: 제외
    ('000050', '마제약', 'KOSPI', '제약', '4,000'),        # 종목 1개 업종
    ('000060', '바바이오', 'KOSDAQ', '제약', '2,000'),      # 코스닥은 따로 묶음
]


def krics_tables(rows):
    '''SECTOR_ROWS -> ([(KRICS 파일 이름, 표)], {종목코드: 시장}). 업종마다 파일 1개'''
    tables = []
    for i, sector in enumerate(dict.fromkeys(r[3] for r in rows), start=1):
        members = [r for r in rows if r[3] == sector]
        table = pd.DataFrame({'종목코드': [r[0] for r in members], '종목명': [r[1] for r in members],
                              '현재가': '1,000', '상장시가총액(원)': [r[4] for r in members]})
        tables.append((f'대분류-{sector}(10-{i:02d}).xls', table))
    return tables, {r[0]: r[2] for r in rows}


def load_sectors(rows):
    tables, markets = krics_tables(rows)
    return st.krics_sectors(tables, markets)


def test_parse_krics_name():
    assert st.parse_krics_name('정보기술-반도체 및 디스플레이(50-30).xls') == ('정보기술', '반도체 및 디스플레이', '50-30')
    assert st.parse_krics_name('미디어·콘텐츠-통신 서비스(90-10).xls') == ('미디어·콘텐츠', '통신 서비스', '90-10')
    with pytest.raises(ValueError, match='형식'):
        st.parse_krics_name('kospi_20261202.csv')


def test_krics_sectors_uses_file_sector_and_price_market():
    sectors = load_sectors(SECTOR_ROWS)
    assert len(sectors) == 7
    assert set(sectors['market']) == {'KOSPI', 'KOSDAQ'}
    row = sectors[sectors['stock_code'] == '000010'].iloc[0]
    assert row['sector'] == '전기·전자' and row['market_cap'] == 9000


def test_krics_sectors_drops_unknown_market_and_konex():
    tables, markets = krics_tables(SECTOR_ROWS[:3])
    markets = {'000010': 'KOSPI', '000020': 'KONEX'}  # 000030은 시세에 없음
    sectors = st.krics_sectors(tables, markets)
    assert sectors['stock_code'].tolist() == ['000010']


def test_missing_column_raises():
    table = pd.DataFrame({'종목코드': ['000010'], '종목명': ['가']})
    with pytest.raises(ValueError, match='상장시가총액'):
        st.krics_sectors([('소재-소재(20-10).xls', table)], {'000010': 'KOSPI'})


def test_latest_markets_uses_last_trading_day():
    caps = pd.DataFrame({'date': ['20260101', '20260102'], 'stock_code': ['000010', '000010'],
                         'market': ['KOSDAQ', 'KOSPI'], 'market_cap': [1, 1]})  # 이전 상장
    assert st.latest_markets(caps) == {'000010': 'KOSPI'}


def test_select_leaders_top3_common_only():
    leaders = st.select_leaders(load_sectors(SECTOR_ROWS))
    elec = leaders[(leaders['market'] == 'KOSPI') & (leaders['sector'] == '전기·전자')].sort_values('rank')
    assert elec['stock_code'].tolist() == ['000010', '000020', '000030']  # 우선주·4위 제외
    assert elec['sector_size'].iloc[0] == 4
    pharma = leaders[leaders['sector'] == '제약']
    assert len(pharma) == 2 and set(pharma['market']) == {'KOSPI', 'KOSDAQ'}  # 시장별로 따로


def make_caps(days, values):
    '''values: {stock_code: (market, [일별 시가총액])}'''
    rows = []
    for code, (market, series) in values.items():
        for day, cap in zip(days, series):
            if cap is not None:
                rows.append({'date': day, 'stock_code': code, 'market': market, 'market_cap': cap})
    return pd.DataFrame(rows)


def test_build_trend_returns_and_labels():
    leaders = st.select_leaders(load_sectors(SECTOR_ROWS[:4]))
    days = [f'202601{d:02d}' for d in range(1, 4)]
    caps = make_caps(days, {
        '000010': ('KOSPI', [100, 100, 120]),
        '000020': ('KOSPI', [100, 100, 110]),
        '000030': ('KOSPI', [100, 100, 100]),
        '000040': ('KOSPI', [100, 100, 100]),
        '000090': ('KOSPI', [600, 600, 600]),  # 다른 업종 종목: 시장 합계에만 포함
    })
    trend = st.build_trend(leaders, caps, windows={'2d': 2}, threshold=0.03)
    row = trend.iloc[0]
    assert row['leader_return_2d'] == pytest.approx(30 / 300)        # 300 -> 330
    assert row['market_return_2d'] == pytest.approx(30 / 1000)       # 1000 -> 1030
    assert row['excess_return_2d'] == pytest.approx(0.1 - 0.03)
    assert row['trend_2d'] == '시장보다 강함'
    assert row['leaders_used_2d'] == 3


def test_split_does_not_change_return():
    '''액면분할은 시가총액이 그대로라 수익률에 영향 없음'''
    leaders = pd.DataFrame([{'market': 'KOSPI', 'sector': 'A', 'rank': 1, 'stock_code': '000010', 'name': '가', 'sector_size': 1}])
    days = ['20260101', '20260102']
    caps = make_caps(days, {'000010': ('KOSPI', [1000, 1000])})
    trend = st.build_trend(leaders, caps, windows={'1d': 1})
    assert trend.iloc[0]['leader_return_1d'] == pytest.approx(0)
    assert trend.iloc[0]['trend_1d'] == '시장과 비슷'


def test_not_enough_history_is_data_shortage():
    leaders = pd.DataFrame([{'market': 'KOSPI', 'sector': 'A', 'rank': 1, 'stock_code': '000010', 'name': '가', 'sector_size': 1}])
    caps = make_caps(['20260101'], {'000010': ('KOSPI', [1000])})
    trend = st.build_trend(leaders, caps, windows={'1m': 20})
    assert trend.iloc[0]['leader_return_1m'] is None
    assert trend.iloc[0]['trend_1m'] == '데이터 부족'


def test_new_listing_uses_only_stocks_with_both_dates():
    '''기간 시작일에 값이 없는 신규 상장 종목은 그 기간 계산에서 빼고, 사용 종목 수를 기록'''
    leaders = pd.DataFrame([
        {'market': 'KOSPI', 'sector': 'A', 'rank': 1, 'stock_code': '000010', 'name': '가', 'sector_size': 2},
        {'market': 'KOSPI', 'sector': 'A', 'rank': 2, 'stock_code': '000020', 'name': '나', 'sector_size': 2},
    ])
    days = ['20260101', '20260102']
    caps = make_caps(days, {'000010': ('KOSPI', [100, 90]), '000020': ('KOSPI', [None, 500])})
    trend = st.build_trend(leaders, caps, windows={'1d': 1})
    assert trend.iloc[0]['leader_return_1d'] == pytest.approx(-0.1)
    assert trend.iloc[0]['leaders_used_1d'] == 1


def test_base_date_cuts_future_data():
    leaders = pd.DataFrame([{'market': 'KOSPI', 'sector': 'A', 'rank': 1, 'stock_code': '000010', 'name': '가', 'sector_size': 1}])
    days = ['20260101', '20260102', '20260103']
    caps = make_caps(days, {'000010': ('KOSPI', [100, 110, 200])})
    trend = st.build_trend(leaders, caps, base_date='20260102', windows={'1d': 1})
    assert trend.iloc[0]['base_date'] == '20260102'
    assert trend.iloc[0]['leader_return_1d'] == pytest.approx(0.1)


@pytest.mark.parametrize('value,expected', [('KOSDAQ GLOBAL', 'KOSDAQ'), ('유가증권', 'KOSPI'), ('KOSPI', 'KOSPI'), ('코넥스', 'KONEX')])
def test_normalize_market(value, expected):
    assert st.normalize_market(value) == expected


def test_load_krx_caps_filters_dates(tmp_path):
    for day, cap in (('20260101', 100), ('20260102', 110), ('20260103', 120)):
        pd.DataFrame({'BAS_DD': [day], 'ISU_CD': ['000010'], 'MKT_NM': ['KOSPI'], 'MKTCAP': [cap]}).to_csv(
            tmp_path / f'{day}.csv', index=False, encoding='utf-8-sig')
    caps = st.load_krx_caps(tmp_path, start='20260102', end='20260102')
    assert caps['date'].tolist() == ['20260102']
    assert caps['market_cap'].tolist() == [110]


def _stock_sectors():
    return pd.DataFrame([
        {'stock_code': '000010', 'name': '가', 'market': 'KOSPI', 'sector': 'A', 'market_cap': 900},
        {'stock_code': '000020', 'name': '나', 'market': 'KOSPI', 'sector': 'A', 'market_cap': 500},
        {'stock_code': '000030', 'name': '다', 'market': 'KOSPI', 'sector': 'A', 'market_cap': 300},
        {'stock_code': '000040', 'name': '라', 'market': 'KOSPI', 'sector': 'A', 'market_cap': 100},
        {'stock_code': '000050', 'name': '마', 'market': 'KOSPI', 'sector': 'B', 'market_cap': 100},
    ])


def test_leaders_excluding_fills_next_rank():
    market, sector, peers = st.leaders_excluding('000010', _stock_sectors())
    assert (market, sector) == ('KOSPI', 'A')
    assert peers == ['000020', '000030', '000040']  # 내 종목(1위)을 빼고 2~4위
    _, _, peers = st.leaders_excluding('000040', _stock_sectors())
    assert peers == ['000010', '000020', '000030']


def test_watchlist_trend_compares_stock_with_peers():
    stock_sectors = _stock_sectors()
    days = ['20260101', '20260102']
    caps = make_caps(days, {
        '000010': ('KOSPI', [100, 100]), '000020': ('KOSPI', [100, 100]),
        '000030': ('KOSPI', [100, 100]), '000040': ('KOSPI', [100, 120]),
        '000050': ('KOSPI', [100, 100]),
    })
    trend = pd.DataFrame([{'market': 'KOSPI', 'sector': 'A', 'trend_1d': '시장과 비슷'}])
    report = st.watchlist_trend(['000040', '40'], stock_sectors, trend, caps, windows={'1d': 1})
    row = report.iloc[0]
    assert row['sector'] == 'A' and row['status'] == 'ok'
    assert row['stock_return_1d'] == pytest.approx(0.2)
    assert row['peer_return_1d'] == pytest.approx(0.0)
    assert row['compare_1d'] == '업종보다 강함'
    assert row['sector_trend_1d'] == '시장과 비슷'
    assert report.iloc[1]['stock_code'] == '000040'  # 앞자리 0 보정


def test_watchlist_unknown_stock_and_single_member_sector():
    stock_sectors = _stock_sectors()
    caps = make_caps(['20260101', '20260102'], {'000050': ('KOSPI', [100, 100])})
    trend = pd.DataFrame([{'market': 'KOSPI', 'sector': 'B', 'trend_1d': '데이터 부족'}])
    report = st.watchlist_trend(['999990', '000050'], stock_sectors, trend, caps, windows={'1d': 1})
    assert report.iloc[0]['status'] == '업종 정보 없음'
    assert report.iloc[1]['status'] == '같은 업종 종목 없음'
    assert report.iloc[1]['compare_1d'] == '데이터 부족'


def test_stock_sector_table_excludes_preferred():
    table = st.stock_sector_table(load_sectors(SECTOR_ROWS))
    assert '000015' not in set(table['stock_code'])
    assert len(table) == 6


def test_db_rows_match_table_columns():
    sectors = load_sectors(SECTOR_ROWS[:4])
    leaders = st.select_leaders(sectors)
    days = [f'202601{d:02d}' for d in range(1, 26)]  # 25거래일: 1개월(20일) 계산 가능, 6개월은 부족
    caps = make_caps(days, {code: ('KOSPI', [100] * 4 + [100 + i for i in range(21)])
                            for code in ('000010', '000020', '000030', '000040')})
    trend = st.build_trend(leaders, caps, windows={'1m': 20, '3m': 60, '6m': 120})
    base = trend['base_date'].iloc[0]

    stock = list(st.stock_sector_rows(st.stock_sector_table(sectors), base))
    assert stock[0] == (date(2026, 1, 25), '000010', '가전자', 'KOSPI', '전기·전자', 9000)

    leader = list(st.leader_rows(leaders, caps, base))
    assert leader[0][:6] == (date(2026, 1, 25), 'KOSPI', '전기·전자', 1, '000010', 120)  # 기준일 시세의 시가총액
    assert leader[0][6] == pytest.approx(0.2) and leader[0][7] is None  # 6개월은 데이터 부족

    rows = list(st.trend_rows(trend))
    assert len(rows[0]) == len(st.TABLES['mart_sector_trend'])
    assert rows[0][4] == pytest.approx(0.2) and rows[0][-3:] == ('시장과 비슷', '데이터 부족', '데이터 부족')
    assert all(len(r) == len(st.TABLES['stock_sectors']) for r in stock)
    assert all(len(r) == len(st.TABLES['mart_sector_leaders']) for r in leader)


class FakeCursor:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.log.append(('execute', sql, params))

    def executemany(self, sql, rows):
        self.log.append(('executemany', sql, rows))


class FakeConn:
    def __init__(self):
        self.log, self.committed = [], False

    def cursor(self):
        return FakeCursor(self.log)

    def commit(self):
        self.committed = True


def test_save_db_replaces_rows_of_base_date():
    conn = FakeConn()
    st.save_db(conn, '20260125', {'mart_sector_trend': iter([('row',)])})
    (kind1, delete, params), (kind2, insert, rows) = conn.log
    assert kind1 == 'execute' and delete.startswith('DELETE FROM mart_sector_trend') and params == (date(2026, 1, 25),)
    assert kind2 == 'executemany' and insert.count('%s') == len(st.TABLES['mart_sector_trend']) and rows == [('row',)]
    assert conn.committed
