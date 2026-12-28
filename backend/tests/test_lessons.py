'''레슨 시작·답안·다시 보기·학습 홈·챕터 목록 테스트'''

import random
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.errors import AppError
from app.learn import complete_lesson, latest_progress
from app.lessons import (AnswerIn, Progress, chapters, grade, learn_today, review_lesson, review_on, review_questions,
                         start_lesson, word_queue)
from app.models import (CoinLedger, Glossary, LearnChapter, LearnLesson, LearnLessonWord, LearnQuestion,
                        UserLearning, UserLessonProgress, UserWord, UserWordAnswer, WeeklyPoint)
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
    row = latest_progress(db, user, lesson.lesson_id)
    row.completed_at = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)  # 완료 API는 오늘 날짜로 계산하므로 직접 기록
    db.commit()


def finish_next(db, user, day, answer='1'):
    lesson = start(db, user, day=day)
    finish(db, user, lesson, day, answer)
    return lesson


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
        latest_progress(db, user, lesson.lesson_id).completed_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
        db.commit()
        third = start(db, user, key='next', kind='extra', day=nxt)  # 2장 첫 레슨, 남은 테스트 전 단어 출제
        assert third.chapter_no == 2
        assert [q.term for q in third.questions] == ['시가', '체결']  # 문항 없는 '종가'·'금리'는 건너뜀


def terms(items):
    return [x.term for x in items]


def test_cards_match_questions(user, db_session):
    '''카드는 출제 문항의 단어와 1:1. 다시 나온 문항의 카드도 나오고, 밀린 단어의 카드는 문항과 함께 다음 레슨에 나옴'''
    with db_session() as db:
        first = start(db, user)
        wrong = {q.question_id for q in first.questions[:4]}  # 코스피·주식·지수·코스닥 틀림
        for q in first.questions:
            grade(db, user, AnswerIn(lesson_id=first.lesson_id, question_id=q.question_id,
                                     answer='2' if q.question_id in wrong else '1'), DAY)
        finish(db, user, first)
        nxt = DAY + timedelta(days=1)

        home = learn_today(db, user, nxt).today_lesson  # 시작 전 미리보기 = 시작하면 나올 단어
        lesson = start(db, user, day=nxt)
        expected = ['코스피', '주식', '지수', '코스닥', '시가']
        assert terms(lesson.questions) == terms(lesson.words) == home.words == expected
        assert lesson.title == home.title == '·'.join(expected) and lesson.seq == home.seq == 2
        assert terms(start(db, user, day=nxt).words) == expected  # 이어서 해도 같은 카드
        finish(db, user, lesson, nxt)
        assert terms(review_lesson(db, user, lesson.lesson_id).words) == expected  # 다시 보기는 출제됐던 단어

        extra = learn_today(db, user, nxt).next_extra
        third = start(db, user, 'next', 'extra', nxt)
        assert terms(third.words) == terms(third.questions) == ['체결']  # 문항 없는 '종가'·'금리'는 카드도 없음
        assert extra.title == third.title == '체결'


def test_lesson_without_questions_keeps_own_cards(user, db_session):
    '''낼 문항이 하나도 없으면 레슨에 정해진 단어의 카드만 보여 줌 (이전 진행 기록의 빈 문항 목록도 같음)'''
    with db_session() as db:
        for q in db.scalars(select(LearnQuestion)):
            q.paused = True
        db.commit()
        assert learn_today(db, user, DAY).today_lesson.words == WORDS[(1, 1)]
        lesson = start(db, user)
        assert lesson.questions == [] and terms(lesson.words) == WORDS[(1, 1)]
        finish(db, user, lesson)
        assert terms(review_lesson(db, user, lesson.lesson_id).words) == WORDS[(1, 1)]


def test_unreviewed_served_but_rejected_excluded(user, db_session):
    '''단어 문항은 검수 완료 여부와 관계없이 출제. 검수 결과가 수정 필요·폐기인 문항은 제외'''
    with db_session() as db:
        results = {'코스피': None, '주식': 'revise', '지수': 'discard'}
        for q in db.scalars(select(LearnQuestion)):
            q.reviewed = False
            q.review_result = results.get(q.term)
        db.commit()
        lesson = start(db, user)
        assert terms(lesson.questions) == terms(lesson.words) == ['코스피', '코스닥', '상장']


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


def test_correct_words_reviewed_with_another_question(user, db_session):
    '''맞힌 단어는 5일 뒤 다른 문항으로 최대 2개. 틀리면 맞힐 때까지 다시 내고, 맞힌 뒤 다음 간격(15일)으로 넘어감'''
    with db_session() as db:
        first = start(db, user)
        finish(db, user, first)  # 5개 모두 맞힘
        assert learn_today(db, user, DAY + timedelta(days=4)).today_lesson.words == ['시가', '체결']

        day5 = DAY + timedelta(days=5)
        home = learn_today(db, user, day5).today_lesson
        lesson = start(db, user, day=day5)
        assert terms(lesson.questions) == terms(lesson.words) == home.words == ['코스피', '주식', '시가', '체결']
        assert not {q.question_id for q in lesson.questions} & {q.question_id for q in first.questions}
        assert not any(q.retry for q in lesson.questions)

        review = lesson.questions[0]
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=review.question_id, answer='2'), day5)  # 코스피 틀림
        finish(db, user, lesson, day5)  # 나머지는 맞힘
        day6 = day5 + timedelta(days=1)
        third = start(db, user, day=day6)
        assert terms(third.questions) == ['코스피', '지수', '코스닥']  # 틀린 복습 문항, 밀린 복습 2개
        assert third.questions[0].question_id == review.question_id
        assert [q.retry for q in third.questions] == [True, False, False]

        finish(db, user, third, day6)
        word = db.get(UserWord, (user, '코스피', CAT[1]))
        assert (word.status, word.correct_count, review_on(word)) == ('correct', 2, day6 + timedelta(days=15))


@pytest.mark.parametrize('correct_count, days', [(1, 5), (2, 15), (3, 30), (4, None)])
def test_review_interval_by_correct_count(user, db_session, correct_count, days):
    with db_session() as db:
        db.add(UserWord(user_id=user, term='코스피', category=CAT[1], learned_on=DAY, status='correct',
                        correct_count=correct_count, last_answered_on=DAY))
        db.commit()
        if days is None:
            assert word_queue(db, user, DAY + timedelta(days=365)) == []
        else:
            assert word_queue(db, user, DAY + timedelta(days=days - 1)) == []
            assert terms(word_queue(db, user, DAY + timedelta(days=days))) == ['코스피']


def test_review_question_candidates(user, db_session):
    '''낼 문항이 없는 단어는 복습 칸을 차지하지 않음. 문항을 모두 푼 단어는 마지막에 푼 문항을 피하고, 1개뿐이면 그대로'''
    with db_session() as db:
        finish(db, user, start(db, user))
        for q in db.scalars(select(LearnQuestion).where(LearnQuestion.term.in_(['코스피', '주식']))):
            q.paused = True
        for i, word in enumerate(db.scalars(select(UserWord)), 1):
            word.last_answered_on = DAY - timedelta(days=i)
        db.commit()
        day5 = DAY + timedelta(days=5)
        assert len(word_queue(db, user, day5)) == 2
        assert not {'코스피', '주식'} & set(terms(word_queue(db, user, day5)))

        word = db.get(UserWord, (user, '지수', CAT[1]))
        same = db.scalars(select(LearnQuestion).where(LearnQuestion.term == '지수')).all()
        solved = db.scalar(select(UserWordAnswer).where(UserWordAnswer.term == '지수')).question_id
        other = next(q for q in same if q.question_id != solved)
        db.add(UserWordAnswer(user_id=user, term='지수', category=CAT[1], solved_on=day5, question_id=other.question_id,
                              result='correct'))
        db.commit()
        assert [q.question_id for q in review_questions(db, word, same)] == [solved]
        assert review_questions(db, word, [other]) == [other]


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
        latest_progress(db, user, extra.lesson_id).completed_at = datetime(2026, 12, 9, tzinfo=timezone.utc)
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


def test_lessons_repeat_after_all_completed(user, db_session):
    '''모든 레슨을 마친 뒤에도 틀렸거나 배우지 않은 단어가 있으면 레슨이 하나씩 계속 나옴. 처음 기록은 그대로'''
    with db_session() as db:
        days = [DAY + timedelta(days=i) for i in range(6)]
        first = start(db, user, day=days[0])
        wrong = first.questions[2].question_id
        grade(db, user, AnswerIn(lesson_id=first.lesson_id, question_id=wrong, answer='2'), days[0])  # 지수 틀림
        finish(db, user, first, days[0])
        assert terms(finish_next(db, user, days[1]).words) == ['지수', '시가', '체결']
        finish_next(db, user, days[2], answer='2')  # 2장 레슨. 낼 문항이 없어 금리 카드만
        assert Progress(db, user).next_lesson() is None

        # 남은 단어가 없으면 나올 레슨 없음. 추가 학습 횟수도 0
        home = learn_today(db, user, days[2])
        assert (home.today_lesson.completed, home.extra_remaining, home.next_extra) == (True, 0, None)
        assert home.lessons_left is False
        # 오늘 틀린 단어가 있으면 내일 레슨이 나오므로 남은 레슨 있음
        today_wrong = db.get(UserWord, (user, '체결', CAT[1]))
        before = (today_wrong.status, today_wrong.last_wrong_on, today_wrong.retry_question_id)
        today_wrong.status, today_wrong.last_wrong_on = 'retry', days[2]
        db.commit()
        home = learn_today(db, user, days[2])
        assert (home.extra_remaining, home.lessons_left) == (0, True)
        today_wrong.status, today_wrong.last_wrong_on, today_wrong.retry_question_id = before
        db.commit()
        assert learn_today(db, user, days[3]).today_lesson is None
        assert code_of(lambda: start(db, user, day=days[3])) == 'ALL_LESSONS_DONE'

        # 테스트 전 단어와 틀린 단어가 생기면 그 단어가 든 레슨이 반복으로 나옴 (카드 = 문항)
        db.get(UserWord, (user, '체결', CAT[1])).status = 'untested'
        word = db.get(UserWord, (user, '주식', CAT[1]))
        word.status, word.last_wrong_on, word.retry_question_id = 'retry', days[2], first.questions[1].question_id
        db.commit()
        home = learn_today(db, user, days[3]).today_lesson
        assert (home.lesson_id, home.words, home.completed) == (first.lesson_id, ['주식', '체결'], False)
        again = start(db, user, day=days[3])
        assert terms(again.words) == terms(again.questions) == home.words
        assert start(db, user, day=days[3]).questions == again.questions  # 이어서
        assert start(db, user, day=days[4]).questions == again.questions  # 전날 마치지 않은 반복 레슨도 이어서

        answer_all(db, user, again, days[4], answer='2')
        coins = len(db.scalars(select(CoinLedger).where(CoinLedger.reason == 'lesson_complete')).all())
        done = complete_lesson(db, user, again.lesson_id, days[4])
        assert (done.xp_gained, done.unlocked_chapter) == (0, None) and 'lesson_complete' not in [c.reason for c in done.coins]
        assert len(db.scalars(select(CoinLedger).where(CoinLedger.reason == 'lesson_complete')).all()) == coins
        assert [(p.round_no, p.learned_on) for p in Progress(db, user).sessions if p.lesson_id == first.lesson_id] == [
            (1, days[0]), (2, days[4])]
        assert learn_today(db, user, days[4]).week.done_days == 4  # 반복 레슨을 마친 날도 학습일
        # 틀린 단어는 맞힐 때까지 계속, 복습할 날이 된 단어도 함께
        assert terms(start(db, user, day=days[5]).questions) == ['주식', '체결', '코스피', '코스닥']


def test_correct_lessons_folded(user, db_session):
    '''맞힌 레슨 = 카드 단어가 모두 맞힌 상태인 레슨. 새 단어가 없는 반복 레슨은 제외'''
    def correct(db):
        return [(x.seq, x.round_no, x.title) for c in chapters(db, user) for x in c.correct_lessons]

    with db_session() as db:
        first = start(db, user)
        grade(db, user, AnswerIn(lesson_id=first.lesson_id, question_id=first.questions[0].question_id, answer='2'), DAY)
        finish(db, user, first)  # 코스피만 틀림
        assert correct(db) == []
        finish_next(db, user, DAY + timedelta(days=1))  # 코스피를 다시 맞힘
        assert correct(db) == [(1, 1, '코스피·주식·지수·코스닥·상장'), (2, 1, '코스피·시가·체결')]

        # 반복 레슨 2개: 같은 단어만 나온 레슨은 제외, 처음 나온 단어가 있는 레슨은 포함
        same = first.questions[0].question_id
        new = LearnQuestion(purpose='word', chapter_no=1, term='종가', term_category=CAT[1], level='하수', qtype='meaning',
                            prompt='종가', choices=['a', 'b'], answer='1', explanation='해설')
        db.add(new)
        db.get(UserWord, (user, '종가', CAT[1])).status = 'correct'
        db.flush()
        for round_no, ids in ((2, [same]), (3, [same, new.question_id])):
            db.add(UserLessonProgress(user_id=user, lesson_id=first.lesson_id, round_no=round_no, session_kind='extra',
                                      learned_on=DAY, question_ids=ids, completed_at=datetime.now(timezone.utc)))
        db.commit()
        assert correct(db) == [(1, 1, '코스피·주식·지수·코스닥·상장'), (2, 1, '코스피·시가·체결'), (1, 3, '코스피·종가')]
        assert terms(review_lesson(db, user, first.lesson_id, 2).words) == ['코스피']
        assert terms(review_lesson(db, user, first.lesson_id).words) == ['코스피', '종가']  # 마지막 회차
        assert code_of(lambda: review_lesson(db, user, first.lesson_id, 9)) == 'LESSON_LOCKED'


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


def test_extra_start_is_recorded_and_uses_one_chance(user, db_session):
    '''추가 학습은 session_kind = 'extra'로 저장되고, 마치면 남은 횟수가 4회에서 3회로 줄어듦 (T-04)'''
    with db_session() as db:
        finish(db, user, start(db, user))
        assert learn_today(db, user, DAY).extra_remaining == 4
        extra = start(db, user, 'next', 'extra')
        assert latest_progress(db, user, extra.lesson_id).session_kind == 'extra'
        finish(db, user, extra)
        assert learn_today(db, user, DAY).extra_remaining == 3


def test_after_extra_limit_review_and_next_day_lesson_open(user, db_session):
    '''추가 학습 4회를 모두 써도 다시 보기는 가능하고, 다음 날 오늘의 레슨이 열림 (T-05)'''
    with db_session() as db:
        first = start(db, user)
        finish(db, user, first)
        for i in range(4):
            db.add(UserLessonProgress(user_id=user, lesson_id=1000 + i, session_kind='extra', learned_on=DAY,
                                      question_ids=[], completed_at=datetime(2026, 12, 9, tzinfo=timezone.utc)))
        db.commit()
        assert code_of(lambda: start(db, user, 'next', 'extra')) == 'EXTRA_LIMIT_REACHED'
        assert terms(review_lesson(db, user, first.lesson_id).words) == WORDS[(1, 1)]
        nxt = start(db, user, day=DAY + timedelta(days=1))
        assert (nxt.seq, nxt.kind) == (2, 'today')


def test_word_missed_today_not_in_same_day_extra(user, db_session):
    '''오늘 틀린 단어는 같은 날 추가 학습에 나오지 않고 다음 날부터 나옴 (T-09)'''
    with db_session() as db:
        first = start(db, user)
        finish(db, user, first, answer='2')  # 5개 모두 틀림
        extra = start(db, user, 'next', 'extra')
        assert terms(extra.questions) == ['시가', '체결'] and not any(q.retry for q in extra.questions)
        assert set(terms(word_queue(db, user, DAY))).isdisjoint(WORDS[(1, 1)])
        assert terms(word_queue(db, user, DAY + timedelta(days=1)))[:5] == WORDS[(1, 1)]


def test_graduated_flag_with_repeat_lesson(user, db_session):
    '''수료 사용자의 학습 홈은 graduated = true와 함께 반복 레슨을 오늘의 레슨으로 응답 (T-14)'''
    with db_session() as db:
        for i in range(3):  # 1·2장 레슨 3개를 하루에 하나씩 모두 완료
            finish_next(db, user, DAY + timedelta(days=i))
        assert learn_today(db, user, DAY + timedelta(days=2)).graduated is False  # 수료일 기록 전
        row = db.get(UserLearning, user) or UserLearning(user_id=user, badges=[])
        row.completed_on = DAY + timedelta(days=2)
        db.add(row)
        word = db.get(UserWord, (user, '주식', CAT[1]))
        word.status, word.last_wrong_on = 'retry', DAY + timedelta(days=2)
        db.commit()
        home = learn_today(db, user, DAY + timedelta(days=3))
        assert home.graduated is True
        assert '주식' in home.today_lesson.words and home.today_lesson.completed is False


def test_resumed_question_served_again(user, db_session):
    '''출제 중지한 문항을 재개하면(paused = False) 중지 전처럼 다시 출제 (T-47)'''
    with db_session() as db:
        questions = db.scalars(select(LearnQuestion).where(LearnQuestion.term == '코스피')).all()
        for q in questions:
            q.paused = True
        db.commit()
        assert '코스피' not in learn_today(db, user, DAY).today_lesson.words
        for q in questions:
            q.paused = False
        db.commit()
        assert '코스피' in terms(start(db, user).questions)
