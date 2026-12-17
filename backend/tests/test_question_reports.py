'''문항 이의 신고 API 테스트'''

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import LearnQuestion, QuestionReport
from tests.conftest import user_id_of

URL = '/api/questions/{}/report'


def add_question(db_session, question_id=1):
    with db_session() as db:
        db.add(LearnQuestion(question_id=question_id, purpose='word', chapter_no=1, qtype='meaning', prompt='지문',
                             answer='1', explanation='해설'))
        db.commit()


def test_report_saved(client, db_session):
    add_question(db_session)
    res = client.post(URL.format(1), json={'reason': 'wrong_answer', 'comment': '  정답이 2번 같아요  '})
    assert res.status_code == 201 and res.json()['report_id'] > 0
    with db_session() as db:
        row = db.scalar(select(QuestionReport))
        assert (row.question_id, row.user_id, row.reason, row.comment, row.status) == (
            1, user_id_of(client, db_session), 'wrong_answer', '정답이 2번 같아요', 'new')  # 앞뒤 공백 제거


def test_comment_optional_and_blank_stored_as_null(client, db_session):
    add_question(db_session)
    add_question(db_session, 2)
    assert client.post(URL.format(1), json={'reason': 'other'}).status_code == 201
    assert client.post(URL.format(2), json={'reason': 'other', 'comment': '   '}).status_code == 201
    with db_session() as db:
        assert db.scalars(select(QuestionReport.comment)).all() == [None, None]


def test_already_reported(client, db_session):
    add_question(db_session)
    client.post(URL.format(1), json={'reason': 'ambiguous_choices'})
    res = client.post(URL.format(1), json={'reason': 'other'})
    assert res.status_code == 409 and res.json()['error']['code'] == 'ALREADY_REPORTED'


def test_concurrent_duplicate_returns_409(client, db_session, monkeypatch):
    '''먼저 확인할 때는 신고가 없었지만 저장 직전에 같은 신고가 들어온 경우 (UNIQUE 제약)'''
    add_question(db_session)
    with db_session() as db:
        db.add(QuestionReport(question_id=1, user_id=user_id_of(client, db_session), reason='other'))
        db.commit()
    real_scalar = Session.scalar
    monkeypatch.setattr(Session, 'scalar', lambda self, stmt, *a, **k:
                        None if 'question_reports' in str(stmt) else real_scalar(self, stmt, *a, **k))
    res = client.post(URL.format(1), json={'reason': 'other'})
    assert res.status_code == 409 and res.json()['error']['code'] == 'ALREADY_REPORTED'


def test_other_user_can_report_same_question(client, db_session):
    add_question(db_session)
    client.post(URL.format(1), json={'reason': 'other'})
    other = TestClient(app, headers={'X-Dev-User': 'tester2'})
    assert other.post(URL.format(1), json={'reason': 'other'}).status_code == 201


def test_invalid_input(client, db_session):
    add_question(db_session)
    assert client.post(URL.format(1), json={'reason': '정답이 틀렸어요'}).status_code == 422  # 코드만 허용
    assert client.post(URL.format(1), json={'reason': 'other', 'comment': '가' * 201}).status_code == 422
    assert client.post(URL.format('abc'), json={'reason': 'other'}).status_code == 422


def test_question_not_found(client):
    res = client.post(URL.format(999), json={'reason': 'other'})
    assert res.status_code == 404 and res.json()['error']['code'] == 'QUESTION_NOT_FOUND'


def test_requires_login():
    assert TestClient(app).post(URL.format(1), json={'reason': 'other'}).status_code == 401
