'''배지 지급 테스트'''

from datetime import date, timedelta

from app.badges import award_badges, catalog_of
from app.learn import complete_lesson
from app.models import UserLearning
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
