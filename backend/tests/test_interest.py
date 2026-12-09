'''업종 관심도 API 테스트 (F-55)'''

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import interest
from app.interest import ANALYST_SECTOR_MAP, news_counts, sector_interest
from app.main import app
from app.models import RawAnalystOpinion, RawPrice, StockSector

TODAY = date(2026, 12, 9)
LATEST, MONTH_AGO, QUARTER_AGO = date(2026, 12, 2), date(2026, 10, 31), date(2026, 9, 1)


def seed(db):
    for code, name, sector in [('A1', '가전자', '소재'), ('A2', '나전자', '소재'), ('B1', '다화학', '기초 화학')]:
        db.add(StockSector(base_date=LATEST, stock_code=code, stock_name=name, market='KOSPI', sector_name=sector))
    caps = {LATEST: {'A1': 120, 'A2': 50, 'B1': 90}, MONTH_AGO: {'A1': 100, 'B1': 100}, QUARTER_AGO: {'A1': 80}}
    for day, rows in caps.items():
        for code, cap in rows.items():
            db.add(RawPrice(stock_code=code, trade_date=day, source='krx', close=1, market_cap=cap))
    for i, (kind, code, sector, day) in enumerate([
            ('stock', 'A1', None, date(2026, 12, 1)),        # 소재
            ('sector', None, '기초소재', date(2026, 11, 20)),  # 소재, 기초 화학
            ('sector', None, '글로벌 AI', date(2026, 11, 20)),  # 대응 없음
            ('stock', 'A2', None, date(2026, 10, 1))]):      # 기간 밖
        db.add(RawAnalystOpinion(broker='미래에셋증권', post_id=str(i), published_at=day, title='t', target_type=kind,
                                 stock_code=code, sector=sector, opinion_raw='매수', opinion='바이'))
    db.commit()


def test_sector_interest_metrics(db_session, monkeypatch):
    db = db_session()
    seed(db)
    monkeypatch.setattr(interest, 'news_orgs', lambda _: (date(2026, 10, 27), date(2026, 11, 27),
                                                          [['가전자', '나전자'], ['다화학', '정부'], ['가전자']]))
    out = sector_interest(db, TODAY)
    assert out.price_date == LATEST and out.news_to == date(2026, 11, 27) and out.analyst_from == date(2026, 11, 9)
    mat, chem = out.sectors  # 시가총액 큰 순
    assert (mat.sector, mat.stock_count, mat.market_cap) == ('소재', 2, 170)
    # 비교일에 시가총액이 있는 종목(A1)만 비교해 신규 종목(A2)이 변화율을 부풀리지 않음
    assert mat.cap_change == pytest.approx({'1m': 0.2, '3m': 0.5})
    assert chem.cap_change['1m'] == pytest.approx(-0.1) and chem.cap_change['3m'] is None
    assert (mat.news_count, chem.news_count) == (2, 1)        # 한 기사에 같은 업종 종목 2개여도 1건
    assert (mat.analyst_count, chem.analyst_count) == (2, 1)  # 종목 1 + 기초소재(소재·기초 화학), 기간 밖·해외 업종 제외


def test_news_counts_exact_name_only():
    stocks = {'A1': ('SK하이닉스', '반도체 및 디스플레이')}
    assert news_counts(stocks, [['하이닉스'], ['SK하이닉스']]) == {'반도체 및 디스플레이': 1}


def test_analyst_map_targets_are_krics_sectors():
    krics = {'에너지', '기초 화학', '유틸리티', '소재', '자본재', '배터리 및 전기 장비', '기업 서비스', '무역 및 물류 서비스',
             '복합 기업', '자동차 및 부품', '모빌리티 서비스', '금융', '부동산', '필수소비재', '자유소비재', '헬스케어 제품 및 서비스',
             '제약 및 바이오', 'IT 소프트웨어', 'IT 하드웨어', '반도체 및 디스플레이', 'IT 서비스', '통신 서비스', '미디어', '콘텐츠'}
    assert len(krics) == 24 and {s for targets in ANALYST_SECTOR_MAP.values() for s in targets} <= krics


def test_api_empty_state_and_login(client, monkeypatch):
    monkeypatch.setattr(interest, 'news_orgs', lambda _: (None, None, []))
    body = client.get('/api/community/interest').json()
    assert body['sectors'] == [] and body['price_date'] is None
    assert TestClient(app).get('/api/community/interest').status_code == 401
