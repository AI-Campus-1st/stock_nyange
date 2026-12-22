'''오늘의 뉴스 카드·오늘의 문제·업종 선택·업종 신호 테스트 (F-57, F-58)'''

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text

from app.chat.service import record_chat_signals
from app.learn import today_kst
from app.models import (CoinLedger, LearnQuestion, NewsBrief, NewsBriefQuestion, RawCorpCode, StockSector,
                        UserLearning, UserNewsAnswer, UserSectorSignal)
from app.sectors import add_signals, personal_sector
from tests.conftest import user_id_of
from tests.test_accounts import signup, web  # noqa: F401 (web은 픽스처)

TODAY = today_kst()


def question(key, term, answer='1'):
    return LearnQuestion(purpose='news', chapter_no=1, term=term, term_category='주식·시장', level='하수', stage='인식',
                         qtype='meaning', prompt=f'{term} 지문', materials={'sentence': f'{term} 지문'},
                         choices=['가', '나', '다', '라'], answer=answer, explanation=f'{term} 해설')


@pytest.fixture
def news(db_session):
    '''일반 시황 카드(오늘, 문항 3개)와 반도체 업종 카드(오늘, 문항 1개), 어제 카드, 업종표'''
    with db_session() as db:
        for code, name, sector in [('005930', '삼성전자', '반도체'), ('105560', 'KB금융', '은행'),
                                   ('000660', 'SK하이닉스', '반도체')]:
            db.add(StockSector(base_date=date(2026, 12, 17), stock_code=code, stock_name=name, market='KOSPI',
                               sector_name=sector))
        db.add(StockSector(base_date=date(2026, 12, 1), stock_code='999999', stock_name='옛종목', market='KOSPI',
                           sector_name='옛업종'))  # 최신 기준일이 아니라 목록에서 빠짐
        cards = {}
        for kind, sector, day, terms in [('market', None, TODAY - timedelta(days=1), ['어제']),
                                         ('market', None, TODAY, ['코스피', '나스닥', '금리']),
                                         ('sector', '반도체', TODAY, ['메모리']),
                                         ('market', None, TODAY + timedelta(days=1), ['내일'])]:
            brief = NewsBrief(brief_date=day, kind=kind, sector_name=sector, headline=f'{sector or "시황"} {day}',
                              summary='첫 줄\n둘째 줄', body='심화 내용', sources=[{'url': 'https://a.kr/1'}],
                              llm_model='gpt-test', prompt_version='news-v2')
            db.add(brief)
            db.flush()
            ids = []
            for seq, term in enumerate(terms, start=1):
                q = question(f'N-{brief.brief_id}-{seq}', term)
                db.add(q)
                db.flush()
                db.add(NewsBriefQuestion(brief_id=brief.brief_id, seq=seq, question_id=q.question_id))
                ids.append(q.question_id)
            cards[(kind, day)] = (brief.brief_id, ids)
        db.commit()
    return {'market': cards[('market', TODAY)], 'sector': cards[('sector', TODAY)]}


def answer(c, question_id, value='1'):
    return c.post('/api/news/answers', json={'question_id': question_id, 'answer': value})


def test_today_shows_latest_market_card_up_to_today(web, news):
    body = web.get('/api/news/today').json()
    market = body['market']
    assert market['brief_id'] == news['market'][0] and market['brief_date'] == TODAY.isoformat()
    assert market['summary'] == ['첫 줄', '둘째 줄'] and market['question_count'] == 3 and market['answered_count'] == 0
    assert body['sector'] is None  # 비로그인은 업종 카드 없음


def test_detail_hides_answers_until_answered(web, news):
    brief_id, ids = news['market']
    detail = web.get(f'/api/news/{brief_id}').json()
    assert [q['question_id'] for q in detail['questions']] == ids
    assert detail['body'] == '심화 내용' and detail['sources'] == [{'url': 'https://a.kr/1'}]
    assert all(q['answer'] is None and q['explanation'] is None and q['result'] is None for q in detail['questions'])
    assert web.get('/api/news/999999').json()['error']['code'] == 'BRIEF_NOT_FOUND'


def test_guest_answers_kept_in_session_without_reward(web, news, db_session):
    brief_id, ids = news['market']
    first = answer(web, ids[0], '1').json()
    assert first == {'question_id': ids[0], 'result': 'correct', 'answer': '1', 'explanation': '코스피 해설', 'reward': None}
    assert answer(web, ids[0], '2').json()['result'] == 'wrong'  # 다시 제출하면 채점만
    detail = web.get(f'/api/news/{brief_id}').json()['questions'][0]
    assert detail['my_answer'] == '1' and detail['result'] == 'correct' and detail['explanation'] == '코스피 해설'
    assert web.get('/api/news/today').json()['market']['answered_count'] == 1
    with db_session() as db:
        assert db.scalar(select(func.count()).select_from(UserNewsAnswer)) == 0


def test_guest_cannot_open_sector_card(web, news):
    brief_id, ids = news['sector']
    assert web.get(f'/api/news/{brief_id}').status_code == 401
    assert answer(web, ids[0]).status_code == 401


def test_answer_errors(client, news, db_session):
    _, ids = news['market']
    assert answer(client, ids[0], '5').json()['error']['code'] == 'INVALID_ANSWER'
    assert answer(client, 999999).json()['error']['code'] == 'QUESTION_NOT_FOUND'
    with db_session() as db:
        db.get(LearnQuestion, ids[1]).paused = True
        db.commit()
    assert answer(client, ids[1]).json()['error']['code'] == 'QUESTION_NOT_FOUND'  # 출제 중지
    assert client.get('/api/news/today').json()['market']['question_count'] == 2


REWARD = {'xp': 10, 'coins': 10}


def test_member_reward_when_all_solved(client, news, db_session):
    _, ids = news['market']  # 업종을 고르지 않아 업종 카드가 없음: 시황 카드만 모두 풀면 보상
    uid = user_id_of(client, db_session)
    assert answer(client, ids[0], '2').json()['reward'] is None
    first = answer(client, ids[1], '1').json()
    assert first['result'] == 'correct' and first['reward'] is None  # 맞혀도 남은 문제가 있으면 보상 없음
    assert answer(client, ids[2], '1').json()['reward'] == REWARD  # 오답이 섞여 있어도 모두 풀면 같은 양
    assert answer(client, ids[0], '1').json() == {'question_id': ids[0], 'result': 'correct', 'answer': '1',
                                                  'explanation': '코스피 해설', 'reward': None}  # 다시 제출은 채점만
    with db_session() as db:
        rows = {a.question_id: a for a in db.scalars(select(UserNewsAnswer).where(UserNewsAnswer.user_id == uid))}
        assert [(rows[i].correct, rows[i].rewarded) for i in ids] == [(False, False), (True, False), (True, True)]
        assert rows[ids[0]].answer == '2'  # 첫 제출 유지
        ledger = db.scalars(select(CoinLedger).where(CoinLedger.user_id == uid, CoinLedger.reason == 'news_quiz')).all()
        assert [(c.amount, c.ref_key) for c in ledger] == [(10, f'news:{TODAY.isoformat()}')]
        assert db.get(UserLearning, uid).xp == 10
        # 첫 정답에서 첫 뉴스 문제 배지와 배지 코인 (오답만 낸 첫 제출에서는 없음)
        assert [b['code'] for b in db.get(UserLearning, uid).badges] == ['first_news']
        badge = db.scalars(select(CoinLedger).where(CoinLedger.user_id == uid, CoinLedger.reason == 'badge')).all()
        assert [(c.amount, c.ref_key) for c in badge] == [(20, f'badge:first_news:news:{ids[1]}')]
    assert client.get('/api/news/today').json()['market']['answered_count'] == 3


def pause(db_session, question_ids):
    with db_session() as db:
        for qid in question_ids:
            db.get(LearnQuestion, qid).paused = True
        db.commit()


def test_reward_needs_both_cards(client, news):
    client.put('/api/me/sector', json={'sector_name': '반도체'})
    _, ids = news['market']
    assert [answer(client, i).json()['reward'] for i in ids] == [None, None, None]  # 업종 카드 문제가 남음
    assert answer(client, news['sector'][1][0], '2').json()['reward'] == REWARD  # 마지막 답이 오답이어도 지급


def test_reward_when_sector_card_is_solved_first(client, news):
    client.put('/api/me/sector', json={'sector_name': '반도체'})
    _, ids = news['market']
    assert answer(client, news['sector'][1][0]).json()['reward'] is None
    assert [answer(client, i).json()['reward'] for i in ids] == [None, None, REWARD]


def test_card_without_questions_counts_as_solved(client, news, db_session):
    client.put('/api/me/sector', json={'sector_name': '반도체'})
    _, ids = news['market']
    pause(db_session, news['sector'][1])  # 업종 카드는 있지만 출제 중인 문항이 없음
    assert client.get('/api/news/today').json()['sector']['question_count'] == 0
    assert [answer(client, i).json()['reward'] for i in ids] == [None, None, REWARD]


def test_reward_when_market_card_has_no_questions(client, news, db_session):
    client.put('/api/me/sector', json={'sector_name': '반도체'})
    pause(db_session, news['market'][1])
    assert answer(client, news['sector'][1][0]).json()['reward'] == REWARD


def test_reward_only_once_for_the_same_cards(client, news, db_session):
    _, ids = news['market']
    assert [answer(client, i).json()['reward'] for i in ids] == [None, None, REWARD]
    client.put('/api/me/sector', json={'sector_name': '반도체'})  # 보상을 받은 뒤 업종 카드가 생긴 경우
    assert answer(client, news['sector'][1][0]).json()['reward'] is None
    with db_session() as db:
        assert db.scalar(select(func.count()).select_from(CoinLedger).where(CoinLedger.reason == 'news_quiz')) == 1
        assert db.get(UserLearning, user_id_of(client, db_session)).xp == 10


def test_old_card_gives_no_reward(client, news, db_session):
    with db_session() as db:
        old = db.scalar(select(LearnQuestion.question_id).where(LearnQuestion.term == '어제'))
    assert answer(client, old).json()['reward'] is None  # 홈 탭에 보이지 않는 지난 카드


def test_level_badge_when_last_answer_is_wrong(client, news, db_session):
    _, ids = news['market']
    uid = user_id_of(client, db_session)
    with db_session() as db:
        db.merge(UserLearning(user_id=uid, badges=[], xp=390, level=4))  # 보상 경험치 10으로 레벨 5
        db.commit()
    assert [answer(client, i, '2').json()['reward'] for i in ids] == [None, None, REWARD]
    with db_session() as db:
        row = db.get(UserLearning, uid)
        assert row.level == 5 and [b['code'] for b in row.badges] == ['level_5']


def test_sector_list_and_choice(client, news):
    assert client.get('/api/sectors').json() == ['반도체', '은행']
    assert client.get('/api/me/account').json()['sector_required'] is True
    assert client.get('/api/me/sector').json() == {'sector_name': None, 'personal_sector': None}
    assert client.put('/api/me/sector', json={'sector_name': '옛업종'}).json()['error']['code'] == 'SECTOR_NOT_FOUND'
    assert client.put('/api/me/sector', json={'sector_name': '은행'}).json() == {'sector_name': '은행',
                                                                                 'personal_sector': '은행'}
    assert client.get('/api/me/account').json()['sector_required'] is False
    assert client.get('/api/news/today').json()['sector'] is None  # 오늘 은행 카드 없음
    assert client.put('/api/me/sector', json={'sector_name': '반도체'}).json()['sector_name'] == '반도체'
    sector = client.get('/api/news/today').json()['sector']
    assert sector['kind'] == 'sector' and sector['sector_name'] == '반도체' and sector['brief_id'] == news['sector'][0]


def test_personal_sector_follows_recent_signals(client, news, db_session):
    uid = user_id_of(client, db_session)
    client.put('/api/me/sector', json={'sector_name': '은행'})
    now = datetime.now(timezone.utc)
    with db_session() as db:
        db.add_all([UserSectorSignal(user_id=uid, sector_name='반도체', source='chat', ref_key='old1',
                                     created_at=now - timedelta(days=31)),  # 30일 지난 신호는 세지 않음
                    UserSectorSignal(user_id=uid, sector_name='반도체', source='chat', ref_key='old2',
                                     created_at=now - timedelta(days=31))])
        db.commit()
        assert personal_sector(db, uid, TODAY) == '은행'  # 최근 신호가 없으면 선택 업종
        assert add_signals(db, uid, 'community', 'post:1', {'반도체'}) == 1
        assert add_signals(db, uid, 'community', 'post:1', {'반도체'}) == 0  # 같은 신호는 한 번만
        assert personal_sector(db, uid, TODAY) == '반도체'
        db.add(UserSectorSignal(user_id=uid, sector_name='은행', source='chat', ref_key='new',
                                created_at=datetime.now(timezone.utc) + timedelta(seconds=1)))
        db.commit()
        assert personal_sector(db, uid, TODAY) == '은행'  # 1건씩 같으면 마지막 신호가 최근인 업종
    assert client.get('/api/me/sector').json() == {'sector_name': '은행', 'personal_sector': '은행'}


def test_chat_signal_from_cited_document(client, news, db_session):
    uid = user_id_of(client, db_session)
    with db_session() as db:
        db.execute(text('CREATE TABLE public_docs (source_key TEXT, corp_code TEXT)'))
        db.execute(text("INSERT INTO public_docs VALUES ('20261218000001', '00126380'), ('lesson:1', NULL)"))
        db.add_all([RawCorpCode(corp_code='00126380', corp_name='삼성전자', stock_code='005930')])
        db.commit()
        record_chat_signals(db, uid, 'chat:2026-12-21T00:00:00', ['20261218000001', 'lesson:1'])
        rows = db.execute(select(UserSectorSignal.sector_name, UserSectorSignal.source, UserSectorSignal.ref_key)).all()
        assert rows == [('반도체', 'chat', 'chat:2026-12-21T00:00:00')]


def test_chat_signal_failure_is_swallowed(client, news, db_session):
    uid = user_id_of(client, db_session)
    with db_session() as db:  # public_docs 테이블이 없어 조회가 실패해도 예외 없이 넘어감
        record_chat_signals(db, uid, 'chat:x', ['20261218000001'])
        assert db.scalar(select(func.count()).select_from(UserSectorSignal)) == 0


def test_guest_answers_move_to_account_on_signup(web, news, db_session):
    _, ids = news['market']
    answer(web, ids[0], '1')
    answer(web, ids[1], '3')
    assert signup(web).status_code == 200
    with db_session() as db:
        rows = db.scalars(select(UserNewsAnswer).order_by(UserNewsAnswer.question_id)).all()
        assert [(a.question_id, a.answer, a.correct, a.rewarded) for a in rows] == [
            (ids[0], '1', True, False), (ids[1], '3', False, False)]
        assert db.scalar(select(func.count()).select_from(CoinLedger).where(CoinLedger.reason == 'news_quiz')) == 0
    me = web.get('/api/me/account').json()
    assert me['logged_in'] and me['sector_required'] is True
    assert web.get('/api/news/today').json()['market']['answered_count'] == 2
    # 옮길 때는 보상이 없지만 푼 문제로 세므로, 남은 문제를 풀면 보상 지급
    assert answer(web, ids[2], '1').json()['reward'] == REWARD
