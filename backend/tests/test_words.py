'''단어장 요약·목록·상세와 답안 기록 테스트'''

from datetime import timedelta

from sqlalchemy import select

from app.lessons import AnswerIn, grade
from app.models import UserWordAnswer
from app.words import list_words, summary, word_detail
from tests.test_lessons import DAY, WORDS, code_of, finish, start, user  # noqa: F401 (user는 픽스처)

NEXT = DAY + timedelta(days=1)


def first_day(db, user):
    '''1장 레슨 1: 코스피 오답, 주식 건너뜀, 나머지 정답'''
    lesson = start(db, user)
    answers = {'코스피': '2', '주식': None}
    for q in lesson.questions:
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id,
                                 answer=answers.get(q.term, '1')), DAY)
    return lesson


def terms(words):
    return [w.term for w in words.items]


def test_empty_summary(user, db_session):
    with db_session() as db:
        assert summary(db, user).model_dump() == {'learned': 0, 'correct': 0, 'retry': 0, 'untested': 0}
        words = list_words(db, user)  # 배우지 않은 단어만
        assert words.total == 9 and {w.status for w in words.items} == {'new'}
        assert terms(words)[:5] == WORDS[(1, 1)]  # 배울 순서


def test_summary_and_filters(user, db_session):
    with db_session() as db:
        finish(db, user, first_day(db, user), answer=None)  # 이미 답한 단어는 다시 기록하지 않음
        assert summary(db, user).model_dump() == {'learned': 5, 'correct': 3, 'retry': 2, 'untested': 0}
        retry = list_words(db, user, status='retry')
        assert terms(retry) == ['코스피', '주식']  # 레슨 카드 순서
        first = retry.items[0]
        assert (first.chapter_no, first.chapter_title, first.lesson_seq, first.wrong_count) == (1, '1장', 1, 1)
        assert first.explanation == '코스피 풀이'

        start(db, user, day=NEXT)  # 다음 날 레슨 2 단어 추가
        assert terms(list_words(db, user))[:3] == WORDS[(1, 2)]  # 최근 배운 순
        assert terms(list_words(db, user, sort='name'))[:2] == ['상장', '시가']
        assert [w.status for w in list_words(db, user, sort='name').items][-1] == 'new'  # 가나다순이어도 배운 단어가 먼저
        assert terms(list_words(db, user, q='코스')) == ['코스피', '코스닥']
        assert terms(list_words(db, user, q='%')) == []  # 특수 문자는 글자 그대로
        ch2 = list_words(db, user, chapter=2)
        assert (ch2.total, ch2.items[0].status, ch2.items[0].learned_on) == (1, 'new', None)
        assert terms(list_words(db, user, status='new')) == ['금리']
        assert terms(list_words(db, user, q='금')) == ['금리']  # 검색에도 배우지 않은 단어 포함
        assert list_words(db, user, status='untested').total == 3


def test_detail_history(user, db_session):
    with db_session() as db:
        lesson = first_day(db, user)
        q = next(q for q in lesson.questions if q.term == '코스피')
        grade(db, user, AnswerIn(lesson_id=lesson.lesson_id, question_id=q.question_id, answer='1'), DAY)  # 같은 날 다시 제출
        finish(db, user, lesson)
        retry = start(db, user, day=NEXT)
        for rq in retry.questions:
            grade(db, user, AnswerIn(lesson_id=retry.lesson_id, question_id=rq.question_id, answer='1'), NEXT)

        kospi = word_detail(db, user, '코스피', '주식·시장')
        assert [(h.solved_on, h.result) for h in kospi.history] == [(DAY, 'wrong'), (NEXT, 'correct')]
        assert (kospi.status, kospi.correct_count, kospi.wrong_count) == ('correct', 1, 1)
        assert kospi.related == ['관련'] and kospi.example is None
        skipped = word_detail(db, user, '주식', '주식·시장')
        assert skipped.history[0].result == 'skipped'
        assert word_detail(db, user, '종가', '주식·시장').history == []  # 문항이 없어 테스트 전

        rows = db.scalars(select(UserWordAnswer).where(UserWordAnswer.user_id == user)).all()
        assert len(rows) == 9  # 첫날 5단어 + 다음 날 다시 나온 2단어·새 단어 2개 (같은 날 다시 낸 답안은 기록 안 함)
        assert code_of(lambda: word_detail(db, user, '코스피', '금융·경제')) == 'WORD_NOT_FOUND'
        assert code_of(lambda: word_detail(db, user, '없는말', '주식·시장')) == 'WORD_NOT_FOUND'


def test_api_routes(client, user, db_session):
    with db_session() as db:
        first_day(db, user)
    assert client.get('/api/me/words/summary').json()['learned'] == 5  # {term} 경로보다 먼저 연결
    body = client.get('/api/me/words', params={'status': 'retry', 'q': ' 코스 '}).json()
    assert [i['term'] for i in body['items']] == ['코스피'] and body['total'] == 1
    detail = client.get('/api/me/words/코스피', params={'category': '주식·시장'}).json()
    assert detail['history'][0]['result'] == 'wrong'
    assert client.get('/api/me/words', params={'status': 'bad'}).status_code in (400, 422)
    assert client.get('/api/me/words/코스피', params={'category': '없음'}).json()['error']['code'] == 'WORD_NOT_FOUND'
