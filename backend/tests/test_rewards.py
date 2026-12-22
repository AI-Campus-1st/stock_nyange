'''레슨 완료·수료 판정, 수료 보상·모의 계좌 API 테스트'''

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app import learn, rewards
from app.learn import complete_lesson
from app.models import (CoinLedger, LearnChapter, LearnLesson, RawPrice, RewardStockOption, StockSector, UserLearning,
                        UserLessonProgress)
from app.rewards import GRANT_AMOUNT, claim, mock_account
from tests.conftest import user_id_of

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    '''API 경로의 오늘 날짜(today_kst)를 TODAY로 고정 (실행 날짜와 관계없이 같은 결과)

    - 테스트가 넣는 학습 기록 날짜(TODAY)와 API가 계산에 쓰는 날짜를 맞춤
    - rewards는 today_kst를 import해 쓰므로 두 모듈 모두 바꿈
    '''
    monkeypatch.setattr(learn, 'today_kst', lambda: TODAY)
    monkeypatch.setattr(rewards, 'today_kst', lambda: TODAY)


def seed_lessons(db, chapters=(1, 2, 3), per_chapter=2):
    for no in chapters:
        db.add(LearnChapter(chapter_no=no, title=f'{no}장', required_for_completion=True))
        for seq in range(1, per_chapter + 1):
            db.add(LearnLesson(chapter_no=no, seq=seq, title=f'{no}-{seq}', drafted_by='team', reviewed=True))
    db.commit()
    return db.scalars(select(LearnLesson.lesson_id).order_by(LearnLesson.chapter_no, LearnLesson.seq)).all()


def start(db, user_id, lesson_id, kind='today', day=TODAY):
    db.add(UserLessonProgress(user_id=user_id, lesson_id=lesson_id, session_kind=kind, learned_on=day, question_ids=[]))
    db.commit()


def graduate(db, user_id):
    db.add(UserLearning(user_id=user_id, badges=[], completed_on=TODAY))
    db.commit()


def add_price(db, code, day, close, source='krx'):
    db.add(RawPrice(stock_code=code, trade_date=day, source=source, close=close))


def seed_reward(db, code='005930', active=True):
    db.add(RewardStockOption(stock_code=code, selection_rule='KOSPI 전기·전자 시가총액 1위 (2026-12-04)', active=active))
    db.add(StockSector(base_date=date(2026, 12, 4), stock_code=code, stock_name='삼성전자', market='KOSPI',
                       sector_name='전기·전자'))
    db.commit()


# --- 레슨 완료·수료 -------------------------------------------------------


def test_complete_requires_start_and_existing_lesson(client, db_session):
    uid = user_id_of(client, db_session)
    with db_session() as db:
        lessons = seed_lessons(db)
    assert client.post('/api/learn/lessons/999/complete').json()['error']['code'] == 'LESSON_NOT_FOUND'
    res = client.post(f'/api/learn/lessons/{lessons[0]}/complete')
    assert res.status_code == 409 and res.json()['error']['code'] == 'LESSON_NOT_STARTED'
    with db_session() as db:
        start(db, uid, lessons[0])
    body = client.post(f'/api/learn/lessons/{lessons[0]}/complete').json()
    assert body['remaining_extra'] == 4 and not body['chapter_completed'] and not body['course_completed']


def test_chapter_unlock_coins_and_graduation(db_session):
    with db_session() as db:
        from app.models import User
        db.add(User(nickname='u1', password_hash='x'))
        db.commit()
        uid = db.scalar(select(User.user_id))
        lessons = seed_lessons(db)
        for n, lesson_id in enumerate(lessons):
            start(db, uid, lesson_id, kind='today' if n == 0 else 'extra')
            result = complete_lesson(db, uid, lesson_id, TODAY)
            # 1장만 마치면 새로 열리는 장이 없고, 1·2장을 모두 마치면 3장이 열림
            assert result.chapter_completed == (n % 2 == 1) and result.unlocked_chapter == (3 if n == 3 else None)
            # 장을 끝낸 레슨만 그 장의 해금 아이템 (1장 빨간 목도리, 2장 경제 신문, 3장 선글라스)
            expected = {1: ['neck_scarf'], 3: ['hand_newspaper'], 5: ['eye_sunglasses']}.get(n, [])
            assert [i.item_id for i in result.reward_items] == expected
            if n < len(lessons) - 1:
                assert not result.course_completed
        assert result.course_completed and result.completed_on == TODAY and result.unlocked_chapter is None
        assert result.remaining_extra == 0  # 추가 학습 5번째 → 0 (음수 아님)
        # 다시 완료해도 코인·수료일 그대로
        again = complete_lesson(db, uid, lessons[-1], date(2026, 12, 8))
        assert again.completed_on == TODAY and again.reward_items == []  # 해금 아이템도 1번만
        reasons = db.scalars(select(CoinLedger.reason).where(CoinLedger.user_id == uid)).all()
        assert reasons.count('lesson_complete') == 6 and reasons.count('chapter_complete') == 3
        assert reasons.count('course_complete') == 1  # 수료 코인은 수료일을 처음 기록할 때 1번
        assert reasons.count('streak_7') == 0  # 하루 학습이라 7일 연속 아님


def test_unreviewed_lessons_not_required(db_session):
    with db_session() as db:
        from app.models import User
        db.add(User(nickname='u1', password_hash='x'))
        db.commit()
        uid = db.scalar(select(User.user_id))
        lessons = seed_lessons(db, chapters=(1,), per_chapter=1)
        db.add(LearnLesson(chapter_no=1, seq=2, title='검수 전', drafted_by='team', reviewed=False))
        db.commit()
        start(db, uid, lessons[0])
        assert complete_lesson(db, uid, lessons[0], TODAY).course_completed


# --- 7일 연속 학습 코인 -----------------------------------------------------


def new_user(db):
    from app.models import User
    db.add(User(nickname='u1', password_hash='x'))
    db.commit()
    return db.scalar(select(User.user_id))


def past_done(db, user_id, day, kind='today'):
    '''지난 날짜의 완료 기록만 만듦 (진도에 들어가지 않는 검수 전 레슨 사용)'''
    past = LearnLesson(chapter_no=9, seq=day.toordinal(), title='과거', drafted_by='test', reviewed=False)
    db.add(past)
    db.flush()
    db.add(UserLessonProgress(user_id=user_id, lesson_id=past.lesson_id, session_kind=kind, learned_on=day,
                              question_ids=[], completed_at=datetime(day.year, day.month, day.day, tzinfo=timezone.utc)))
    db.commit()


def streak_refs(db, user_id):
    return sorted(db.scalars(select(CoinLedger.ref_key).where(CoinLedger.user_id == user_id,
                                                              CoinLedger.reason == 'streak_7')))


def complete_on(db, user_id, lesson_id, day, kind='today'):
    start(db, user_id, lesson_id, kind=kind, day=day)
    complete_lesson(db, user_id, lesson_id, day)


def test_streak_coin_every_seventh_day(db_session):
    '''추가 학습만 한 날도 연속 학습일. 7일째에 지급, 같은 레슨 다시 완료해도 중복 없음, 14일째에 다시 지급'''
    with db_session() as db:
        uid = new_user(db)
        lessons = seed_lessons(db, chapters=(1,), per_chapter=3)
        for i in range(6):
            past_done(db, uid, TODAY - timedelta(days=6 - i), kind='extra' if i == 2 else 'today')
        complete_on(db, uid, lessons[0], TODAY)
        assert streak_refs(db, uid) == [f'streak7:{TODAY}']
        complete_lesson(db, uid, lessons[0], TODAY)
        assert len(streak_refs(db, uid)) == 1

        for i in range(1, 7):
            past_done(db, uid, TODAY + timedelta(days=i))
        day14 = TODAY + timedelta(days=7)
        complete_on(db, uid, lessons[1], day14)
        assert streak_refs(db, uid) == [f'streak7:{TODAY}', f'streak7:{day14}']


def test_streak_coin_resets_after_gap_and_fills_gap(db_session):
    '''하루 빠지면 다시 셈. 빠진 날을 나중에 채워 이어지면 뒤쪽 7의 배수 날짜에 지급'''
    with db_session() as db:
        uid = new_user(db)
        lessons = seed_lessons(db, chapters=(1,), per_chapter=2)
        first = TODAY - timedelta(days=7)
        for i in range(8):
            if i != 3:  # 4번째 날 빠짐: 3일 + 4일
                past_done(db, uid, first + timedelta(days=i))
        complete_on(db, uid, lessons[0], TODAY)  # 빠진 날 뒤 5번째 날
        assert streak_refs(db, uid) == []
        complete_on(db, uid, lessons[1], first + timedelta(days=3))  # 빠진 날을 채움 → 9일 연속
        assert streak_refs(db, uid) == [f'streak7:{first + timedelta(days=6)}']


# --- 레슨 완료 응답의 코인 내역 ---------------------------------------------


def coin_rows(result):
    return [(c.reason, c.amount, c.count) for c in result.coins]


def test_complete_response_coins_per_lesson(db_session):
    '''레슨마다 그 레슨으로 받은 코인만. 마지막 레슨은 챕터·수료·배지 포함, 다시 요청해도 같은 내역

    - 첫 레슨: 첫 레슨 배지 20
    - 마지막 레슨: 1장 완료 배지 50 + 수료 배지 100 (배지 2개, 챕터 완료·수료 코인과 별도)
    '''
    with db_session() as db:
        uid = new_user(db)
        lessons = seed_lessons(db, chapters=(1,), per_chapter=2)
        start(db, uid, lessons[0])
        first = complete_lesson(db, uid, lessons[0], TODAY)
        assert coin_rows(first) == [('lesson_complete', 10, 1), ('badge', 20, 1)]
        start(db, uid, lessons[1], kind='extra')
        last = complete_lesson(db, uid, lessons[1], TODAY)
        assert coin_rows(last) == [('lesson_complete', 10, 1), ('chapter_complete', 100, 1),
                                   ('course_complete', 300, 1), ('badge', 150, 2)]
        assert coin_rows(complete_lesson(db, uid, lessons[0], TODAY)) == coin_rows(first)
        assert coin_rows(complete_lesson(db, uid, lessons[1], TODAY)) == coin_rows(last)


def test_complete_response_streak_coin(db_session):
    with db_session() as db:
        uid = new_user(db)
        lessons = seed_lessons(db, chapters=(1,), per_chapter=2)
        for i in range(6):
            past_done(db, uid, TODAY - timedelta(days=6 - i))
        complete_on(db, uid, lessons[0], TODAY)
        assert coin_rows(complete_lesson(db, uid, lessons[0], TODAY)) == [('lesson_complete', 10, 1),
                                                                           ('streak_7', 50, 1), ('badge', 20, 1)]


# --- 수료 보상·모의 계좌 ---------------------------------------------------


def test_reward_apis_require_graduation(client, db_session):
    user_id_of(client, db_session)
    for method, path in [('get', '/api/rewards/options'), ('get', '/api/me/mock-account')]:
        res = getattr(client, method)(path)
        assert res.status_code == 403 and res.json()['error']['code'] == 'COURSE_NOT_COMPLETED'
    assert client.post('/api/rewards/claim', json={'stock_code': '005930'}).status_code == 403


def test_options_claim_and_mock_account(client, db_session):
    uid = user_id_of(client, db_session)
    with db_session() as db:
        graduate(db, uid)
        seed_reward(db)
        seed_reward(db, code='000660', active=False)
        add_price(db, '005930', date(2026, 12, 4), 70000)
        add_price(db, '005930', date(2026, 12, 4), 99999, source='pykrx')  # 다른 출처는 쓰지 않음
        db.commit()
    options = client.get('/api/rewards/options').json()
    assert options['grant_amount'] == GRANT_AMOUNT
    assert [o['stock_code'] for o in options['options']] == ['005930']
    assert options['options'][0]['stock_name'] == '삼성전자'

    assert client.get('/api/me/mock-account').json()['error']['code'] == 'REWARD_NOT_CLAIMED'
    assert client.post('/api/rewards/claim', json={'stock_code': '000660'}).json()['error']['code'] == 'STOCK_NOT_FOUND'
    account = client.post('/api/rewards/claim', json={'stock_code': '005930'}).json()
    assert account['grant_price'] == 70000 and account['shares'] == 14.285714  # 1,000,000 / 70,000, 6자리 버림
    res = client.post('/api/rewards/claim', json={'stock_code': '005930'})
    assert res.status_code == 409 and res.json()['error']['code'] == 'REWARD_ALREADY_CLAIMED'


def test_mock_account_valuation(db_session):
    with db_session() as db:
        from app.models import User
        db.add(User(nickname='u1', password_hash='x'))
        db.commit()
        uid = db.scalar(select(User.user_id))
        seed_reward(db)
        add_price(db, '005930', date(2026, 12, 4), 70000)  # 금요일 종가로 일요일(12-06) 지급
        db.commit()
        claim(db, uid, '005930', date(2026, 12, 6))
        add_price(db, '005930', date(2026, 12, 7), 77000)
        add_price(db, '005930', date(2026, 12, 8), 80000)  # 조회일 이후: 제외
        db.commit()
        account = mock_account(db, uid, TODAY)
    assert account.base_date == TODAY and account.close == 77000
    assert account.value == round(Decimal('14.285714') * 77000)  # 1,099,999.978 → 1,100,000
    assert account.return_rate == 10.0
    assert [(p.date, p.close) for p in account.prices] == [(date(2026, 12, 6), 70000), (TODAY, 77000)]


def test_claim_without_price(db_session):
    with db_session() as db:
        from app.models import User
        db.add(User(nickname='u1', password_hash='x'))
        db.commit()
        seed_reward(db)
        try:
            claim(db, db.scalar(select(User.user_id)), '005930', TODAY)
        except Exception as exc:
            assert exc.code == 'PRICE_NOT_AVAILABLE'
        else:
            raise AssertionError('종가 없이 지급됨')
