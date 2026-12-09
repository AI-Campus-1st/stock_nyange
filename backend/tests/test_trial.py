'''체험 모드 레슨 테스트 (F-01, T-01·T-02)'''

from sqlalchemy import func, select

from app.auth import SESSION_COOKIE, token_hash
from app.models import ServerSession, UserLessonProgress, UserWord, UserWordAnswer
from tests.test_accounts import PASSWORD, signup, web  # noqa: F401 (web은 픽스처)
from tests.test_lessons import user  # noqa: F401 (user는 레슨·문항 픽스처)

START = ('/api/learn/lessons/today/start', {'kind': 'today'})


def start(web):
    return web.post(START[0], json=START[1])


def answer(web, lesson_id, question_id, value):
    return web.post('/api/learn/answers', json={'lesson_id': lesson_id, 'question_id': question_id, 'answer': value})


def play(web, right=3):
    '''체험 레슨을 시작해 앞 right문제는 맞히고(정답 1번) 나머지는 틀린 뒤 완료'''
    lesson = start(web).json()
    for i, q in enumerate(lesson['questions']):
        answer(web, lesson['lesson_id'], q['question_id'], '1' if i < right else '2')
    assert web.post(f"/api/learn/lessons/{lesson['lesson_id']}/complete").status_code == 200
    return lesson


def test_trial_lesson_kept_in_session_only(web, user, db_session):
    r = start(web)
    body = r.json()
    assert r.status_code == 200 and body['seq'] == 1 and body['chapter_no'] == 1 and len(body['questions']) == 5
    cookie = r.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'max-age' not in cookie  # 창을 닫으면 지워지는 쿠키
    assert start(web).json()['questions'] == body['questions']  # 마치기 전에는 같은 문제로 이어서

    q = body['questions'][0]
    first = answer(web, body['lesson_id'], q['question_id'], '1')
    assert first.json()['result'] == 'correct' and first.json()['explanation']
    answer(web, body['lesson_id'], q['question_id'], '2')  # 다시 제출해도 처음 결과 유지
    assert web.get('/api/learn/trial').json() is None  # 마치기 전에는 체험 기록 없음

    assert web.post(f"/api/learn/lessons/{body['lesson_id']}/complete").json()['xp_gained'] == 0
    record = web.get('/api/learn/trial').json()
    assert record['correct'] == 1 and record['total'] == 5 and record['words'] == ['코스피', '주식', '지수', '코스닥', '상장']

    with db_session() as db:  # DB 학습 테이블에는 쓰지 않음 (user 픽스처의 tester 외 기록 없음)
        for model in (UserLessonProgress, UserWord, UserWordAnswer):
            assert db.scalar(select(func.count()).select_from(model)) == 0
        row = db.get(ServerSession, token_hash(web.cookies[SESSION_COOKIE]))
        assert row.user_id is None and row.data['trial']['completed']


def test_trial_only_once(web, user):
    play(web)
    again = start(web)
    assert again.status_code == 403 and again.json()['error']['code'] == 'TRIAL_ALREADY_USED'


def test_trial_limits(web, user):
    assert web.post('/api/learn/lessons/next/start', json={'kind': 'extra'}).status_code == 401  # 추가 학습은 회원만
    assert web.get('/api/learn/lessons/1').status_code == 401  # 다시 보기도 회원만
    assert answer(web, 1, 1, '1').json()['error']['code'] == 'LESSON_NOT_STARTED'
    lesson = start(web).json()
    assert answer(web, lesson['lesson_id'], 999999, '1').status_code == 404


def test_trial_record_moves_to_login_session(web, user):
    play(web, right=4)
    assert signup(web).status_code == 200  # 가입하면 새 로그인 세션 (세션 ID 재발급)
    assert web.get('/api/learn/trial').json()['correct'] == 4  # 체험 기록은 새 세션으로 옮겨져 POP-02에서 사용


def test_member_lesson_unchanged(client, user):
    '''회원(개발용 헤더)은 지금처럼 DB에 기록되는 레슨'''
    body = client.post(START[0], json=START[1]).json()
    assert body['lesson_id'] and client.get('/api/learn/trial').json() is None
