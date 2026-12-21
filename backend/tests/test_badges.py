'''배지 지급 테스트'''

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.badges import BADGES, award_badges, catalog_of
from app.leaderboard import settle
from app.learn import complete_lesson
from app.models import (CoinLedger, UserChallengeAttempt, UserLearning, UserLessonProgress, UserNewsAnswer, UserWallet,
                        UserWord, WeeklyPoint)
from app.store.service import grant_badges
from app.store.catalog import badge_amount
from tests.test_lessons import DAY, start, user  # noqa: F401 (user는 픽스처)
from tests.test_xp import answer

NEXT = DAY + timedelta(days=1)


def codes(badges):
    return [b.code for b in badges]


def test_first_lesson_and_chapter_badges(user, db_session):
    with db_session() as db:
        first = start(db, user)
        answer(db, user, first)
        done = complete_lesson(db, user, first.lesson_id, DAY)
        assert codes(done.new_badges) == ['first_lesson'] and done.new_badges[0].name == '첫 레슨'
        assert complete_lesson(db, user, first.lesson_id, DAY).new_badges == []  # 다시 완료 요청: 중복 지급 없음

        extra = start(db, user, kind='extra')  # 1장 마지막 레슨
        done = complete_lesson(db, user, extra.lesson_id, DAY)
        assert codes(done.new_badges) == ['chapter_1']

        row = db.get(UserLearning, user)
        assert [(b['code'], b['earned_on']) for b in row.badges] == [('first_lesson', DAY.isoformat()),
                                                                     ('chapter_1', DAY.isoformat())]
        status = {b.code: b.earned_on for b in catalog_of(row)}
        assert status['chapter_1'] == DAY and status['course'] is None


def test_award_reads_badges_saved_by_other_request(user, db_session):
    '''세션에 불러온 행이 낡았어도 다른 요청이 저장한 배지를 덮어쓰지 않음'''
    with db_session() as db, db_session() as other:
        lesson = start(db, user)
        answer(db, user, lesson)
        stale = db.get(UserLearning, user)  # 이 세션에 행을 미리 불러 둠 (배지 없음). 변수에 두지 않으면 세션이 버림
        row = other.get(UserLearning, user)
        row.badges = [{'code': 'streak_4', 'earned_on': DAY.isoformat()}]  # 다른 요청이 먼저 지급
        other.commit()
        assert codes(complete_lesson(db, user, lesson.lesson_id, DAY).new_badges) == ['first_lesson']
        assert [b['code'] for b in stale.badges] == ['streak_4', 'first_lesson']


def test_streak_2_badge(user, db_session):
    '''주간 목표 2주 연속이면 2주 연속 배지만 지급 (4주 연속은 아직)'''
    with db_session() as db:
        lesson = start(db, user)
        complete_lesson(db, user, lesson.lesson_id, DAY)
        row = db.get(UserLearning, user)
        row.last_achieved_week, row.streak_weeks = date(2026, 11, 30), 2
        db.commit()
        assert codes(award_badges(db, user, NEXT)) == ['first_week_goal', 'streak_2']


def test_course_and_streak_badges(user, db_session):
    '''조건을 채운 기록이 이미 있으면 다음 확인 때 한꺼번에 지급 (기능 전에 조건을 채운 회원 포함)'''
    with db_session() as db:
        lesson = start(db, user)
        complete_lesson(db, user, lesson.lesson_id, DAY)
        row = db.get(UserLearning, user)
        row.completed_on, row.last_achieved_week, row.streak_weeks = DAY, date(2026, 11, 30), 4
        db.commit()
        new = award_badges(db, user, NEXT)
        assert codes(new) == ['course', 'first_week_goal', 'streak_2', 'streak_4']
        assert all(b.earned_on == NEXT for b in new)
        assert award_badges(db, user, NEXT) == []


# --- 배지 코인 ---------------------------------------------------------------


def badge_coins(db, user_id):
    '''배지 코인 원장: 참조 키에서 레슨 번호를 뺀 badge:배지 코드 -> 금액 (같은 배지가 두 번 있으면 실패)'''
    rows = db.execute(select(CoinLedger.ref_key, CoinLedger.amount).where(
        CoinLedger.user_id == user_id, CoinLedger.reason == 'badge', CoinLedger.coin_type == 'free')).all()
    keys = [ref.split(':lesson:')[0] for ref, _ in rows]
    assert len(keys) == len(set(keys))
    return {key: amount for key, (_, amount) in zip(keys, rows)}


def test_every_badge_has_coin_reward():
    '''배지 목록의 모든 배지에 코인 금액이 있음 (배지를 추가하고 금액을 빠뜨리면 실패)'''
    assert all(badge_amount(b['code']) > 0 for b in BADGES)


def test_new_badge_pays_coins_once(user, db_session):
    '''새로 받은 배지마다 배지별 코인 1번. 같은 레슨을 다시 완료해도 중복 지급 없음'''
    with db_session() as db:
        first = start(db, user)
        answer(db, user, first, ans='2')  # 모두 오답: 단어 정답 코인 없이 레슨·배지 코인만
        complete_lesson(db, user, first.lesson_id, DAY)
        assert badge_coins(db, user) == {'badge:first_lesson': 20}
        complete_lesson(db, user, first.lesson_id, DAY)
        assert badge_coins(db, user) == {'badge:first_lesson': 20}

        extra = start(db, user, kind='extra')  # 1장 마지막 레슨
        complete_lesson(db, user, extra.lesson_id, DAY)
        assert badge_coins(db, user) == {'badge:first_lesson': 20, 'badge:chapter_1': 50}
        wallet = db.get(UserWallet, user)
        db.refresh(wallet)
        assert wallet.free_coins == 10 + 20 + 10 + 100 + 50  # 레슨 2개 + 첫 레슨 배지 + 장 완료 + 1장 배지


def test_badges_earned_before_feature_not_paid(user, db_session):
    '''기능 추가 전에 이미 받은 배지는 코인을 주지 않고, 이번에 새로 받은 배지만 지급'''
    with db_session() as db:
        db.add(UserLearning(user_id=user, badges=[{'code': 'first_lesson', 'earned_on': '2026-11-01'}]))
        db.commit()
        lesson = start(db, user)
        complete_lesson(db, user, lesson.lesson_id, DAY)
        assert badge_coins(db, user) == {}

        row = db.get(UserLearning, user)
        row.last_achieved_week, row.streak_weeks = date(2026, 11, 30), 2
        db.commit()
        extra = start(db, user, kind='extra')
        complete_lesson(db, user, extra.lesson_id, DAY)
        assert badge_coins(db, user) == {'badge:chapter_1': 50, 'badge:first_week_goal': 30, 'badge:streak_2': 50}


# ---------- 활동 배지 (레슨 완료 밖에서도 지급) ----------

def earned(db, user_id):
    '''지금까지 받은 배지 코드 (받은 순서)'''
    return [b['code'] for b in db.get(UserLearning, user_id).badges]


def test_word_badges_thresholds(user, db_session):
    '''단어 50개: 맞힌 단어 50개부터 / 다시 도전: 틀린 적 있는 단어를 맞힌 것 10개부터 (지금 틀린 상태는 제외)'''
    with db_session() as db:
        for i in range(49):
            db.add(UserWord(user_id=user, term=f't{i}', category='stock', learned_on=DAY, status='correct',
                            wrong_count=1 if i < 9 else 0))
        db.add(UserWord(user_id=user, term='retry', category='stock', learned_on=DAY, status='retry', wrong_count=3))
        db.commit()
        assert grant_badges(db, user, DAY, 'word:1') == []

        db.add(UserWord(user_id=user, term='t49', category='stock', learned_on=DAY, status='correct', wrong_count=2))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'word:2')) == ['words_50', 'retry_10']


def test_challenge_and_news_badges(user, db_session):
    '''첫 도전은 오답이어도 지급, 도전 20문항은 서로 다른 문항 정답 수 / 뉴스 7일은 정답을 낸 날 수 (연속 아님)'''
    with db_session() as db:
        db.add(UserChallengeAttempt(user_id=user, question_id=100, answer='2', correct=False))
        for qid in range(19):
            db.add(UserChallengeAttempt(user_id=user, question_id=qid, answer='1', correct=True))
        db.add(UserChallengeAttempt(user_id=user, question_id=0, answer='1', correct=True))  # 같은 문항 다시 정답
        db.add(UserNewsAnswer(user_id=user, question_id=1, answered_on=DAY, answer='2', correct=False))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'challenge:100')) == ['first_challenge']

        db.add(UserChallengeAttempt(user_id=user, question_id=19, answer='1', correct=True))
        for i in range(6):  # 정답 낸 날 6일 (하루 걸러)
            db.add(UserNewsAnswer(user_id=user, question_id=10 + i, answered_on=DAY + timedelta(days=2 * i),
                                  answer='1', correct=True))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'news:15')) == ['challenge_20', 'first_news']

        db.add(UserNewsAnswer(user_id=user, question_id=20, answered_on=DAY + timedelta(days=30), answer='1',
                              correct=True))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'news:20')) == ['news_7']


def test_lesson_level_week_rank_item_badges(user, db_session):
    '''레슨 10개, 레벨 5(경험치 400), 일주일 개근(week7 기록), 이번 주 3등 안(순위 보상), 첫 꾸미기(구매 원장)'''
    with db_session() as db:
        for lesson_id in range(1000, 1010):
            db.add(UserLessonProgress(user_id=user, lesson_id=lesson_id, session_kind='extra', learned_on=DAY,
                                      question_ids=[], completed_at=datetime(2026, 12, 9, tzinfo=timezone.utc)))
        db.add(UserLessonProgress(user_id=user, lesson_id=1010, session_kind='extra', learned_on=DAY,
                                  question_ids=[]))  # 시작만 한 레슨은 세지 않음
        db.add(UserLearning(user_id=user, xp=399))
        db.add(CoinLedger(user_id=user, coin_type='free', amount=-100, reason='item_purchase', ref_key='item:x'))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'item:x')) == ['first_lesson', 'lessons_10', 'first_item']

        db.get(UserLearning, user).xp = 400
        db.add(WeeklyPoint(user_id=user, board='learn', week_start=date(2026, 12, 7), ref_key='week7', points=10))
        db.add(CoinLedger(user_id=user, coin_type='free', amount=50, reason='weekly_rank', ref_key='learn:2026-12-07'))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'rank:2026-12-07')) == ['level_5', 'perfect_week', 'weekly_top3']


def test_chapter_item_is_not_first_item(user, db_session):
    '''장 완료로 받은 아이템은 구매가 아니라 첫 꾸미기 배지를 주지 않음'''
    with db_session() as db:
        lesson = start(db, user)
        complete_lesson(db, user, lesson.lesson_id, DAY)
        extra = start(db, user, kind='extra')  # 1장 마지막 레슨: 해금 아이템 지급
        done = complete_lesson(db, user, extra.lesson_id, DAY)
        assert done.reward_items and 'first_item' not in earned(db, user)


def test_grant_badges_pays_coins_with_ref(user, db_session):
    '''레슨 밖에서 받은 배지 코인: 참조 badge:배지 코드:받은 곳, 같은 배지는 한 번만'''
    with db_session() as db:
        db.add(UserNewsAnswer(user_id=user, question_id=5, answered_on=DAY, answer='1', correct=True))
        db.commit()
        assert codes(grant_badges(db, user, DAY, 'news:5')) == ['first_news']
        assert grant_badges(db, user, NEXT, 'news:6') == []
        rows = db.execute(select(CoinLedger.ref_key, CoinLedger.amount).where(
            CoinLedger.user_id == user, CoinLedger.reason == 'badge')).all()
        assert rows == [('badge:first_news:news:5', 20)]
        assert earned(db, user) == ['first_news']


def test_weekly_rank_settle_grants_badge(user, db_session):
    '''월요일 순위 보상(cron)으로 1~3등 코인을 받으면 이번 주 3등 안 배지도 지급'''
    week = date(2026, 12, 7)
    with db_session() as db:
        db.add(WeeklyPoint(user_id=user, board='learn', week_start=week, ref_key='q:1', points=10))
        db.commit()
        assert settle(db, week) == [user]
        assert 'weekly_top3' in earned(db, user)
        assert settle(db, week) == []  # 같은 주 두 번 실행해도 중복 없음



def test_badges_have_groups_in_display_order():
    '''모든 배지에 묶음이 있고, 같은 묶음끼리 붙어 있음 (화면은 목록 순서대로 묶음을 나눠 표시)'''
    groups = [b['group'] for b in BADGES]
    order = list(dict.fromkeys(groups))
    assert order == ['레슨', '주간 목표', '단어장', '도전', '오늘의 뉴스', '리더보드', '냥이 꾸미기']
    assert groups == sorted(groups, key=order.index)
    assert {s.group for s in catalog_of(None)} == set(order)
