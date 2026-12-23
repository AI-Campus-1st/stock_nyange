'''프로필(학습 현황·챕터 지도)과 학습 기록(달력·레슨 기록·배지) 테스트'''

from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.badges import BADGES
from app.lessons import AnswerIn, grade
from app.main import app
from app.models import UserLearning
from app.profile import learning, profile
from tests.test_lessons import DAY, finish, start, user  # noqa: F401 (user는 픽스처)
from tests.test_words import first_day

NEXT = DAY + timedelta(days=1)


def two_days(db, user):
    '''DAY: 레슨 1(코스피 오답, 주식 건너뜀, 나머지 정답) 완료 / NEXT: 레슨 2(다시 나온 2단어 포함) 모두 정답 완료'''
    finish(db, user, first_day(db, user), answer=None)
    lesson = start(db, user, day=NEXT)
    for q in lesson.questions:
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id, answer='1'), NEXT)
    finish(db, user, lesson, day=NEXT)


def test_profile_before_learning(user, db_session):
    with db_session() as db:
        p = profile(db, user, DAY)
    assert (p.graduated, p.study_days, p.level, p.xp, p.recent_badge, p.badges_earned) == (False, 0, 1, 0, None, 0)
    assert p.week.done_days == 0
    assert [(c.chapter_no, c.status, c.correct, c.total, c.lessons_done, c.lessons_total) for c in p.chapters] == [
        (1, 'open', 0, 8, 0, 2), (2, 'open', 0, 1, 0, 1)]


def test_profile_after_two_days(user, db_session):
    with db_session() as db:
        two_days(db, user)
        db.get(UserLearning, user).badges = [
            {'code': 'first_lesson', 'earned_on': '2026-12-09'}, {'code': 'chapter_1', 'earned_on': '2026-12-10'}]
        db.commit()
        p = profile(db, user, NEXT)
    # 경험치: 정답 (3 + 4) × 10 = 70 (finish는 완료 API를 거치지 않아 레슨 완료 경험치 없음)
    assert (p.level, p.xp, p.level_xp, p.level_xp_total) == (1, 70, 70, 100)
    assert p.study_days == 2  # 이틀에 걸쳐 레슨 1개씩 완료
    assert (p.badges_earned, p.badges_total, p.recent_badge.code, p.recent_badge.name) == (2, len(BADGES), 'chapter_1', '1장 완료')
    assert (p.week.done_days, p.week.days[2:4]) == (2, [True, True])  # 수·목
    ch1, ch2 = p.chapters
    assert (ch1.status, ch1.correct, ch1.lessons_done) == ('done', 7, 2)  # 종가는 문항이 없어 맞힐 수 없음
    assert ch2.status == 'open'


def test_learning_calendar_and_logs(user, db_session):
    with db_session() as db:
        two_days(db, user)
        rec = learning(db, user, NEXT)
        assert rec.calendar.month == '2026-12'
        assert rec.calendar.done_dates == [DAY, NEXT]
        assert [w.monday for w in rec.calendar.weeks] == [date(2026, 11, 30) + timedelta(weeks=i) for i in range(5)]
        assert [w.done_days for w in rec.calendar.weeks][:2] == [0, 2] and not rec.calendar.weeks[1].achieved

        second, first = rec.lessons  # 최근 순
        assert (second.seq, second.kind, second.correct, second.total, second.retry_words) == (2, 'today', 4, 4, 2)
        assert (first.seq, first.correct, first.total, first.retry_words) == (1, 3, 5, 0)
        assert not rec.has_more
        # 전체 목록. 레슨 1을 마친 뒤 NEXT 단어 정답 때 배지를 확인해 첫 레슨만 받음 (finish는 완료 API를 거치지 않음)
        assert len(rec.badges) == len(BADGES)
        assert [(b.code, b.earned_on) for b in rec.badges if b.earned_on] == [('first_lesson', NEXT)]

        page = learning(db, user, NEXT, offset=0, limit=1)
        assert [x.seq for x in page.lessons] == [2] and page.has_more
        assert learning(db, user, NEXT, month=date(2026, 11, 1)).calendar.done_dates == []


def test_api_routes(client, user, db_session):
    with db_session() as db:
        two_days(db, user)
    assert client.get('/api/me/profile').json()['chapters'][0]['lessons_done'] == 2
    body = client.get('/api/me/learning', params={'month': '2026-12', 'limit': 1}).json()
    assert len(body['lessons']) == 1 and body['has_more'] is True
    assert client.get('/api/me/learning', params={'month': '2026-13'}).status_code in (400, 422)


def test_requires_login(client):
    '''비로그인 사용자의 프로필·학습 기록 요청은 401 (T-29)'''
    for path in ('/api/me/profile', '/api/me/learning'):
        res = TestClient(app).get(path)
        assert res.status_code == 401 and res.json()['error']['code'] == 'UNAUTHORIZED'
