'''업종 대장주 비교 API 테스트'''

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import MartSectorTrend, RawCorpCode, RawFinancial, RawPrice, StockSector, UserLearning, UserWatchlist
from app.peers import change, label_of, weighted_change
from tests.conftest import user_id_of

BASE = date(2026, 12, 2)
DAYS = [BASE - timedelta(days=120 - i) for i in range(121)]  # 거래일 121개 (6개월 변화율 계산 가능)


def add_sector(db, code, name, cap, market='KOSPI', sector='화학'):
    db.add(StockSector(base_date=BASE, stock_code=code, stock_name=name, market=market, sector_name=sector, market_cap=cap))


def add_prices(db, code, start_cap, end_cap, skip_first=False):
    '''첫날 start_cap에서 마지막 날 end_cap까지 일정하게 변하는 시가총액'''
    for i, day in enumerate(DAYS):
        if skip_first and i < len(DAYS) - 21:  # 1개월 전부터만 시세 (신규 상장)
            continue
        cap = start_cap + (end_cap - start_cap) * i // (len(DAYS) - 1)
        db.add(RawPrice(stock_code=code, trade_date=day, source='krx', close=1000, market_cap=cap))


def add_financials(db, code, corp_code, year=2025):
    db.add(RawCorpCode(corp_code=corp_code, corp_name=code, stock_code=code))
    rows = [('CFS', 'BS', 'ifrs-full_Liabilities', '부채총계', 50, None), ('CFS', 'BS', 'ifrs-full_Equity', '자본총계', 200, None),
            ('CFS', 'IS', 'ifrs-full_Revenue', '매출액', 1100, 1000), ('CFS', 'IS', 'dart_OperatingIncomeLoss', '영업이익', 110, 90),
            ('OFS', 'BS', 'ifrs-full_Liabilities', '부채총계', 999, None)]  # 연결이 있으면 별도는 쓰지 않음
    for n, (fs, sj, aid, nm, cur, prev) in enumerate(rows, 1):
        db.add(RawFinancial(corp_code=corp_code, bsns_year=year, reprt_code='11011', fs_div=fs, sj_div=sj, row_no=n,
                            account_id=aid, account_nm=nm, thstrm_amount=Decimal(cur),
                            frmtrm_amount=None if prev is None else Decimal(prev), rcept_no='20260310000001'))


@pytest.fixture
def graduated(client, db_session):
    with db_session() as db:
        db.add(UserLearning(user_id=user_id_of(client, db_session), badges=[], completed_on=BASE))
        db.commit()
    return client


@pytest.fixture
def chem(db_session):
    '''KOSPI 화학 5종목: 대상 051900은 2위'''
    with db_session() as db:
        for code, name, cap in [('051910', 'LG화학', 500), ('051900', 'LG생활건강', 400), ('096770', 'SK이노베이션', 300),
                                ('278470', '에이피알', 200), ('011170', '롯데케미칼', 100)]:
            add_sector(db, code, name, cap)
        add_sector(db, '005930', '삼성전자', 9000, sector='반도체 및 디스플레이')  # 다른 업종은 섞이지 않음
        add_prices(db, '051900', 100, 120)
        add_prices(db, '051910', 100, 90)
        add_prices(db, '096770', 100, 90)
        add_prices(db, '278470', 100, 200, skip_first=True)
        add_financials(db, '051900', '00000001')
        db.add(RawPrice(stock_code='051905', trade_date=BASE, source='krx', close=1000))  # 우선주: 시세만 있고 업종 없음
        db.commit()


def test_helpers():
    assert change([100, 110], 1) == 10.0
    assert change([None, 110], 1) is None
    assert change([100], 1) is None  # 거래일 부족
    assert weighted_change([[100, 120], [300, 300], [None, 50]], 1) == (5.0, 2)  # (120+300)/(100+300), 시작일 없는 종목 제외
    assert [label_of(d) for d in (3.0, -3.0, 3.1, -3.1, None)] == ['similar', 'similar', 'stronger', 'weaker', None]


def test_peers_excludes_self_and_compares(graduated, chem):
    body = graduated.get('/api/stocks/051900/peers').json()
    assert body['stock'] == {'code': '051900', 'name': 'LG생활건강', 'market': 'KOSPI', 'sector': '화학'}
    assert body['base_date'] == '2026-12-02'
    assert (body['sector_size'], body['rank'], body['few_peers']) == (5, 2, False)
    # 자신(2위)을 빼고 다음 순위로 채운 3종목
    assert [l['code'] for l in body['leaders']] == ['051910', '096770', '278470']

    six = body['comparison']['6m']
    assert six['stock_return'] == 20.0
    assert six['leaders_used'] == 2  # 278470은 6개월 전 시세가 없어 제외
    assert six['leader_return'] == -10.0 and six['diff'] == 30.0 and six['label'] == 'stronger'
    assert body['comparison']['1m']['leaders_used'] == 3

    stock_row = body['rows'][0]
    assert stock_row['role'] == 'stock' and stock_row['is_financial'] is False
    assert (stock_row['financial_year'], stock_row['debt_ratio'], stock_row['op_margin'], stock_row['revenue_growth']) == (2025, 25.0, 10.0, 10.0)
    assert body['rows'][1]['debt_ratio'] is None  # 재무제표 없는 대장주

    chart = body['chart']['6m']
    assert len(chart['dates']) == 121 and chart['dates'][-1] == '2026-12-02'
    assert chart['series'][0]['values'][0] == 0 and chart['series'][0]['values'][-1] == 20.0
    assert chart['series'][3]['values'][0] is None  # 시세 없는 날
    assert len(body['chart']['1m']['dates']) == 21


def test_few_peers_and_financial_sector(graduated, db_session):
    with db_session() as db:
        add_sector(db, '105560', 'KB금융', 300, sector='금융')
        add_sector(db, '055550', '신한지주', 200, sector='금융')
        db.commit()
    body = graduated.get('/api/stocks/105560/peers').json()
    assert (body['sector_size'], body['rank'], body['few_peers']) == (2, 1, True)
    assert [l['code'] for l in body['leaders']] == ['055550']
    assert all(r['is_financial'] for r in body['rows'])
    assert body['comparison']['1m']['label'] is None  # 시세 없음


def test_not_found(graduated, chem):
    assert graduated.get('/api/stocks/051905/peers').json()['error']['code'] == 'SECTOR_NOT_FOUND'
    assert graduated.get('/api/stocks/999990/peers').json()['error']['code'] == 'STOCK_NOT_FOUND'
    assert graduated.get('/api/stocks/abc/peers').status_code == 404


def test_requires_graduation(client, chem):
    res = client.get('/api/stocks/051900/peers')
    assert res.status_code == 403 and res.json()['error']['code'] == 'COURSE_NOT_COMPLETED'


def test_sector_trends_for_watchlist(graduated, chem, db_session):
    user_id = user_id_of(graduated, db_session)
    with db_session() as db:
        db.add(MartSectorTrend(base_date=BASE, market='KOSPI', sector_name='화학', sector_size=5,
                               leader_return_1m=0.128, market_return_1m=0.034, excess_return_1m=0.094, trend_1m='시장보다 강함',
                               trend_3m='시장과 비슷', trend_6m='데이터 부족'))
        db.add(StockSector(base_date=BASE - timedelta(days=7), stock_code='999990', stock_name='옛종목', market='KOSPI',
                           sector_name='화학', market_cap=1))  # 최신 업종표에서 빠진 종목
        for code in ('051900', '005930', '999990'):
            db.add(UserWatchlist(user_id=user_id, stock_code=code, added_on=BASE))
        db.commit()
    body = graduated.get('/api/me/watchlist/sector-trends').json()
    assert body['base_date'] == '2026-12-02' and body['limit'] == 30
    items = {i['code']: i for i in body['items']}
    assert list(items) == ['005930', '051900', '999990']  # 관심 종목 목록과 같은 순서(등록일, 코드)

    chem_item = items['051900']
    assert chem_item['sector_trend']['1m'] == {'leader_return': 12.8, 'market_return': 3.4, 'excess_return': 9.4,
                                               'trend': '시장보다 강함'}  # 비율 → %
    assert chem_item['sector_trend']['6m']['leader_return'] is None
    # 대장주 비교 API와 같은 계산
    assert chem_item['comparison'] == graduated.get('/api/stocks/051900/peers').json()['comparison']

    assert items['005930']['sector_trend'] is None  # 업종 트렌드 없는 업종
    assert items['005930']['comparison']['1m']['leaders_used'] == 0  # 같은 업종 다른 종목 없음
    assert items['999990']['comparison'] is None and items['999990']['data_status'] == 'insufficient'


def test_sector_trends_empty(graduated):
    assert graduated.get('/api/me/watchlist/sector-trends').json()['items'] == []


def test_sector_trends_requires_graduation(client):
    assert client.get('/api/me/watchlist/sector-trends').status_code == 403
