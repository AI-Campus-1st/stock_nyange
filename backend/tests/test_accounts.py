'''가입·로그인·로그아웃·계정 정보·비밀번호 변경·회원탈퇴와 세션 인증 테스트 (F-03)'''

from dataclasses import replace
from datetime import timedelta
from ipaddress import ip_network

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from sqlalchemy import func, select, text

from app import accounts
from app.accounts import client_ip
from app.auth import SESSION_COOKIE, now_utc, token_hash
from app.config import get_settings
from app.db import get_db
from app.main import app
from app.models import (BugReport, CoinLedger, LearnChapter, LearnLesson, LoginAttempt, RewardStockOption, ServerSession,
                        User, UserLearning, UserLessonProgress, UserMockHolding, UserWallet, UserWatchlist, UserWord,
                        UserWordAnswer, WithdrawalSurvey)
from app.passwords import hash_password
from app.store.service import award_coins

PASSWORD = 'nyang-pass-1'


@pytest.fixture
def web(db_session):
    '''개발용 헤더 없이 쿠키만 쓰는 클라이언트 (브라우저처럼 받은 쿠키를 다음 요청에 보냄)'''
    def _get_db():
        db = db_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def signup(web, nickname='냥이1', password=PASSWORD):
    return web.post('/api/auth/signup', json={'nickname': nickname, 'password': password})


def login(web, nickname='냥이1', password=PASSWORD):
    return web.post('/api/auth/login', json={'nickname': nickname, 'password': password})


def test_signup_logs_in_and_stores_hashes(web, db_session):
    r = signup(web)
    assert r.status_code == 200 and r.json() == {'nickname': '냥이1', 'must_change_password': False}
    token = web.cookies[SESSION_COOKIE]
    assert 'httponly' in r.headers['set-cookie'].lower() and 'samesite=lax' in r.headers['set-cookie'].lower()

    me = web.get('/api/me/account').json()
    assert me['logged_in'] and me['nickname'] == '냥이1' and me['joined_on']
    assert web.get('/api/me/wallet').status_code == 200  # 로그인이 필요한 API

    with db_session() as db:
        user = db.scalar(select(User).where(User.nickname == '냥이1'))
        assert user.password_hash.startswith('$argon2id$') and PASSWORD not in user.password_hash
        row = db.get(ServerSession, token_hash(token))  # DB에는 쿠키 값이 아니라 해시만 저장
        assert row.user_id == user.user_id and db.get(ServerSession, token) is None


@pytest.mark.parametrize('nickname, password, code', [
    ('a', PASSWORD, 'INVALID_NICKNAME'),             # 2자 미만
    ('냥이 1', PASSWORD, 'INVALID_NICKNAME'),         # 공백
    ('nyang-1', PASSWORD, 'INVALID_NICKNAME'),       # 밑줄 외 특수문자
    ('__', PASSWORD, 'INVALID_NICKNAME'),            # 밑줄만
    ('가' * 21, PASSWORD, 'INVALID_NICKNAME'),        # 20자 초과
    ('냥이1', 'short', 'INVALID_PASSWORD'),           # 8자 미만
    ('냥이1', 'x' * 65, 'INVALID_PASSWORD'),          # 64자 초과
])
def test_signup_rules(web, nickname, password, code):
    r = signup(web, nickname, password)
    assert r.status_code == 422 and r.json()['error']['code'] == code


@pytest.mark.parametrize('nickname', ['nyang_1', '_냥이', '냥_'])
def test_signup_allows_underscore(web, nickname):
    assert signup(web, nickname).status_code == 200


def test_nickname_duplicate_ignores_case(web):
    assert signup(web, 'Cat').status_code == 200
    r = signup(web, 'cat')
    assert r.status_code == 409 and r.json()['error']['message'] == '이미 사용 중인 닉네임이에요'


def test_login_logout(web, db_session):
    signup(web)
    web.post('/api/auth/logout')
    assert web.get('/api/me/account').json() == {'logged_in': False, 'nickname': None, 'joined_on': None,
                                                 'must_change_password': False, 'sector_required': False}
    assert web.get('/api/me/wallet').status_code == 401

    wrong = login(web, password='wrong-pass')
    assert wrong.status_code == 401 and wrong.json()['error']['message'] == '닉네임 또는 비밀번호가 맞지 않아요'
    ok = login(web, nickname='냥이1')
    assert ok.status_code == 200 and web.get('/api/me/wallet').status_code == 200

    token = web.cookies[SESSION_COOKIE]
    assert web.post('/api/auth/logout').status_code == 204
    with db_session() as db:
        assert db.get(ServerSession, token_hash(token)) is None  # 로그아웃하면 서버 세션도 삭제
    assert web.post('/api/auth/logout').status_code == 204  # 이미 로그아웃해도 204


def test_login_issues_new_session_id(web, db_session):
    '''로그인할 때 이전 세션을 지우고 새 ID 발급 (세션 고정 방지)'''
    signup(web)
    first = web.cookies[SESSION_COOKIE]
    login(web)
    second = web.cookies[SESSION_COOKIE]
    assert first != second
    with db_session() as db:
        assert db.get(ServerSession, token_hash(first)) is None
        assert db.get(ServerSession, token_hash(second)) is not None


def test_login_rate_limit_by_nickname(web, db_session):
    signup(web, 'Nyang1')
    web.post('/api/auth/logout')
    for _ in range(4):
        login(web, 'Nyang1', password='wrong-pass')
    assert login(web, 'Nyang1').status_code == 200  # 4회 실패 후 성공하면 실패 기록 삭제
    with db_session() as db:
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 0

    web.post('/api/auth/logout')
    for _ in range(5):
        assert login(web, 'nyang1', password='wrong-pass').status_code == 401  # 소문자로 실패
    blocked = login(web, 'Nyang1')  # 대소문자만 다른 닉네임도 같은 기준, 맞는 비밀번호여도 차단
    assert blocked.status_code == 429 and blocked.json()['error']['message'] == '잠시 후 다시 시도해 주세요'

    with db_session() as db:  # 15분이 지난 실패는 세지 않음
        for row in db.scalars(select(LoginAttempt)):
            row.attempted_at = now_utc() - timedelta(minutes=16)
        db.commit()
    assert login(web, 'Nyang1').status_code == 200


def test_login_purges_expired_sessions_and_old_failures(web, db_session):
    '''가입·로그인에 성공하면 만료된 세션과 15분이 지난 실패 기록 삭제'''
    now = now_utc()
    with db_session() as db:
        db.add_all([ServerSession(session_id='expired', user_id=None, data={}, expires_at=now - timedelta(seconds=1)),
                    ServerSession(session_id='alive', user_id=None, data={}, expires_at=now + timedelta(hours=1)),
                    LoginAttempt(nickname_key='old', ip='1.1.1.1', attempted_at=now - timedelta(minutes=16)),
                    LoginAttempt(nickname_key='recent', ip='1.1.1.1', attempted_at=now - timedelta(minutes=1))])
        db.commit()
    signup(web)
    with db_session() as db:
        assert db.get(ServerSession, 'expired') is None and db.get(ServerSession, 'alive') is not None
        assert db.get(ServerSession, token_hash(web.cookies[SESSION_COOKIE])) is not None  # 새 로그인 세션은 유지
        assert db.scalars(select(LoginAttempt.nickname_key)).all() == ['recent']
        db.get(ServerSession, token_hash(web.cookies[SESSION_COOKIE])).expires_at = now - timedelta(seconds=1)
        db.commit()
    assert login(web).status_code == 200  # 요청 쿠키의 세션이 만료됐어도 지우는 순서가 겹치지 않음


def test_login_rate_limit_by_ip(web):
    for i in range(20):  # 없는 닉네임 20개로 실패
        assert login(web, nickname=f'없는닉{i}').status_code == 401
    signup(web)
    web.post('/api/auth/logout')
    assert login(web).status_code == 429


@pytest.fixture
def trusted_proxy(monkeypatch):
    '''nginx 컨테이너 대역(172.18.0.0/16)을 신뢰 프록시로 지정 (TRUSTED_PROXIES)'''
    settings = replace(get_settings(), trusted_proxies=(ip_network('172.18.0.0/16'),))
    monkeypatch.setattr(accounts, 'get_settings', lambda: settings)


def request_from(peer, forwarded=None):
    headers = [(b'x-forwarded-for', forwarded.encode())] if forwarded else []
    return Request({'type': 'http', 'client': (peer, 50000), 'headers': headers})


@pytest.mark.parametrize('peer, forwarded, expected', [
    ('172.18.0.5', '203.0.113.7', '203.0.113.7'),  # nginx가 넣은 실제 클라이언트 주소
    ('172.18.0.5', '1.2.3.4, 203.0.113.7', '203.0.113.7'),  # 클라이언트가 넣은 왼쪽 값(위조 가능)은 무시
    ('172.18.0.5', '203.0.113.7, 172.18.0.9', '203.0.113.7'),  # 프록시 2단계
    ('172.18.0.5', None, '172.18.0.5'),  # 헤더가 없으면 프록시 주소
    ('172.18.0.5', 'not-an-ip', '172.18.0.5'),  # 형식이 틀린 값은 쓰지 않음
    ('198.51.100.2', '203.0.113.7', '198.51.100.2'),  # 신뢰 프록시가 아닌 곳에서 온 헤더는 무시
    ('testclient', '203.0.113.7', 'testclient'),
])
def test_client_ip_behind_trusted_proxy(trusted_proxy, peer, forwarded, expected):
    assert client_ip(request_from(peer, forwarded)) == expected


def test_client_ip_ignores_forwarded_without_trusted_proxy():
    '''TRUSTED_PROXIES를 비우면(기본) 헤더를 믿지 않고 접속 주소 사용'''
    assert client_ip(request_from('172.18.0.5', '203.0.113.7')) == '172.18.0.5'


def test_ip_limit_per_client_behind_proxy(db_session, trusted_proxy):
    '''nginx 뒤에서 한 클라이언트의 실패 20회가 다른 클라이언트의 로그인을 막지 않음'''
    def _get_db():
        db = db_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    try:
        nginx = TestClient(app, client=('172.18.0.5', 50000))  # 모든 요청이 nginx 주소에서 옴
        attacker, member = {'X-Forwarded-For': '203.0.113.7'}, {'X-Forwarded-For': '198.51.100.9'}
        for i in range(20):
            res = nginx.post('/api/auth/login', json={'nickname': f'없는닉{i}', 'password': 'wrong-pass'}, headers=attacker)
            assert res.status_code == 401
        res = nginx.post('/api/auth/login', json={'nickname': '없는닉', 'password': 'wrong-pass'}, headers=attacker)
        assert res.status_code == 429  # 실패한 클라이언트만 차단
        assert nginx.post('/api/auth/signup', json={'nickname': '냥이1', 'password': PASSWORD},
                          headers=member).status_code == 200
        nginx.post('/api/auth/logout', headers=member)
        res = nginx.post('/api/auth/login', json={'nickname': '냥이1', 'password': PASSWORD}, headers=member)
        assert res.status_code == 200
        with db_session() as db:
            assert set(db.scalars(select(LoginAttempt.ip))) == {'203.0.113.7'}
    finally:
        app.dependency_overrides.clear()


def test_suspended_and_temp_password(web, db_session):
    signup(web)
    with db_session() as db:
        user = db.scalar(select(User).where(User.nickname == '냥이1'))
        user.status = 'suspended'
        db.commit()
    assert web.get('/api/me/wallet').status_code == 403  # 로그인 중 정지되면 세션 삭제 후 403
    assert web.get('/api/me/account').json()['logged_in'] is False
    r = login(web)
    assert r.status_code == 403 and r.json()['error']['message'] == '이용이 정지된 계정이에요'
    assert login(web, password='wrong-pass').status_code == 401  # 비밀번호가 틀리면 정지 여부를 알리지 않음

    with db_session() as db:  # 관리자가 임시 비밀번호 발급 (admin_core/security.py와 같은 방식)
        user = db.scalar(select(User).where(User.nickname == '냥이1'))
        user.status, user.must_change_password = 'active', True
        user.password_hash = hash_password('temp-pass-9')
        user.temp_password_expires_at = now_utc() + timedelta(hours=24)
        db.commit()
    ok = login(web, password='temp-pass-9')
    assert ok.status_code == 200 and ok.json()['must_change_password'] is True

    with db_session() as db:
        user = db.scalar(select(User).where(User.nickname == '냥이1'))
        user.temp_password_expires_at = now_utc() - timedelta(minutes=1)
        db.commit()
    expired = login(web, password='temp-pass-9')
    assert expired.status_code == 401 and expired.json()['error']['code'] == 'TEMP_PASSWORD_EXPIRED'


def test_session_expiry_and_extension(web, db_session):
    signup(web)
    key = token_hash(web.cookies[SESSION_COOKIE])
    with db_session() as db:  # 마지막 연장 후 2시간 지남 → 요청 시 30일 연장
        row = db.get(ServerSession, key)
        row.last_seen_at = now_utc() - timedelta(hours=2)
        row.expires_at = now_utc() + timedelta(days=1)
        db.commit()
    r = web.get('/api/me/wallet')
    assert r.status_code == 200 and SESSION_COOKIE in r.headers.get('set-cookie', '')
    with db_session() as db:
        assert db.get(ServerSession, key).expires_at.date() >= (now_utc() + timedelta(days=29)).date()
        db.get(ServerSession, key).expires_at = now_utc() - timedelta(seconds=1)
        db.commit()
    expired = web.get('/api/me/wallet')
    assert expired.status_code == 401 and '다시 로그인' in expired.json()['error']['message']
    with db_session() as db:
        assert db.get(ServerSession, key) is None


def test_dev_user_cannot_log_in(client, web):
    '''개발용 헤더로 만든 사용자는 비밀번호 해시가 없어 로그인 불가'''
    client.get('/api/me/wallet')  # tester 생성
    assert login(web, nickname='tester', password='anything1').status_code == 401


def test_origin_check(web):
    other = web.post('/api/auth/signup', json={'nickname': '냥이1', 'password': PASSWORD},
                     headers={'Origin': 'https://evil.example'})
    assert other.status_code == 403 and other.json()['error']['code'] == 'ORIGIN_NOT_ALLOWED'
    dev = web.post('/api/auth/signup', json={'nickname': '냥이1', 'password': PASSWORD},
                   headers={'Origin': 'http://localhost:5173'})  # 개발 환경 기본 허용 주소 (Vite 개발 서버)
    assert dev.status_code == 200
    same = web.post('/api/auth/logout', headers={'Origin': 'http://127.0.0.1:5173/'})
    assert same.status_code == 204
    assert web.get('/api/me/account', headers={'Origin': 'https://evil.example'}).status_code == 200  # 조회는 통과


def change(web, current, new):
    return web.put('/api/me/password', json={'current_password': current, 'new_password': new})


def test_change_password(web, db_session):
    signup(web)
    token = web.cookies[SESSION_COOKIE]
    other = TestClient(app)  # 다른 기기에서 같은 계정으로 로그인
    login(other)
    other_token = other.cookies[SESSION_COOKIE]

    wrong = change(web, 'wrong-pass', 'new-pass-22')
    assert wrong.status_code == 400 and wrong.json()['error']['code'] == 'WRONG_PASSWORD'
    assert change(web, PASSWORD, 'short').json()['error']['code'] == 'INVALID_PASSWORD'
    assert change(web, PASSWORD, PASSWORD).json()['error']['code'] == 'SAME_PASSWORD'

    assert change(web, PASSWORD, 'new-pass-22').status_code == 204
    assert web.cookies[SESSION_COOKIE] == token and web.get('/api/me/wallet').status_code == 200  # 현재 기기는 유지
    with db_session() as db:
        assert db.get(ServerSession, token_hash(other_token)) is None  # 다른 기기 세션은 삭제
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 0  # 성공하면 실패 기록 삭제
    web.post('/api/auth/logout')
    assert login(web).status_code == 401
    assert login(web, password='new-pass-22').status_code == 200


def test_change_password_counts_failures(web):
    '''현재 비밀번호 실패도 로그인 시도 제한과 같이 셈 (로그인 상태에서 비밀번호 대입 방지)'''
    signup(web)
    for _ in range(5):
        assert change(web, 'wrong-pass', 'new-pass-22').status_code == 400
    assert change(web, PASSWORD, 'new-pass-22').status_code == 429


def test_temp_password_must_change_first(web, db_session):
    signup(web)
    with db_session() as db:  # 관리자가 임시 비밀번호 발급
        user = db.scalar(select(User).where(User.nickname == '냥이1'))
        user.must_change_password = True
        user.password_hash = hash_password('temp-pass-9')
        user.temp_password_expires_at = now_utc() + timedelta(hours=24)
        db.commit()
    web.post('/api/auth/logout')
    assert login(web, password='temp-pass-9').json()['must_change_password'] is True

    blocked = web.get('/api/me/wallet')
    assert blocked.status_code == 403 and blocked.json()['error']['code'] == 'PASSWORD_CHANGE_REQUIRED'
    assert web.get('/api/me/account').json()['must_change_password'] is True  # 계정 정보는 볼 수 있음

    assert change(web, 'temp-pass-9', 'new-pass-22').status_code == 204
    assert web.get('/api/me/wallet').status_code == 200
    with db_session() as db:
        user = db.scalar(select(User).where(User.nickname == '냥이1'))
        assert not user.must_change_password and user.temp_password_expires_at is None
    assert web.get('/api/me/account').json()['must_change_password'] is False


@pytest.fixture
def fk_on(db_session):
    '''SQLite는 외래 키 규칙을 기본으로 끄므로 켬 (PostgreSQL처럼 CASCADE·SET NULL 동작)'''
    with db_session() as db:
        db.execute(text('PRAGMA foreign_keys = ON'))


def withdraw(web, body=None):
    return web.request('DELETE', '/api/me', json=body)


def test_withdraw_deletes_account_and_keeps_reports(web, db_session, fk_on):
    signup(web)
    web.get('/api/me/wallet')  # 지갑 행 생성
    web.post('/api/bug-reports', json={'category': 'error', 'content': '화면이 멈춰요'})
    with db_session() as db:
        user_id = db.scalar(select(User.user_id).where(User.nickname == '냥이1'))
        db.add(LearnChapter(chapter_no=1, title='1장', required_for_completion=True))
        db.add(LearnLesson(lesson_id=1, chapter_no=1, seq=1, title='레슨', drafted_by='test', reviewed=True))
        db.add(UserLessonProgress(user_id=user_id, lesson_id=1, session_kind='today', learned_on=now_utc().date(),
                                  question_ids=[], completed_at=now_utc()))
        db.add(UserLearning(user_id=user_id, completed_on=now_utc().date()))
        db.commit()

    r = withdraw(web, {'reasons': ['too_hard', 'no_time', 'too_hard'], 'comment': '  어려워요  '})
    assert r.status_code == 204 and SESSION_COOKIE not in web.cookies  # 쿠키도 삭제 → 체험 모드
    assert web.get('/api/me/account').json()['logged_in'] is False
    with db_session() as db:
        assert db.get(User, user_id) is None
        for model in (ServerSession, UserWallet, UserLessonProgress, UserLearning):
            assert db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id)) == 0
        report = db.scalar(select(BugReport))
        assert report is not None and report.user_id is None  # 버그 제보는 남고 작성자만 NULL
        survey = db.scalar(select(WithdrawalSurvey))
        assert survey.reasons == ['too_hard', 'no_time'] and survey.comment == '어려워요'
        assert (survey.member_days, survey.lessons_completed, survey.course_completed, survey.last_chapter) == (0, 1, True, 1)
    assert login(web).status_code == 401  # 같은 닉네임으로 다시 로그인 불가
    assert signup(web).status_code == 200  # 같은 닉네임으로 다시 가입 가능


def test_withdraw_survey_is_optional(web, db_session, fk_on):
    signup(web)
    assert withdraw(web).status_code == 204  # 본문 없이
    signup(web, '냥이2')
    assert withdraw(web, {'reasons': [], 'comment': '   '}).status_code == 204  # 빈 설문
    with db_session() as db:
        assert db.scalar(select(func.count()).select_from(WithdrawalSurvey)) == 0
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_withdraw_rules(web):
    assert withdraw(web).status_code == 401  # 로그인 필요
    signup(web)
    assert withdraw(web, {'reasons': ['내용이 어려워요']}).status_code == 422  # 코드만 허용
    assert withdraw(web, {'comment': '가' * 501}).status_code == 422
    assert web.get('/api/me/account').json()['logged_in'] is True  # 거절되면 계정 유지


def test_withdraw_deletes_words_watchlist_and_rewards(web, db_session, fk_on):
    '''탈퇴하면 단어장·답안 기록·관심 종목·모의 계좌·코인 내역도 삭제. 다른 회원의 행은 유지 (T-23)'''
    tables = (UserWord, UserWordAnswer, UserWatchlist, UserMockHolding, CoinLedger)
    today = now_utc().date()
    signup(web, '냥이2')
    web.post('/api/auth/logout')
    signup(web)
    with db_session() as db:
        db.add(RewardStockOption(stock_code='005930', selection_rule='test'))
        db.flush()
        ids = {name: db.scalar(select(User.user_id).where(User.nickname == name)) for name in ('냥이1', '냥이2')}
        for uid in ids.values():
            db.add(UserWord(user_id=uid, term='코스피', category='주식·시장', learned_on=today))
            db.flush()
            db.add(UserWordAnswer(user_id=uid, term='코스피', category='주식·시장', solved_on=today, result='wrong'))
            db.add(UserWatchlist(user_id=uid, stock_code='005930', added_on=today))
            db.add(UserMockHolding(user_id=uid, stock_code='005930', granted_on=today, grant_amount=1000000,
                                   grant_price=70000, shares=14))
        db.commit()
        for uid in ids.values():
            award_coins(db, uid, 'lesson_complete', 'lesson:1')
        db.commit()

    def counts(uid):
        with db_session() as db:
            return [db.scalar(select(func.count()).select_from(m).where(m.user_id == uid)) for m in tables]

    assert counts(ids['냥이1']) == [1] * 5
    assert withdraw(web).status_code == 204
    assert counts(ids['냥이1']) == [0] * 5
    assert counts(ids['냥이2']) == [1] * 5
