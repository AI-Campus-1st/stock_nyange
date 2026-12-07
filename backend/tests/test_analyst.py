'''애널리스트 업계 분석 API 테스트'''

from datetime import date, datetime

from fastapi.testclient import TestClient

from app.analyst import KST, months_before, sector_opinions
from app.main import app
from app.models import RawAnalystOpinion

TODAY = date(2026, 12, 7)
_post_id = iter(range(1000, 2000))


def add(db, sector, opinion, day, broker='미래에셋증권', target_type='sector'):
    db.add(RawAnalystOpinion(broker=broker, post_id=str(next(_post_id)), published_at=day, title=f'{sector} ({opinion}/유지)',
                             target_type=target_type, stock_code='005930' if target_type == 'stock' else None,
                             sector=None if target_type == 'stock' else sector, opinion_raw=opinion, opinion=opinion))


def test_months_before_calendar_and_month_end():
    assert months_before(date(2026, 12, 7), 6) == date(2026, 6, 7)
    assert months_before(date(2026, 8, 31), 6) == date(2026, 2, 28)  # 2월 31일 없음 → 말일
    assert months_before(date(2028, 8, 31), 6) == date(2028, 2, 29)  # 윤년
    assert months_before(date(2026, 3, 15), 6) == date(2025, 9, 15)  # 해 넘김
    assert months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)  # 1개월 월말 보정
    assert months_before(date(2026, 1, 10), 1) == date(2025, 12, 10)


def test_display_period_includes_boundary_and_excludes_older(db_session):
    with db_session() as db:
        add(db, '반도체', '비중확대', date(2026, 11, 7))  # 경계일: 표시
        add(db, '은행', '중립', date(2026, 11, 6))  # 하루 전: 제외
        add(db, '방산', '비중확대', date(2026, 12, 8))  # 조회일 이후: 제외
        db.commit()
        result = sector_opinions(db, TODAY)
    assert [s.sector for s in result.sectors] == ['반도체']
    assert result.as_of == TODAY


def test_latest_opinion_per_broker_and_counts(db_session):
    with db_session() as db:
        add(db, '반도체', '중립', date(2026, 11, 10))
        add(db, '반도체', '비중확대', date(2026, 12, 1))  # 같은 증권사의 최신 의견만
        add(db, '반도체', '비중축소', date(2026, 11, 20), broker='다른증권')
        db.commit()
        sector = sector_opinions(db, TODAY).sectors[0]
    assert [(o.broker, o.opinion) for o in sector.opinions] == [('미래에셋증권', '비중확대'), ('다른증권', '비중축소')]
    assert sector.counts == {'비중확대': 1, '중립': 0, '비중축소': 1}


def test_overweight_first_then_latest(db_session):
    with db_session() as db:
        add(db, '은행', '중립', date(2026, 12, 5))
        add(db, '화장품', '비중확대', date(2026, 11, 24))
        add(db, '반도체', '비중확대', date(2026, 12, 2))
        add(db, '건설', '비중축소', date(2026, 12, 6))
        add(db, '삼성전자', '바이', date(2026, 12, 7), target_type='stock')  # 종목 의견은 응답하지 않음
        db.commit()
        result = sector_opinions(db, TODAY)
    assert [s.sector for s in result.sectors] == ['반도체', '화장품', '건설', '은행']


def test_api_response_and_empty_state(client, db_session):
    assert client.get('/api/analyst/sectors').json()['sectors'] == []
    with db_session() as db:
        add(db, '통신장비', '비중확대', datetime.now(KST).date())
        db.commit()
    body = client.get('/api/analyst/sectors').json()
    assert body['sectors'][0]['sector'] == '통신장비'
    assert body['sectors'][0]['opinions'][0]['broker'] == '미래에셋증권'
    assert set(body['sectors'][0]['counts']) == {'비중확대', '중립', '비중축소'}


def test_api_requires_login(client):
    assert TestClient(app).get('/api/analyst/sectors').status_code == 401
