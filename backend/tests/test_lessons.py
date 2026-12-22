'''레슨 시작·답안·다시 보기·학습 홈·챕터 목록 테스트'''

import random
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.errors import AppError
from app.learn import complete_lesson
from app.lessons import AnswerIn, Progress, chapters, grade, learn_today, review_lesson, start_lesson
from app.models import (CoinLedger, Glossary, LearnChapter, LearnLesson, LearnLessonWord, LearnQuestion,
                        UserLessonProgress, UserWord, WeeklyPoint)
from tests.conftest import user_id_of

DAY = date(2026, 12, 9)  # 수요일
CAT = {1: '주식·시장', 2: '금융·경제'}
# 배우는 순서: 1장 레슨 2개(단어 5개, 3개), 2장 레슨 1개 (1·2장은 seq를 이어서 매김). 2장 단어와 '종가'에는 단어 문항 없음
WORDS = {(1, 1): ['코스피', '주식', '지수', '코스닥', '상장'], (1, 2): ['시가', '체결', '종가'], (2, 3): ['금리']}
NO_QUESTION = {'종가', '금리'}


@pytest.fixture
def user(client, db_session):
    with db_session() as db:
        for no, cat in CAT.items():
            db.add(LearnChapter(chapter_no=no, title=f'{no}장', required_for_completion=True))
        for (no, seq), terms in WORDS.items():
            lesson = LearnLesson(chapter_no=no, seq=seq, title='·'.join(terms), drafted_by='template:frequency',
                                 reviewed=True)
            db.add(lesson)
            db.flush()
            for i, term in enumerate(terms, 1):
                db.add(Glossary(term=term, category=CAT[no], explanation=f'{term} 풀이', english=None,
                                card={'related': ['관련']} if term == '코스피' else None))
                db.add(LearnLessonWord(lesson_id=lesson.lesson_id, word_no=i, term=term, category=CAT[no]))
                if term not in NO_QUESTION:
                    for k in (1, 2):  # 단어마다 문항 2개, 정답은 1번
                        db.add(LearnQuestion(purpose='word', chapter_no=no, term=term, term_category=CAT[no], level='하수',
                                             qtype='meaning', prompt=f'{term}-{k}', choices=['a', 'b'], answer='1',
                                             explanation='해설', reviewed=True))
        db.commit()
    return user_id_of(client, db_session)


def lesson_ids(db):
    return db.scalars(select(LearnLesson.lesson_id).order_by(LearnLesson.chapter_no, LearnLesson.seq)).all()


def add_chapter_3(db):
    db.add(LearnChapter(chapter_no=3, title='3장', required_for_completion=True))
    lesson = LearnLesson(chapter_no=3, seq=1, title='공시', drafted_by='t', reviewed=True)
    db.add(lesson)
    db.commit()
    return lesson.lesson_id


def start(db, user, key='today', kind='today', day=DAY):
    return start_lesson(db, user, key, kind, day, random.Random(0))


def answer_all(db, user, lesson, day=DAY, answer='1'):
    for q in lesson.questions:
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id, answer=answer), day)


def finish(db, user, lesson, day=DAY, answer='1'):
    answer_all(db, user, lesson, day, answer)
    row = db.get(UserLessonProgress, (user, lesson.lesson_id))
    row.completed_at = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)  # 완료 API는 오늘 날짜로 계산하므로 직접 기록
    db.commit()


def code_of(call):
    with pytest.raises(AppError) as e:
        call()
    return e.value.code


def test_start_today_adds_words_and_fixes_questions(user, db_session):
    with db_session() as db:
        lesson = start(db, user)
        assert (lesson.chapter_no, lesson.seq, lesson.kind, lesson.extra_used_today) == (1, 1, 'today', 0)
        assert [w.term for w in lesson.words] == WORDS[(1, 1)]
        assert lesson.words[0].related == ['관련'] and lesson.words[1].example is None
        assert [q.term for q in lesson.questions] == WORDS[(1, 1)]  # 단어 순서대로 1문제씩
        assert not any(q.retry for q in lesson.questions)
        assert not hasattr(lesson.questions[0], 'answer')  # 정답은 내려주지 않음
        assert len(db.scalars(select(UserWord).where(UserWord.status == 'untested')).all()) == 5
        # 다시 요청하면 같은 문제로 이어서
        assert [q.question_id for q in start(db, user).questions] == [q.question_id for q in lesson.questions]


def test_grade_updates_word_and_is_recorded_once_a_day(user, db_session):
    with db_session() as db:
        lesson = start(db, user)
        q1, q2, q3 = lesson.questions[:3]
        ok = grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q1.question_id, answer='1'), DAY)
        assert (ok.result, ok.answer, ok.explanation) == ('correct', '1', '해설')
        assert grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q2.question_id, answer='2'), DAY).result == 'wrong'
        assert grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q3.question_id, answer=None), DAY).result == 'skipped'
        # 틀린 문항을 다시 내서 맞혀도 기록은 그대로
        assert grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q2.question_id, answer='1'), DAY).result == 'correct'
        words = {w.term: w for w in db.scalars(select(UserWord))}
        assert (words['코스피'].status, words['코스피'].correct_count) == ('correct', 1)
        assert (words['주식'].status, words['주식'].wrong_count, words['주식'].retry_question_id) == ('retry', 1, q2.question_id)
        assert words['지수'].status == 'retry'  # 건너뛰기도 오답과 같게
        assert db.scalars(select(CoinLedger.ref_key).where(CoinLedger.reason == 'word_correct')).all() == ['word:주식·시장:코스피']
        # 주간 리더보드도 기록에 반영된 정답만 1점 (다시 맞힌 q2는 그날 기록에 반영되지 않음)
        assert db.scalars(select(WeeklyPoint.ref_key)).all() == [f'q:{q1.question_id}']
        assert code_of(lambda: grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=999, answer='1'), DAY)) == 'QUESTION_NOT_FOUND'


def test_retry_questions_come_first_next_day_and_words_without_questions_skipped(user, db_session):
    with db_session() as db:
        first = start(db, user)
        finish(db, user, first, answer='2')  # 5개 모두 틀림
        nxt = DAY + timedelta(days=1)
        lesson = start(db, user, day=nxt)
        assert lesson.seq == 2
        # 어제 틀린 5개가 그 문항 그대로 먼저 (5칸이 차서 이번 레슨 단어는 테스트 전으로 남음)
        assert [q.question_id for q in lesson.questions] == [q.question_id for q in first.questions]
        assert all(q.retry for q in lesson.questions)

        answer_all(db, user, lesson, nxt)  # 모두 맞힘
        db.get(UserLessonProgress, (user, lesson.lesson_id)).completed_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
        db.commit()
        third = start(db, user, key='next', kind='extra', day=nxt)  # 2장 첫 레슨, 남은 테스트 전 단어 출제
        assert third.chapter_no == 2
        assert [q.term for q in third.questions] == ['시가', '체결']  # 문항 없는 '종가'·'금리'는 건너뜀


def test_paused_retry_question_not_served(user, db_session):
    with db_session() as db:
        first = start(db, user)
        finish(db, user, first, answer='2')  # 5개 모두 틀림
        paused = first.questions[0].question_id
        db.get(LearnQuestion, paused).paused = True  # 관리자 출제 중지
        db.commit()
        lesson = start(db, user, day=DAY + timedelta(days=1))
        ids = [q.question_id for q in lesson.questions]
        assert paused not in ids
        assert lesson.questions[0].term == first.questions[0].term  # 같은 단어의 다른 문항으로 대신 출제
        assert ids[1:5] == [q.question_id for q in first.questions[1:]]  # 나머지 틀린 문항은 그대로


def test_today_and_extra_rules(user, db_session):
    with db_session() as db:
        assert code_of(lambda: start(db, user, 'next', 'extra')) == 'TODAY_LESSON_REQUIRED'
        finish(db, user, start(db, user))
        assert code_of(lambda: start(db, user)) == 'TODAY_LESSON_DONE'
        extra = start(db, user, 'next', 'extra')
        assert (extra.seq, extra.extra_used_today) == (2, 0)  # 이 레슨 전에 쓴 추가 학습 수
        assert start(db, user, 'next', 'extra').lesson_id == extra.lesson_id  # 진행 중인 추가 학습을 이어서
        # 오늘 추가 학습 4건이면 더 시작할 수 없음
        for i in range(3):
            db.add(UserLessonProgress(user_id=user, lesson_id=1000 + i, session_kind='extra', learned_on=DAY,
                                      question_ids=[], completed_at=datetime(2026, 12, 9, tzinfo=timezone.utc)))
        db.get(UserLessonProgress, (user, extra.lesson_id)).completed_at = datetime(2026, 12, 9, tzinfo=timezone.utc)
        db.commit()
        assert code_of(lambda: start(db, user, 'next', 'extra')) == 'EXTRA_LIMIT_REACHED'


def test_numeric_start_lock_and_completed(user, db_session):
    with db_session() as db:
        l1, l2, l3 = lesson_ids(db)
        l4 = add_chapter_3(db)
        with pytest.raises(AppError) as e:
            start(db, user, str(l4))
        assert e.value.code == 'LESSON_LOCKED'  # 3장은 1·2장을 마친 뒤
        assert e.value.message == '1·2장 레슨을 모두 완료하면 열려요'
        assert code_of(lambda: start(db, user, '999')) == 'LESSON_NOT_FOUND'
        lesson = start(db, user, str(l2))  # 열린 챕터의 레슨은 순서와 관계없이 시작 가능
        assert lesson.seq == 2
        finish(db, user, lesson)
        assert code_of(lambda: start_lesson(db, user, str(l2), 'extra', DAY)) == 'LESSON_ALREADY_COMPLETED'


def test_review_only_completed(user, db_session):
    with db_session() as db:
        l1 = lesson_ids(db)[0]
        assert code_of(lambda: review_lesson(db, user, l1)) == 'LESSON_LOCKED'
        lesson = start(db, user)
        finish(db, user, lesson)
        cards = review_lesson(db, user, l1)
        assert [w.term for w in cards.words] == WORDS[(1, 1)] and not hasattr(cards, 'questions')


def test_learn_today_and_chapters(user, db_session):
    with db_session() as db:
        home = learn_today(db, user, DAY)
        assert (home.today_lesson.seq, home.today_lesson.completed, home.extra_remaining) == (1, False, 0)
        assert home.today_lesson.words == WORDS[(1, 1)]
        assert (home.week.done_days, home.week.goal, home.chapter.correct, home.chapter.total) == (0, 5, 0, 8)

        lesson = start(db, user)
        finish(db, user, lesson)  # 5개 모두 맞힘
        home = learn_today(db, user, DAY)
        assert (home.today_lesson.lesson_id, home.today_lesson.completed) == (lesson.lesson_id, True)
        assert (home.extra_remaining, home.next_extra.seq) == (4, 2)
        assert home.week.days == [False, False, True, False, False, False, False] and home.week.done_days == 1
        assert (home.chapter.correct, home.chapter.total) == (5, 8)
        assert learn_today(db, user, DAY + timedelta(days=7)).week.done_days == 0  # 다음 주

        status = [(c.status, [x.status for x in c.lessons]) for c in chapters(db, user)]
        assert status == [('open', ['done', 'open']), ('open', ['open'])]


def test_first_chapters_mixed_then_chapter_3(user, db_session):
    '''1·2장은 seq 순으로 섞어 배우고, 3장은 seq가 1이어도 1·2장을 모두 마친 뒤 열림'''
    with db_session() as db:
        l1, l2, l3 = lesson_ids(db)
        l4 = add_chapter_3(db)
        db.get(LearnLesson, l2).seq, db.get(LearnLesson, l3).seq = 4, 2  # 1장 1 → 2장 2 → 1장 4
        db.commit()
        for i, lesson_id in enumerate((l1, l3, l2)):
            assert Progress(db, user).open_chapters == {1, 2}
            day = DAY + timedelta(days=i)
            lesson = start(db, user, day=day)
            assert lesson.lesson_id == lesson_id
            finish(db, user, lesson, day)
        assert Progress(db, user).open_chapters == {1, 2, 3}
        assert start(db, user, day=DAY + timedelta(days=3)).lesson_id == l4


def answer_api(client, body, skip_last=False):
    qs = body['questions'][:-1] if skip_last else body['questions']
    for q in qs:
        client.post('/api/learn/answers', json={'lesson_id': body['lesson_id'], 'question_id': q['question_id'], 'answer': None})


def test_complete_requires_all_answered(client, user):
    body = client.post('/api/learn/lessons/today/start', json={'kind': 'today'}).json()
    complete = lambda: client.post(f"/api/learn/lessons/{body['lesson_id']}/complete")
    r = complete()
    assert r.status_code == 409 and r.json()['error']['code'] == 'QUESTIONS_REMAINING'
    answer_api(client, body, skip_last=True)  # 1문제 남김
    assert complete().json()['error']['code'] == 'QUESTIONS_REMAINING'
    answer_api(client, body)  # 건너뛰기도 답으로 셈
    assert complete().status_code == 200
    assert complete().status_code == 200  # 이미 완료한 레슨은 현재 상태만 응답


def test_api_routes(client, user):
    body = client.post('/api/learn/lessons/today/start', json={'kind': 'today'}).json()
    assert body['seq'] == 1 and len(body['questions']) == 5 and 'answer' not in body['questions'][0]
    q = body['questions'][0]
    res = client.post('/api/learn/answers', json={'lesson_id': body['lesson_id'], 'question_id': q['question_id'], 'answer': '1'})
    assert res.json()['result'] == 'correct'
    assert client.get('/api/learn/today').json()['today_lesson']['seq'] == 1
    assert len(client.get('/api/learn/chapters').json()) == 2
    assert client.post('/api/learn/lessons/today/start', json={'kind': 'later'}).status_code == 422
    assert client.get(f"/api/learn/lessons/{body['lesson_id']}").json()['error']['code'] == 'LESSON_LOCKED'


def test_concurrent_start_resumes(user, db_session, monkeypatch):
    '''같은 시작 요청이 동시에 와서 단어 기록 추가가 겹치면 먼저 만든 기록을 이어서 응답'''
    with db_session() as db:
        first = start(db, user)
    with db_session() as db:
        from app import lessons
        real = lessons.Progress.today_rows
        calls = {'n': 0}

        def stale(self, today, kind):
            calls['n'] += 1
            return [] if calls['n'] <= 2 else real(self, today, kind)  # 첫 계산은 기록을 못 본 상태

        monkeypatch.setattr(lessons.Progress, 'today_rows', stale)
        monkeypatch.setattr(lessons.Progress, 'next_lesson', lambda self: self.lessons[0])
        monkeypatch.setattr(lessons.Session, 'get', lambda self, model, key, **k: None)  # 단어 기록이 없다고 판단
        again = start(db, user)
    assert again.lesson_id == first.lesson_id


def test_lesson_locks_chat_until_complete(client, db_session, user):
    from app.chat import state

    def locked():
        with db_session() as db:
            return state.quiz_locked(state.load_session(db, None, user))

    body = client.post('/api/learn/lessons/today/start', json={'kind': 'today'}).json()
    assert locked()
    client.post('/api/learn/lessons/today/start', json={'kind': 'today'})  # 이어서 하기도 잠금 유지
    assert locked()
    answer_api(client, body)
    assert client.post(f"/api/learn/lessons/{body['lesson_id']}/complete").status_code == 200
    assert not locked()
