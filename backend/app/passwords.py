'''비밀번호 해시와 닉네임·비밀번호 규칙 (F-03, docs/tech_spec.md 6-4)

- 해시: Argon2id (argon2-cffi 기본값). 관리자 웹(admin/admin_core/security.py)과 같은 방식이라 관리자가 발급한 임시 비밀번호도 같은 함수로 검증
- 닉네임: 2~20자 한글·영문·숫자·밑줄(_), 밑줄만으로는 불가 (공백·다른 특수문자 불가). 중복은 영문 대소문자를 구분하지 않고 판정
- 비밀번호: 8~64자, 조합 규칙 없음
'''

import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.errors import AppError

NICKNAME = re.compile(r'^(?=.*[0-9A-Za-z가-힣])[0-9A-Za-z가-힣_]{2,20}$')  # (?=...): 밑줄 아닌 글자 1자 이상
PASSWORD_MIN, PASSWORD_MAX = 8, 64

_hasher = PasswordHasher()
# 없는 닉네임으로 로그인할 때도 해시 검증 1번만큼 시간을 써서, 응답 시간으로 닉네임 존재 여부를 알 수 없게 함
_DUMMY_HASH = _hasher.hash('dummy-password-for-timing')


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    '''비밀번호가 맞으면 True. 해시 형식이 아닌 값(개발용 사용자 표식 등)은 False'''
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def burn_verify_time(password: str) -> None:
    '''없는 닉네임의 로그인 시도에서 호출 (결과는 버림)'''
    verify_password(_DUMMY_HASH, password)


def needs_rehash(password_hash: str) -> bool:
    '''해시 설정이 바뀐 뒤 예전 설정으로 만든 해시면 True (로그인 성공 시 새 설정으로 다시 저장)'''
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def check_nickname(nickname: str) -> None:
    if not NICKNAME.match(nickname):
        raise AppError(422, 'INVALID_NICKNAME', '닉네임은 한글·영문·숫자·밑줄(_) 2~20자로 정해 주세요')


def check_password(password: str) -> None:
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise AppError(422, 'INVALID_PASSWORD', f'비밀번호는 {PASSWORD_MIN}~{PASSWORD_MAX}자로 정해 주세요')
