'''도전 목록·세트 조회·답안 채점 테스트'''

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.chat import state
from app.models import (Glossary, LearnChallengeSet, LearnChapter, LearnLesson, LearnQuestion, UserChallengeAttempt,
                        UserLessonProgress)
from tests.conftest import user_id_of


@pytest.fixture
def seeded(client, db_session):
    '''1장·2장 레슨 1개씩, 1장 세트(문항 2개 + 검수 전 1개), 2장 세트, 1장 실데이터 vol_pick 문항 1개'''
    with db_session() as db:
        ids = {}
        for no in (1, 2):
            db.add(LearnChapter(chapter_no=no, title=f'{no}장', required_for_completion=True))
            lesson = LearnLesson(chapter_no=no, seq=1, title='레슨', drafted_by='t', reviewed=True)
            db.add(lesson)
            db.flush()
            ids[f'lesson{no}'] = lesson.lesson_id
            s = LearnChallengeSet(chapter_no=no, title=f'{no}장 세트', passage='줄1\n줄2', passage_format='list',
                                  source_type='press', source_url='https://example.com', publisher='금융위원회',
                                  published_at=date(2026, 12, 1), reviewed=True)
            db.add(s)
            db.flush()
            ids[f'set{no}'] = s.set_id
        db.add(Glossary(term='매수', category='주식·시장', explanation='사는 것'))
        for seq, reviewed in ((1, True), (2, True), (3, False)):
            q = LearnQuestion(purpose='challenge', chapter_no=1, set_id=ids['set1'], set_seq=seq, stage='이해',
                              prereq_terms=['매수', '없는말'], qtype='passage', prompt=f'문항{seq}',
                              choices=['a', 'b', 'c', 'd'], answer='2', explanation='해설',
                              evidence={'passage_quote': '줄1'}, reviewed=reviewed)
            db.add(q)
            db.flush()
            ids[f'q{seq}'] = q.question_id
        db.add(LearnQuestion(purpose='challenge', chapter_no=2, set_id=ids['set2'], set_seq=1, qtype='passage',
                             prompt='2장 문항', choices=['a', 'b'], answer='1', explanation='해설', reviewed=True))
        db.add(LearnQuestion(purpose='challenge', chapter_no=1, qtype='vol_pick', prompt='실데이터',
                             choices=['a', 'b'], answer='1', explanation='해설', reviewed=True))
        db.commit()
    ids['user'] = user_id_of(client, db_session)
    return ids


def finish_chapter(db_session, ids, no):
    with db_session() as db:
        db.add(UserLessonProgress(user_id=ids['user'], lesson_id=ids[f'lesson{no}'], session_kind='today',
                                  learned_on=date(2026, 12, 9), question_ids=[],
                                  completed_at=datetime(2026, 12, 9, tzinfo=timezone.utc)))
        db.commit()


def locked(db_session, user_id):
    with db_session() as db:
        return state.quiz_locked(state.load_session(db, None, user_id))


def test_locked_before_chapter_done(client, seeded):
    chapters = client.get('/api/challenge/types').json()['chapters']
    assert [c['open'] for c in chapters] == [False, False]
    r = client.get(f"/api/challenge/sets/{seeded['set1']}")
    assert r.status_code == 403 and r.json()['error']['code'] == 'LESSON_LOCKED'
    r = client.post('/api/challenge/answers', json={'question_id': seeded['q1'], 'answer': '2'})
    assert r.status_code == 403


def test_types_list(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    ch1, ch2 = client.get('/api/challenge/types').json()['chapters']
    assert ch1['open'] and not ch2['open']
    assert ch1['sets'] == [{'set_id': seeded['set1'], 'title': '1장 세트', 'question_count': 2,
                            'solved': 0, 'correct_rate': None}]  # 검수 전 문항은 세지 않음
    status = {t['qtype']: (t['data_status'], t['question_count']) for t in ch1['types']}
    assert status == {'vol_pick': ('ok', 1), 'mdd_range': ('not_available', 0), 'mcap_order': ('not_available', 0)}
    assert ch2['types'] == []


def test_set_hides_answer_and_locks_chat(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    body = client.get(f"/api/challenge/sets/{seeded['set1']}").json()
    assert body['source'] == {'type': 'press', 'title': None, 'publisher': '금융위원회',
                              'published_at': '2026-12-01', 'url': 'https://example.com'}
    assert [q['seq'] for q in body['questions']] == [1, 2]  # 검수 전 문항 제외
    q = body['questions'][0]
    assert 'answer' not in q and 'explanation' not in q
    assert q['prereq'] == [{'term': '매수', 'category': '주식·시장'}, {'term': '없는말', 'category': None}]
    assert locked(db_session, seeded['user'])


def test_answer_records_and_unlocks_on_last(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    client.get(f"/api/challenge/sets/{seeded['set1']}")
    r = client.post('/api/challenge/answers', json={'question_id': seeded['q1'], 'answer': '1'}).json()
    assert r == {'question_id': seeded['q1'], 'result': 'wrong', 'answer': '2', 'explanation': '해설',
                 'evidence': {'passage_quote': '줄1'}}
    assert locked(db_session, seeded['user'])  # 마지막 문항 전에는 잠금 유지
    r = client.post('/api/challenge/answers', json={'question_id': seeded['q2'], 'answer': '2'}).json()
    assert r['result'] == 'correct'
    assert not locked(db_session, seeded['user'])
    with db_session() as db:
        assert len(db.scalars(select(UserChallengeAttempt)).all()) == 2


def test_stats_use_last_answer(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    for answer in ('1', '2'):  # q1을 틀린 뒤 다시 맞힘
        client.post('/api/challenge/answers', json={'question_id': seeded['q1'], 'answer': answer})
    client.post('/api/challenge/answers', json={'question_id': seeded['q2'], 'answer': '1'})
    s = client.get('/api/challenge/types').json()['chapters'][0]['sets'][0]
    assert (s['solved'], s['correct_rate']) == (2, 50)


def test_answer_errors(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    post = lambda qid, a: client.post('/api/challenge/answers', json={'question_id': qid, 'answer': a})
    assert post(seeded['q3'], '2').status_code == 404  # 검수 전
    assert post(999999, '2').status_code == 404
    assert post(seeded['q1'], '5').json()['error']['code'] == 'INVALID_ANSWER'
    assert client.get('/api/challenge/sets/999999').status_code == 404
