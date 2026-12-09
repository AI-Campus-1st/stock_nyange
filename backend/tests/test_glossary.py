'''용어 사전 API 테스트'''

from app.models import Glossary


def add_term(db, term, category, explanation, **extra):
    db.add(Glossary(term=term, category=category, explanation=explanation, **extra))


def test_empty_glossary(client):
    assert client.get('/api/glossary').json() == {'items': []}


def test_lists_tooltip_fields_sorted(client, db_session):
    with db_session() as db:
        add_term(db, '환율', '금융·경제', '다른 나라 돈과 바꿀 때의 교환 비율', subcategory='환율·국제수지', english='Exchange Rate')
        add_term(db, '시가총액', '주식·시장', '주가 × 발행 주식 수', english='Market Capitalization', frequency=120,
                 card={'related': ['주가']}, source_hint='시황 뉴스')
        add_term(db, '상장', '주식·시장', '주식을 거래소에서 사고팔 수 있게 등록하는 것')
        add_term(db, '상장', '기업·공시', '회사 주식을 거래소에 올리는 절차')
        db.commit()
    items = client.get('/api/glossary').json()['items']
    # 용어·분류 순 정렬 (같은 용어는 분류 순)
    assert [(i['term'], i['category']) for i in items] == [
        ('상장', '기업·공시'), ('상장', '주식·시장'), ('시가총액', '주식·시장'), ('환율', '금융·경제')]
    # 툴팁에 필요한 열만 응답 (카드 예시·빈도·자료 힌트 제외)
    assert items[2] == {'term': '시가총액', 'category': '주식·시장', 'subcategory': None,
                        'english': 'Market Capitalization', 'explanation': '주가 × 발행 주식 수'}


def test_no_login_needed(client):
    # 헤더 없는 요청(체험 모드)도 조회 가능
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).get('/api/glossary').status_code == 200
