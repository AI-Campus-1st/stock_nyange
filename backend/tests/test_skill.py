'''사용자 점수·문항 점수, 단어 문항 선택 테스트 (docs/quiz/term_difficulty.md 4-3, 4-4, 5-1)'''

import random
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.learn import complete_lesson
from app.lessons import AnswerIn, grade
from app.models import Glossary, LearnQuestion, LearnQuestionStats, UserSkill, UserWord
from app.skill import choose, expected, question_ratings
from tests.test_accounts import signup, web  # noqa: F401 (web은 픽스처)
from tests.test_challenge import finish_chapter, seeded  # noqa: F401 (seeded는 픽스처)
from tests.test_lessons import DAY, answer_all, start, user  # noqa: F401 (user는 레슨·문항 픽스처)
from tests.test_trial import play

NEXT = DAY + timedelta(days=1)


def skill_of(db, user_id):
    row = db.get(UserSkill, user_id, populate_existing=True)
    return row and (float(row.rating), row.n_answers, row.initialized_at is not None)


def stats(db):
    return {s.question_id: (float(s.rating), s.n_answers, s.n_correct) for s in db.scalars(select(LearnQuestionStats))}


def first_lesson(db, user_id, right):
    '''첫 레슨에서 right문제를 맞히고 나머지는 건너뛴 뒤 완료'''
    lesson = start(db, user_id)
    for i, q in enumerate(lesson.questions):
        grade(db, user_id, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id,
                                    answer='1' if i < right else None), DAY)
    assert skill_of(db, user_id) is None  # 평가를 마치기 전에는 점수 없음
    complete_lesson(db, user_id, lesson.lesson_id, DAY)
    return lesson


@pytest.mark.parametrize('right, rating', [(5, 1150), (4, 1050), (3, 1000), (2, 900), (0, 900)])
def test_first_lesson_sets_rating(user, db_session, right, rating):
    with db_session() as db:
        lesson = first_lesson(db, user, right)
        assert skill_of(db, user) == (rating, 0, True)
        assert stats(db) == {}  # 첫 레슨 평가 답안은 문항 점수에도 반영하지 않음
        complete_lesson(db, user, lesson.lesson_id, DAY)  # 다시 완료해도 그대로
        assert skill_of(db, user) == (rating, 0, True)


def test_first_lesson_counts_first_answers(user, db_session):
    '''첫 레슨을 마치지 않고 다음 날 다시 풀면 문항별 첫 답안으로 계산'''
    with db_session() as db:
        lesson = start(db, user)
        answer_all(db, user, lesson, DAY, '2')
        answer_all(db, user, start(db, user, day=NEXT), NEXT, '1')
        complete_lesson(db, user, lesson.lesson_id, NEXT)
        assert skill_of(db, user) == (900, 0, True)


def test_first_answers_update_both_ratings_once(user, db_session):
    with db_session() as db:
        first_lesson(db, user, 4)  # 1050점, 1문제는 다음 날 다시 나옴
        db.execute(update(Glossary).where(Glossary.term == '시가').values(difficulty='하'))
        db.commit()
        lesson = start(db, user, day=NEXT)
        retry, siga, chegyeol = lesson.questions
        assert retry.retry and (siga.term, chegyeol.term) == ('시가', '체결')

        def answer(q, value, day=NEXT):
            grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id, answer=value), day)

        answer(retry, '1')
        assert skill_of(db, user) == (1050, 0, True) and stats(db) == {}  # 다시 나온 문항은 반영하지 않음

        answer(siga, '1')  # 하 × 하수 = 800
        p = expected(1050, 800)
        after = round(1050 + 40 * (1 - p), 2)
        assert skill_of(db, user) == (after, 1, True)
        assert stats(db) == {siga.question_id: (round(800 - 16 * (1 - p), 2), 1, 1)}

        answer(chegyeol, None)  # 용어 난이도 미지정은 중으로 계산: 중 × 하수 = 900, 건너뛰기는 오답과 같음
        p = expected(after, 900)
        assert skill_of(db, user) == (round(after - 40 * p, 2), 2, True)
        assert stats(db)[chegyeol.question_id] == (round(900 + 16 * p, 2), 1, 0)

        before = skill_of(db, user), stats(db)
        answer(siga, '2')  # 같은 날 다시 제출
        answer(chegyeol, '1', NEXT + timedelta(days=1))  # 다음 날 다시 풀기
        assert (skill_of(db, user), stats(db)) == before


def test_k_is_smaller_after_20_answers(user, db_session):
    with db_session() as db:
        first_lesson(db, user, 5)
        db.get(UserSkill, user).n_answers = 20
        db.commit()
        lesson = start(db, user, day=NEXT)
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=lesson.questions[0].question_id, answer='2'), NEXT)
        assert skill_of(db, user) == (round(1150 - 20 * expected(1150, 900), 2), 21, True)


def question(qid, level):
    return LearnQuestion(question_id=qid, purpose='word', level=level)


def picks(questions, ratings, rating):
    return {choose(questions, ratings, rating, random.Random(i)).question_id for i in range(60)}


def test_choose_closest_to_target():
    qs = [question(1, '하수'), question(2, '하수'), question(3, '중수'), question(4, '중수')]
    ratings = {1: 800, 2: 810, 3: 1000, 4: 1200}
    assert picks(qs, ratings, 1000) == {1, 2}  # P 0.76, 0.75
    assert picks(qs, ratings, 1200) == {3}  # P 0.76. 하수는 0.91, 4번은 0.5
    assert picks(qs, ratings, 1500) == {4}  # 목표보다 모두 쉬우면 가장 어려운 문항
    assert picks(qs[:2], {1: 800, 2: 1200}, 1000) == {1, 2}  # 하수 문항만 있는 단어는 무작위


def test_lesson_uses_user_rating(user, db_session):
    '''같은 단어라도 사용자 점수에 따라 하수·중수 문항을 나눠 출제'''
    with db_session() as db:
        db.execute(update(LearnQuestion).where(LearnQuestion.prompt.like('%-2')).values(level='중수'))
        db.execute(update(Glossary).values(difficulty='하'))
        db.commit()
        lesson = first_lesson(db, user, 5)
        assert {q.level for q in lesson.questions} == {'하수'}  # 기본 점수 1000
        db.get(UserSkill, user).rating = 1200
        db.commit()
        assert {q.level for q in start(db, user, day=NEXT).questions} == {'중수'}


def test_question_initial_rating(user, db_session):
    with db_session() as db:
        for term, level in (('코스피', '하'), ('주식', '상')):
            db.execute(update(Glossary).where(Glossary.term == term).values(difficulty=level))
        db.commit()
        challenge = lambda qid, prereq: LearnQuestion(question_id=qid, purpose='challenge', level='고수', prereq_terms=prereq)
        qs = [challenge(901, ['코스피']), challenge(902, ['코스피', '주식']), challenge(903, None), challenge(904, ['없는말'])]
        assert question_ratings(db, qs) == {901: 1200, 902: 1400, 903: 1300, 904: 1300}


def test_challenge_counts_first_attempt(client, db_session, seeded):
    finish_chapter(db_session, seeded, 1)  # 점수 행 없이 레슨을 마친 회원은 1000에서 시작
    for answer in ('1', '2'):  # 틀린 뒤 다시 풀어 맞힘
        client.post('/api/challenge/answers', json={'question_id': seeded['q1'], 'answer': answer})
    p = expected(1000, 1300)
    with db_session() as db:
        assert skill_of(db, seeded['user']) == (round(1000 - 40 * p, 2), 1, False)
        assert stats(db) == {seeded['q1']: (round(1300 + 16 * p, 2), 1, 0)}


def test_trial_import_sets_rating(web, user, db_session):
    play(web, right=4)
    signup(web)
    assert web.post('/api/me/import-session').json()['imported']
    with db_session() as db:
        member = db.scalar(select(UserWord.user_id).limit(1))
        assert skill_of(db, member) == (1050, 0, True)
        assert stats(db) == {}
