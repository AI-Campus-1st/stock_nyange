'''주간 리더보드: 점수 기록, 순위(동점은 먼저 도달), 보상 지급, 7일 보너스, API'''

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app import leaderboard
from app.leaderboard import add_point, ranking, settle
from app.models import CoinLedger, User, WeeklyPoint
from tests.test_challenge import finish_chapter, seeded  # noqa: F401 (pytest 픽스처)
from tests.test_rewards import complete_on, new_user, past_done, seed_lessons

MON = date(2026, 12, 7)  # 월요일


def users(db, *names):
    ids = []
    for n in names:
        u = User(nickname=n, password_hash='x')
        db.add(u)
        db.flush()
        ids.append(u.user_id)
    return ids


def point(db, uid, ref, minute, board='learn', day=MON, points=1):
    add_point(db, uid, board, ref, day, points)
    db.flush()
    row = db.get(WeeklyPoint, (uid, board, day - timedelta(days=day.weekday()), ref))
    row.earned_at = datetime(2026, 12, 7, 0, minute, tzinfo=timezone.utc)  # 얻은 시각을 고정해 동점 순서 확인


def test_rank_ties_first_reached_and_week_reset(db_session):
    with db_session() as db:
        a, b, c, d = users(db, 'a', 'b', 'c', 'd')
        point(db, a, 'q:1', 5)
        point(db, a, 'q:2', 9)        # a: 2점, 9분에 도달
        point(db, b, 'q:1', 1)
        point(db, b, 'q:3', 7)        # b: 2점, 7분에 도달 → a보다 위
        point(db, c, 'week7', 3, points=10)
        point(db, d, 'q:1', 2)
        add_point(db, d, 'learn', 'q:1', MON + timedelta(days=3))  # 같은 주 같은 문항은 다시 세지 않음
        add_point(db, a, 'learn', 'q:1', MON + timedelta(days=7))  # 다음 주는 0점부터
        db.commit()
        assert [(uid, score) for uid, _, score in ranking(db, 'learn', MON)] == [(c, 10), (b, 2), (a, 2), (d, 1)]
        assert [uid for uid, _, _ in ranking(db, 'learn', MON + timedelta(days=7))] == [a]
        assert ranking(db, 'challenge', MON) == []

        db.get(User, c).status = 'suspended'  # 정지 회원은 빼고 순위
        db.commit()
        assert settle(db, MON) == [b, a, d]
        assert settle(db, MON) == []  # 같은 주는 한 번만
        paid = db.execute(select(CoinLedger.user_id, CoinLedger.amount, CoinLedger.ref_key)
                          .where(CoinLedger.reason == 'weekly_rank')).all()
        assert sorted(paid) == sorted([(b, 50, 'learn:2026-12-07'), (a, 30, 'learn:2026-12-07'),
                                       (d, 15, 'learn:2026-12-07')])


def test_week7_bonus_only_when_mon_to_sun_all_done(db_session):
    with db_session() as db:
        uid = new_user(db)
        lessons = seed_lessons(db, chapters=(1,), per_chapter=2)
        for i in range(6):
            past_done(db, uid, MON + timedelta(days=i))
        complete_on(db, uid, lessons[0], MON + timedelta(days=6))  # 일요일까지 7일 모두
        assert db.get(WeeklyPoint, (uid, 'learn', MON, 'week7')).points == 10

        other = users(db, 'other')[0]  # 다음 주 수~그다음 주 화 7일 연속이지만 월~일 한 주를 다 채우지 않음
        for i in range(9, 15):
            past_done(db, other, MON + timedelta(days=i))
        complete_on(db, other, lessons[1], MON + timedelta(days=15))
        assert db.scalars(select(WeeklyPoint).where(WeeklyPoint.user_id == other)).all() == []


def test_challenge_points_and_api(client, db_session, seeded, monkeypatch):  # noqa: F811
    finish_chapter(db_session, seeded, 1)
    monkeypatch.setattr('app.challenge.today_kst', lambda: MON)
    monkeypatch.setattr(leaderboard, 'datetime', type('D', (), {'now': staticmethod(lambda tz: datetime(2026, 12, 9, tzinfo=tz))}))
    for qid, answer in (('q1', '1'), ('q1', '2'), ('q1', '2'), ('q2', '2')):  # 오답 0점, 같은 문항 정답은 1번만
        client.post('/api/challenge/answers', json={'question_id': seeded[qid], 'answer': answer})
    r = client.get('/api/leaderboard/challenge').json()
    assert (r['week_start'], r['week_end'], r['rewards']) == ('2026-12-07', '2026-12-13', [])
    assert r['items'] == [{'rank': 1, 'nickname': 'tester', 'score': 2, 'mine': True}]
    assert r['me'] == r['items'][0]
    learn = client.get('/api/leaderboard/learn').json()
    assert (learn['items'], learn['me'], learn['rewards']) == ([], None, [50, 30, 15])
    assert client.get('/api/leaderboard/other').status_code == 422
