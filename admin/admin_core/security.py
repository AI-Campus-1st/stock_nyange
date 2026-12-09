'''비밀번호 해시·검증과 임시 비밀번호 생성

- 해시: Argon2id (argon2-cffi 기본값). 일반 회원(users)과 관리자(admin_users) 모두 같은 방식 (docs/tech_spec.md 11-1)
- 임시 비밀번호: 관리자가 회원의 비밀번호 분실 요청을 처리할 때 발급
  - 헷갈리는 글자(0·O, 1·l·I)를 뺀 영문 대소문자·숫자 12자, secrets 모듈로 생성
  - DB에는 해시만 저장하고 원문은 발급 화면에 한 번만 표시
  - 유효 시간이 지나면 로그인 불가. 로그인하면 새 비밀번호 설정을 강제 (users.must_change_password)
'''
import secrets
import string
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

TEMP_PASSWORD_LENGTH = 12
TEMP_PASSWORD_HOURS = 24
ADMIN_PASSWORD_MIN = 10
LOGIN_FAIL_LIMIT = 5          # 관리자 로그인 실패 허용 횟수
LOGIN_LOCK_MINUTES = 15       # 위 횟수를 넘으면 이 시간 동안 같은 아이디 로그인 차단

_AMBIGUOUS = set('0O1lI')
TEMP_ALPHABET = ''.join(c for c in string.ascii_letters + string.digits if c not in _AMBIGUOUS)

_hasher = PasswordHasher()


def hash_password(password):
    return _hasher.hash(password)


def verify_password(password_hash, password):
    '''해시와 입력 비밀번호가 맞으면 True. 해시 형식이 잘못돼도 예외 대신 False'''
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_temp_password(length=TEMP_PASSWORD_LENGTH):
    '''영문 대문자·소문자·숫자가 각각 1자 이상 들어간 임시 비밀번호'''
    while True:
        value = ''.join(secrets.choice(TEMP_ALPHABET) for _ in range(length))
        if any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value):
            return value


def temp_password_expiry(now=None, hours=TEMP_PASSWORD_HOURS):
    now = now or datetime.now(timezone.utc)
    return now + timedelta(hours=hours)


def admin_password_problem(password, password2):
    '''관리자 비밀번호 규칙 위반 사유. 문제없으면 None'''
    if password != password2:
        return '비밀번호 확인이 일치하지 않음'
    if len(password) < ADMIN_PASSWORD_MIN:
        return f'비밀번호는 {ADMIN_PASSWORD_MIN}자 이상'
    if password.isdigit() or password.isalpha():
        return '비밀번호에 영문과 숫자를 함께 사용'
    return None


def is_locked(recent_failures, limit=LOGIN_FAIL_LIMIT):
    '''최근 LOGIN_LOCK_MINUTES 동안의 실패 횟수로 로그인 차단 여부 판단'''
    return recent_failures >= limit
