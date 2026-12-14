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
LOGIN_FAIL_WINDOW_MINUTES = 15  # 이 시간 안에 위 횟수만큼 실패하면 잠금
LOGIN_LOCK_MINUTES = 15       # 잠금 시간: 횟수를 채운 실패 시각부터 같은 아이디 로그인 차단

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


def lock_remaining(failures, now, limit=LOGIN_FAIL_LIMIT,
                   window=timedelta(minutes=LOGIN_FAIL_WINDOW_MINUTES), lock=timedelta(minutes=LOGIN_LOCK_MINUTES)):
    '''남은 잠금 시간(timedelta). 잠기지 않았으면 None

    - failures: 실패 시각 목록 (오래된 순)
    - 연속한 limit회 실패가 window 안에 들면, 그 마지막 실패(limit번째) 시각부터 lock 동안 잠금
    - 가장 오래된 실패가 window를 벗어나도 잠금 끝 시각까지는 유지 (최근 실패 횟수만 세면 일찍 풀림)
    - 잠긴 동안의 시도는 기록하지 않으므로(db.login) 잠금이 끝나면 다시 limit회 실패해야 잠김
    '''
    ends = [failures[i] + lock for i in range(limit - 1, len(failures))
            if failures[i] - failures[i - limit + 1] <= window]
    end = max(ends, default=None)
    return end - now if end and end > now else None


def lock_message(remaining):
    '''잠금 안내 문구. 남은 시간은 분 단위로 올림 (30초 남으면 1분)'''
    minutes = max(1, -(-int(remaining.total_seconds()) // 60))
    return f'로그인 실패가 많아 잠겼어요. {minutes}분 뒤에 다시 시도해 주세요'
