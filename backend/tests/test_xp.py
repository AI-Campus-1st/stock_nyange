'''경험치·레벨·연속 달성 주 테스트'''

from datetime import date, datetime, timedelta, timezone

from app.learn import complete_lesson
from app.lessons import AnswerIn, grade
from app.models import LearnLesson, UserLearning, UserLessonProgress
from app.xp import current_streak, level_of, update_streak
from tests.test_lessons import DAY, start, user  # noqa: F401 (user는 픽스처)

MON = date(2026, 12, 7)  # DAY(12-09 수요일)가 있는 주의 월요일


def answer(db, user, lesson, ans='1', day=DAY):
    for q in lesson.questions:
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id, answer=ans), day)


def xp_of(db, user):
    return db.get(UserLearning, user).xp


def test_level_of():
    assert [level_of(x) for x in (0, 99, 100, 199, 250)] == [1, 1, 2, 2, 3]


def test_xp_from_answers_and_completion(user, db_session):
    with db_session() as db:
        lesson = start(db, user)
        answer(db, user, lesson)  # 5문제 모두 정답
        assert xp_of(db, user) == 50
        answer(db, user, lesson)  # 같은 날 다시 제출: 기록에 반영하지 않아 경험치도 없음
        assert xp_of(db, user) == 50

        done = complete_lesson(db, user, lesson.lesson_id, DAY)
        assert (done.xp_gained, done.xp, done.level, done.level_xp) == (70, 70, 1, 70)
        again = complete_lesson(db, user, lesson.lesson_id, DAY)  # 다시 완료 요청: 레슨 경험치 다시 안 줌
        assert (again.xp_gained, again.xp) == (70, 70)


def test_wrong_and_skip_give_no_xp(user, db_session):
    with db_session() as db:
        lesson = start(db, user)
        answer(db, user, lesson, ans='2')
        done = complete_lesson(db, user, lesson.lesson_id, DAY)
        assert (done.xp_gained, done.xp) == (20, 20)  # 레슨 완료 경험치만

        extra = start(db, user, kind='extra')  # 레슨 2: 다시 나올 단어는 내일부터라 새 단어 2문제
        answer(db, user, extra, ans=None)
        done = complete_lesson(db, user, extra.lesson_id, DAY)
        assert (done.xp_gained, done.xp) == (20, 40)


def test_update_streak(user, db_session):
    with db_session() as db:
        update_streak(db, user, MON + timedelta(days=3), 4)  # 4일이면 달성 아님
        assert db.get(UserLearning, user) is None
        update_streak(db, user, MON + timedelta(days=4), 5)
        row = db.get(UserLearning, user)
        assert (row.streak_weeks, row.last_achieved_week) == (1, MON)
        update_streak(db, user, MON + timedelta(days=5), 6)  # 같은 주 다시 달성: 그대로
        assert row.streak_weeks == 1
        update_streak(db, user, MON + timedelta(days=11), 5)  # 다음 주 달성: +1
        assert (row.streak_weeks, row.last_achieved_week) == (2, MON + timedelta(days=7))
        update_streak(db, user, MON + timedelta(days=25), 5)  # 한 주 건너뜀: 1부터
        assert row.streak_weeks == 1


def test_current_streak():
    row = UserLearning(user_id=1, streak_weeks=3, last_achieved_week=MON)
    assert current_streak(row, MON + timedelta(days=2)) == 3  # 이번 주 달성
    assert current_streak(row, MON + timedelta(days=9)) == 3  # 지난주까지 이어짐 (이번 주 진행 중)
    assert current_streak(row, MON + timedelta(days=14)) == 0  # 지난주를 놓쳐 끊김
    assert current_streak(None, MON) == 0


def test_complete_updates_streak_on_fifth_day(user, db_session):
    '''월~목 오늘의 레슨 완료 기록이 있고 금요일 오늘의 레슨을 완료하면 이번 주 달성'''
    with db_session() as db:
        for i in range(4):  # 진도에 들어가지 않는 검수 전 레슨으로 지난 날짜 기록만 만듦
            past = LearnLesson(chapter_no=2, seq=10 + i, title='과거', drafted_by='test', reviewed=False)
            db.add(past)
            db.flush()
            day = MON + timedelta(days=i)
            db.add(UserLessonProgress(user_id=user, lesson_id=past.lesson_id, session_kind='today', learned_on=day,
                                      question_ids=[], completed_at=datetime(day.year, day.month, day.day,
                                                                             tzinfo=timezone.utc)))
        db.commit()
        friday = MON + timedelta(days=4)
        lesson = start(db, user, day=friday)
        complete_lesson(db, user, lesson.lesson_id, friday)
        row = db.get(UserLearning, user)
        assert (row.streak_weeks, row.last_achieved_week) == (1, MON)


def test_complete_response_word_coins(user, db_session):
    '''단어 정답 줄: 이 레슨에서 처음 맞혀 코인을 받은 단어 수 × 2. 틀린 레슨은 단어 정답 줄 없음'''
    with db_session() as db:
        lesson = start(db, user)
        answer(db, user, lesson)  # 5문제 모두 정답
        done = complete_lesson(db, user, lesson.lesson_id, DAY)
        assert [(c.reason, c.amount, c.count) for c in done.coins] == [('lesson_complete', 10, 1),
                                                                         ('word_correct', 10, 5),
                                                                         ('badge', 20, 1)]  # 첫 레슨 배지
        extra = start(db, user, kind='extra')
        answer(db, user, extra, ans='2')  # 모두 오답
        done = complete_lesson(db, user, extra.lesson_id, DAY)
        assert 'word_correct' not in [c.reason for c in done.coins]


def test_xp_and_badges_kept_after_streak_breaks(user, db_session):
    '''연속 달성이 끊겨 1부터 다시 시작해도 경험치·레벨·배지는 그대로 (T-28)'''
    badges = [{'code': 'streak_2', 'earned_on': '2026-12-18'}]
    with db_session() as db:
        db.add(UserLearning(user_id=user, xp=250, level=3, badges=badges, streak_weeks=2, last_achieved_week=MON))
        db.commit()
        row = db.get(UserLearning, user)
        assert current_streak(row, MON + timedelta(days=14)) == 0
        update_streak(db, user, MON + timedelta(days=18), 5)
        db.commit()
        db.refresh(row)
        assert (row.streak_weeks, row.xp, row.level, row.badges) == (1, 250, 3, badges)
