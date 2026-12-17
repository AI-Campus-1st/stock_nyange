'''애널리스트 의견 API 테스트 (업계 분석·요약본, 관심 종목 5단계)'''

import importlib.util
import sys
import types
from datetime import date, datetime
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.analyst import KST, LEVELS, STOCK_LEVELS, months_before, sector_opinions, stock_opinions
from app.main import app
from app.models import MartAnalystSummary, RawAnalystOpinion, User, UserLearning, UserWatchlist
from tests.conftest import user_id_of

TODAY = date(2026, 12, 7)
_post_id = iter(range(1000, 2000))


def add(db, sector, opinion, day, broker='미래에셋증권', target_type='sector', raw=None):
    db.add(RawAnalystOpinion(broker=broker, post_id=str(next(_post_id)), published_at=day, title=f'{sector} ({opinion}/유지)',
                             target_type=target_type, stock_code='005930' if target_type == 'stock' else None,
                             sector=None if target_type == 'stock' else sector, opinion_raw=raw or opinion, opinion=opinion))


def add_stock(db, raw, day, broker='미래에셋증권'):
    opinion = {'매수': '바이', 'Strong Buy': '바이', '중립': '홀드', 'Reduce': '셀', '매도': '셀'}[raw]
    add(db, '삼성전자', opinion, day, broker=broker, target_type='stock', raw=raw)


def add_summary(db, day, text='요약', headline=None):
    db.add(MartAnalystSummary(summary_date=day, summary=text, headline=headline, sectors=['반도체'],
                              source_start=months_before(day, 1), llm_model='test', prompt_version='analyst-v1'))


def graduate(client, db_session):
    '''헤더 사용자(tester)를 수료 상태로 만듦'''
    user_id = user_id_of(client, db_session)
    with db_session() as db:
        db.add(UserLearning(user_id=user_id, badges=[], completed_on=date(2026, 12, 1)))
        db.commit()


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
    graduate(client, db_session)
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


def test_api_requires_community_access(client):
    res = client.get('/api/analyst/sectors')
    assert res.status_code == 403 and res.json()['error']['code'] == 'COMMUNITY_LOCKED'


def test_api_summary_headline(client, db_session):
    graduate(client, db_session)
    today = datetime.now(KST).date()
    with db_session() as db:
        add_summary(db, today, '전체 요약', headline='미래에셋증권은 반도체를 비중확대로 봤어요')
        db.commit()
    assert client.get('/api/analyst/sectors').json()['summary'] == {
        'text': '전체 요약', 'headline': '미래에셋증권은 반도체를 비중확대로 봤어요', 'generated_on': today.isoformat()}
    with db_session() as db:
        db.get(MartAnalystSummary, today).headline = None  # 한 줄 요약만 검사 실패한 날
        db.commit()
    assert client.get('/api/analyst/sectors').json()['summary']['headline'] is None


def test_summary_latest_within_period(db_session):
    with db_session() as db:
        add_summary(db, date(2026, 12, 5), '전날 요약')
        add_summary(db, date(2026, 12, 6), '최신 요약')
        add_summary(db, date(2026, 12, 8), '조회일 이후')
        db.commit()
        summary = sector_opinions(db, TODAY).summary
    assert (summary.text, summary.generated_on) == ('최신 요약', date(2026, 12, 6))


def test_summary_older_than_period_is_hidden(db_session):
    with db_session() as db:
        add_summary(db, date(2026, 11, 6))  # 1개월 경계일(11-07) 전
        db.commit()
        assert sector_opinions(db, TODAY).summary is None


def test_stock_opinions_week_latest_per_broker_and_levels(db_session):
    with db_session() as db:
        add_stock(db, '중립', date(2026, 12, 1))
        add_stock(db, 'Strong Buy', date(2026, 12, 5))  # 같은 증권사의 최신 의견만
        add_stock(db, 'Reduce', date(2026, 11, 30), broker='다른증권')  # 경계일(7일 전): 표시
        add_stock(db, '매도', date(2026, 11, 29), broker='세번째증권')  # 8일 전: 제외
        db.commit()
        result = stock_opinions(db, '005930', TODAY)
    assert [(o.broker, o.level) for o in result.opinions] == [('미래에셋증권', '매우긍정'), ('다른증권', '부정')]
    assert result.counts == {'매우부정': 0, '부정': 1, '중립': 0, '긍정': 0, '매우긍정': 1}
    assert result.latest_only is False


def test_stock_opinions_fallback_to_single_latest(db_session):
    with db_session() as db:
        add_stock(db, '매수', date(2026, 10, 1))
        add_stock(db, '매도', date(2026, 11, 2), broker='다른증권')
        db.commit()
        result = stock_opinions(db, '005930', TODAY)
        empty = stock_opinions(db, '000660', TODAY)
    assert [(o.broker, o.level) for o in result.opinions] == [('다른증권', '매우부정')]
    assert result.latest_only is True and sum(result.counts.values()) == 1
    assert empty.opinions == [] and empty.latest_only is False


def test_stock_api_only_for_watchlist(client, db_session):
    assert client.get('/api/analyst/stocks/005930').status_code == 404
    with db_session() as db:
        user_id = db.scalar(select(User.user_id).where(User.nickname == 'tester'))
        db.add(UserWatchlist(user_id=user_id, stock_code='005930', added_on=TODAY))
        add_stock(db, '매수', datetime.now(KST).date())
        db.commit()
    body = client.get('/api/analyst/stocks/005930').json()
    assert body['opinions'][0]['level'] == '긍정' and list(body['counts']) == LEVELS


def test_stock_levels_cover_collector_mapping(monkeypatch):
    '''5단계 매핑이 수집기의 종목 원문 표현을 모두 덮고, 바이/홀드/셀과 방향이 맞아야 함'''
    # 수집기는 requests를 함수 안에서만 쓰므로, 백엔드 환경에 없으면 이 테스트 동안만 빈 모듈로 대체해 상수만 읽음
    if importlib.util.find_spec('requests') is None:
        monkeypatch.setitem(sys.modules, 'requests', types.ModuleType('requests'))
    path = Path(__file__).resolve().parents[2] / 'pipeline' / 'collect' / 'mirae_analyst.py'
    spec = importlib.util.spec_from_file_location('mirae_analyst', path)
    mirae = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mirae)
    assert set(STOCK_LEVELS) == set(mirae.STOCK_OPINIONS)
    side = {'매우긍정': '바이', '긍정': '바이', '중립': '홀드', '부정': '셀', '매우부정': '셀'}
    assert all(side[STOCK_LEVELS[raw]] == opinion for raw, opinion in mirae.STOCK_OPINIONS.items())
