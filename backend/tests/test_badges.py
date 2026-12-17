'''배지 지급 테스트'''

from datetime import date, timedelta

from sqlalchemy import select

from app.badges import BADGES, award_badges, catalog_of
from app.learn import complete_lesson
from app.models import CoinLedger, UserLearning, UserWallet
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
