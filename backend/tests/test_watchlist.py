'''종목 검색과 관심 종목 API 테스트'''

from datetime import date, timedelta

import pytest

from app.models import RawPrice, StockSector, UserLearning, UserWatchlist
from app.watchlist import WATCHLIST_LIMIT
from tests.conftest import user_id_of

BASE = date(2026, 12, 2)
DAYS = [BASE - timedelta(days=120 - i) for i in range(121)]
STOCKS = [('005930', '삼성전자', 'KOSPI', '반도체 및 디스플레이', 900), ('009150', '삼성전기', 'KOSPI', '반도체 및 디스플레이', 100),
          ('028260', '삼성물산', 'KOSPI', '건설', 300), ('035720', '카카오', 'KOSPI', '미디어 및 엔터테인먼트', 200),
          ('278470', '에이피알', 'KOSPI', '필수소비재', 150), ('000660', 'SK하이닉스', 'KOSPI', '반도체 및 디스플레이', 800)]


@pytest.fixture
def market(db_session):
    with db_session() as db:
        for code, name, mkt, sector, cap in STOCKS:
            db.add(StockSector(base_date=BASE, stock_code=code, stock_name=name, market=mkt, sector_name=sector, market_cap=cap))
            # 에이피알은 1개월 전부터만 시세 (데이터 부족)
            for day in DAYS[-21:] if code == '278470' else DAYS:
                db.add(RawPrice(stock_code=code, trade_date=day, source='krx', close=1000, market_cap=cap))
        # 지난 기준일에만 있던 종목 (최신 업종표에 없음)
        db.add(StockSector(base_date=BASE - timedelta(days=7), stock_code='999990', stock_name='옛종목', market='KOSDAQ',
                           sector_name='금융', market_cap=10))
        db.commit()


@pytest.fixture
def graduated(client, db_session):
    with db_session() as db:
        db.add(UserLearning(user_id=user_id_of(client, db_session), badges=[], completed_on=BASE))
        db.commit()
    return client


def test_search_by_name_and_code(client, market):
    names = [i['name'] for i in client.get('/api/stocks/search', params={'q': '삼성'}).json()['items']]
    assert names == ['삼성전자', '삼성물산', '삼성전기']  # 시가총액 큰 순
    assert client.get('/api/stocks/search', params={'q': 'sk'}).json()['items'][0]['code'] == '000660'  # 대소문자 무시
    assert [i['name'] for i in client.get('/api/stocks/search', params={'q': '0357'}).json()['items']] == ['카카오']
    assert client.get('/api/stocks/search', params={'q': '5930'}).json()['items'] == []  # 코드는 앞자리 일치만
    assert client.get('/api/stocks/search', params={'q': '00593'}).json()['items'] == [
        {'code': '005930', 'name': '삼성전자', 'market': 'KOSPI', 'sector': '반도체 및 디스플레이'}]
    assert client.get('/api/stocks/search', params={'q': '옛종목'}).json()['items'] == []  # 최신 업종표만
    assert client.get('/api/stocks/search', params={'q': '  '}).json()['items'] == []
    assert client.get('/api/stocks/search', params={'q': '%'}).json()['items'] == []  # LIKE 특수문자는 글자로


def test_search_limit(client, db_session):
    with db_session() as db:
        for i in range(15):
            db.add(StockSector(base_date=BASE, stock_code=f'1000{i:02d}', stock_name=f'테스트{i}', market='KOSDAQ',
                               sector_name='금융', market_cap=i))
        db.commit()
    assert len(client.get('/api/stocks/search', params={'q': '테스트'}).json()['items']) == 10


def test_add_list_delete(graduated, market):
    res = graduated.post('/api/me/watchlist', json={'stock_code': '005930'})
    assert res.status_code == 201
    added = res.json()
    assert added['name'] == '삼성전자' and added['data_status'] == 'ok' and added['sector'] == '반도체 및 디스플레이'
    assert graduated.post('/api/me/watchlist', json={'stock_code': '278470'}).json()['data_status'] == 'insufficient'

    body = graduated.get('/api/me/watchlist').json()
    assert body['limit'] == 30
    assert [(i['code'], i['data_status']) for i in body['items']] == [('005930', 'ok'), ('278470', 'insufficient')]

    assert graduated.delete('/api/me/watchlist/005930').status_code == 204
    assert graduated.delete('/api/me/watchlist/005930').status_code == 204  # 이미 없어도 같은 결과
    assert [i['code'] for i in graduated.get('/api/me/watchlist').json()['items']] == ['278470']


def test_add_errors(graduated, market, db_session):
    def code_of(stock_code):
        return graduated.post('/api/me/watchlist', json={'stock_code': stock_code}).json()['error']['code']

    assert code_of('999990') == 'STOCK_NOT_FOUND'  # 최신 업종표에 없음
    assert code_of('123456') == 'STOCK_NOT_FOUND'
    graduated.post('/api/me/watchlist', json={'stock_code': '005930'})
    assert code_of('005930') == 'ALREADY_IN_WATCHLIST'

    user_id = user_id_of(graduated, db_session)
    with db_session() as db:
        for i in range(WATCHLIST_LIMIT - 1):
            db.add(UserWatchlist(user_id=user_id, stock_code=f'2000{i:02d}', added_on=BASE))
        db.commit()
    assert code_of('000660') == 'WATCHLIST_FULL'


def test_delisted_stock_uses_last_sector_row(graduated, market, db_session):
    user_id = user_id_of(graduated, db_session)
    with db_session() as db:
        db.add(UserWatchlist(user_id=user_id, stock_code='999990', added_on=BASE))
        db.commit()
    item = graduated.get('/api/me/watchlist').json()['items'][0]
    assert (item['name'], item['data_status']) == ('옛종목', 'insufficient')


def test_watchlist_requires_graduation(client, market):
    assert client.get('/api/me/watchlist').status_code == 403
    assert client.post('/api/me/watchlist', json={'stock_code': '005930'}).status_code == 403
    assert client.delete('/api/me/watchlist/005930').status_code == 403
    assert client.get('/api/stocks/search', params={'q': '삼성'}).status_code == 200  # 검색은 로그인 불필요


def test_concurrent_duplicate_add_is_409(graduated, market, monkeypatch):
    '''같은 종목 추가가 동시에 두 번 온 경우: 두 번째 요청은 중복 검사를 통과한 뒤 저장에서 막힘'''
    from sqlalchemy.orm import Session
    assert graduated.post('/api/me/watchlist', json={'stock_code': '005930'}).status_code == 201
    real_get = Session.get
    # 첫 요청이 저장하기 전에 검사한 것처럼 중복 검사만 "없음"으로 보이게 함
    monkeypatch.setattr(Session, 'get', lambda self, model, key, **kw: None if model is UserWatchlist else real_get(self, model, key, **kw))
    res = graduated.post('/api/me/watchlist', json={'stock_code': '005930'})
    assert res.status_code == 409 and res.json()['error']['code'] == 'ALREADY_IN_WATCHLIST'
    monkeypatch.undo()
    assert len(graduated.get('/api/me/watchlist').json()['items']) == 1
