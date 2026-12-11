'''도전 목록·세트 조회·답안 채점 테스트'''

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.chat import state
from app.models import (Glossary, LearnChallengeSet, LearnChapter, LearnLesson, LearnQuestion, RawPrice, StockSector,
                        UserChallengeAttempt, UserLearning, UserLessonProgress, UserWatchlist)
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


# ---------- 실데이터 문항·맞춤 문제 ----------

def seed_prices(db, codes, closes):
    '''종목마다 2026-12-01부터 같은 종가 목록. 업종 대응표에 종목명 등록'''
    for code in codes:
        db.add(StockSector(base_date=date(2026, 12, 1), stock_code=code, stock_name=f'종목{code}', market='KOSPI',
                           sector_name='업종'))
        for i, close in enumerate(closes[code]):
            db.add(RawPrice(stock_code=code, trade_date=date(2026, 12, 1 + i), source='krx', close=close))


def test_realdata_question(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    with db_session() as db:
        seed_prices(db, ['000001', '000002'], {'000001': [100, 110, 120], '000002': [200, 180, 190]})
        q = LearnQuestion(purpose='challenge', chapter_no=1, qtype='mdd_range', prompt='구간은?',
                          choices=['a', 'b', 'c', 'd'], answer='3', explanation='해설', reviewed=True,
                          case_key='mdd:000001', materials={'chart': 'line', 'period_days': 2, 'base_date': '2026-12-03',
                                                            'stocks': ['000001', '000002'],
                                                            'table': {'columns': ['구간'], 'rows': [['x']]}})
        db.add(q)
        db.commit()
        qid = q.question_id
    body = client.get('/api/challenge/questions', params={'type': 'mdd_range'}).json()
    assert body['question_id'] == qid and 'answer' not in body and body['type_name'] == '최대낙폭 구간'
    assert body['table'] == {'columns': ['구간'], 'rows': [['x']]}
    chart = body['chart']
    assert chart['unit'] == 'pct' and [s['name'] for s in chart['series']] == ['종목000001', '종목000002']
    assert chart['points'] == [{'date': '2026-12-02', '000001': 0.0, '000002': 0.0},  # 기간 2거래일, 첫날 0%
                               {'date': '2026-12-03', '000001': 9.09, '000002': 5.56}]
    assert locked(db_session, seeded['user'])
    assert client.post('/api/challenge/answers', json={'question_id': qid, 'answer': '3'}).json()['result'] == 'correct'
    assert not locked(db_session, seeded['user'])
    r = client.get('/api/challenge/questions', params={'type': 'mdd_range'})  # 30일 안에 푼 문항은 다시 내지 않음
    assert r.status_code == 404 and r.json()['error']['code'] == 'QUESTION_NOT_FOUND'


def test_realdata_question_order_and_errors(client, db_session, seeded):
    get = lambda t: client.get('/api/challenge/questions', params={'type': t})
    assert get('vol_pick').status_code == 403  # 1장 완료 전
    finish_chapter(db_session, seeded, 1)
    assert get('nope').json()['error']['code'] == 'TYPE_NOT_FOUND'
    assert get('jump_cause').status_code == 403  # 3장 유형
    with db_session() as db:
        for key in ('vol:a', 'vol:a', 'vol:b'):  # 앞의 두 문항은 같은 사례
            db.add(LearnQuestion(purpose='challenge', chapter_no=1, qtype='vol_pick', prompt='p', choices=['a', 'b'],
                                 answer='1', explanation='해설', reviewed=True, case_key=key))
        db.commit()
    keys = []
    for _ in range(3):  # 최신순: vol:b → vol:a(나중 문항) → 같은 사례 vol:a는 건너뛰고 시드 문항(사례 키 없음)
        q = get('vol_pick').json()
        assert q['chart'] is None and q['table'] is None
        with db_session() as db:
            keys.append(db.get(LearnQuestion, q['question_id']).case_key)
        client.post('/api/challenge/answers', json={'question_id': q['question_id'], 'answer': '1'})
    assert keys == ['vol:b', 'vol:a', None]
    assert get('vol_pick').status_code == 404  # 같은 사례 문항까지 빠져 남은 문항 없음


def graduate(db_session, user_id, codes):
    with db_session() as db:
        row = db.get(UserLearning, user_id) or UserLearning(user_id=user_id)
        row.completed_on = date(2026, 11, 1)
        db.add(row)
        for code in codes:
            db.add(UserWatchlist(user_id=user_id, stock_code=code, added_on=date(2026, 11, 1)))
        db.commit()


def add_custom(db, code, prompt, created_at=None, **kw):
    q = LearnQuestion(purpose='custom', chapter_no=1, qtype='mdd_range', prompt=prompt, choices=['a', 'b'],
                      answer='1', explanation='해설', stock_code=code, **kw)
    if created_at:
        q.created_at = created_at
    db.add(q)
    db.flush()
    return q.question_id


def test_custom_questions(client, db_session, seeded):
    user = seeded['user']
    assert client.get('/api/me/custom-questions').json()['error']['code'] == 'COURSE_NOT_COMPLETED'
    graduate(db_session, user, ['000001'])
    with db_session() as db:
        seed_prices(db, ['000001'], {'000001': [100, 110]})
        ok = {'errors': [], 'warnings': ['정답 길이']}
        q1 = add_custom(db, '000001', '자동 검사 통과', auto_check=ok, case_key='mdd:000001:1',
                        materials={'chart': 'line', 'stock': '000001', 'mark_date': '2026-12-02'})
        q2 = add_custom(db, '000001', '검수 완료', reviewed=True)
        add_custom(db, '000001', '자동 검사 오류', auto_check={'errors': ['보기 중복']})
        add_custom(db, '000001', '검사 기록 없음')
        add_custom(db, '000002', '관심 종목 아님', reviewed=True)
        add_custom(db, '000001', '지난주 생성', reviewed=True, created_at=datetime(2026, 1, 5, tzinfo=timezone.utc))
        db.commit()
    body = client.get('/api/me/custom-questions').json()
    assert [q['prompt'] for q in body['questions']] == ['자동 검사 통과', '검수 완료']
    first = body['questions'][0]
    assert first['stock_name'] == '종목000001' and first['result'] is None and 'answer' not in first
    assert first['chart']['unit'] == 'won' and first['chart']['mark_date'] == '2026-12-02'
    assert first['chart']['points'] == [{'date': '2026-12-01', '000001': 100.0}, {'date': '2026-12-02', '000001': 110.0}]
    assert locked(db_session, user)

    post = lambda qid: client.post('/api/challenge/answers', json={'question_id': qid, 'answer': '2'})
    assert post(q1).json()['result'] == 'wrong'
    assert locked(db_session, user)  # 목록 마지막 문항 전에는 잠금 유지
    post(q2)
    assert not locked(db_session, user)
    assert [q['result'] for q in client.get('/api/me/custom-questions').json()['questions']] == ['wrong', 'wrong']


def test_custom_answer_requires_graduation(client, db_session, seeded):
    with db_session() as db:
        qid = add_custom(db, '000001', '검수 완료', reviewed=True)
        hidden = add_custom(db, '000001', '검사 기록 없음')
        db.commit()
    post = lambda q: client.post('/api/challenge/answers', json={'question_id': q, 'answer': '1'})
    assert post(qid).json()['error']['code'] == 'COURSE_NOT_COMPLETED'
    graduate(db_session, seeded['user'], [])
    assert post(qid).json()['result'] == 'correct'
    assert post(hidden).status_code == 404  # 출제 조건을 못 넘은 문항


def pause(db_session, *qids):
    with db_session() as db:  # 관리자 웹 [출제 중지]와 같은 변경
        for qid in qids:
            db.get(LearnQuestion, qid).paused = True
        db.commit()


def test_paused_custom_not_served(client, db_session, seeded):
    graduate(db_session, seeded['user'], ['000001'])
    with db_session() as db:
        auto = add_custom(db, '000001', '자동 검사 통과', auto_check={'errors': []})
        done = add_custom(db, '000001', '검수 완료', reviewed=True)
        add_custom(db, '000001', '남는 문항', reviewed=True)
        db.commit()
    pause(db_session, auto, done)
    body = client.get('/api/me/custom-questions').json()
    assert [q['prompt'] for q in body['questions']] == ['남는 문항']
    for qid in (auto, done):
        assert client.post('/api/challenge/answers', json={'question_id': qid, 'answer': '1'}).status_code == 404


def test_paused_challenge_not_served(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)
    pause(db_session, seeded['q2'])
    body = client.get(f'/api/challenge/sets/{seeded["set1"]}').json()
    assert [q['seq'] for q in body['questions']] == [1]
    assert client.post('/api/challenge/answers', json={'question_id': seeded['q2'], 'answer': '2'}).status_code == 404
    with db_session() as db:
        real = db.scalar(select(LearnQuestion.question_id).where(LearnQuestion.qtype == 'vol_pick'))
    pause(db_session, real)
    assert client.get('/api/challenge/questions', params={'type': 'vol_pick'}).status_code == 404
    types = {t['qtype']: t for c in client.get('/api/challenge/types').json()['chapters'] for t in c['types']}
    assert types['vol_pick']['data_status'] == 'not_available'
