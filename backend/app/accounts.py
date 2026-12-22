'''가입·로그인·로그아웃·계정 정보·비밀번호 변경·회원탈퇴 (F-03, docs/tech_spec.md 6-4)

- POST /api/auth/signup: 닉네임·비밀번호 규칙 확인 → 대소문자 무시 중복 확인 → Argon2id 해시 저장 → 바로 로그인
- POST /api/auth/login: 시도 제한 확인 → 비밀번호 확인 → 정지·임시 비밀번호 만료 확인 → 새 세션
  - 응답의 must_change_password가 true면 임시 비밀번호 로그인 (화면이 POP-08 새 비밀번호 설정을 띄움)
  - 새 비밀번호를 정하기 전에는 다른 API가 403 PASSWORD_CHANGE_REQUIRED (app/auth.py)
- POST /api/auth/logout: 세션 삭제, 쿠키 삭제 (로그인하지 않았어도 204)
- GET /api/me/account: 로그인 여부, 닉네임, 가입일, 새 비밀번호 설정 필요 여부, 업종 선택 필요 여부 (비로그인도 호출 가능)
  - sector_required: 관심 업종(user_sector_prefs)을 아직 고르지 않은 회원이면 true (화면이 POP-12 업종 선택을 띄움, F-58)
- PUT /api/me/password: 현재 비밀번호 확인 → 새 비밀번호 저장 (계정 화면 POP-11, 임시 비밀번호 로그인 후 POP-08)
  - 새 비밀번호는 가입 규칙과 같고 현재 비밀번호와 같으면 422. 현재 비밀번호가 틀리면 400 WRONG_PASSWORD
  - 현재 비밀번호 실패도 로그인 시도 제한과 같이 셈 (같은 login_attempts, 같은 기준)
  - 성공하면 임시 비밀번호 표시를 지우고, 현재 세션은 유지하고 같은 회원의 다른 세션은 삭제 (다른 기기 로그아웃)
- DELETE /api/me: 회원탈퇴 (POP-03). users 행을 지우면 회원 테이블 행은 외래 키 ON DELETE CASCADE로 함께 삭제
  - 버그 제보·문항 신고는 남고 user_id만 NULL (ON DELETE SET NULL)
  - 떠나는 이유(reasons)나 의견(comment)을 보냈을 때만 withdrawal_surveys에 회원 ID 없이 1행 저장
  - 설문 저장과 회원 삭제는 한 트랜잭션. 성공하면 세션 쿠키도 지워 체험 모드로 돌아감

로그인 시도 제한 (login_attempts)
- 최근 15분 로그인 실패가 닉네임 기준 5회 또는 IP 기준 20회 이상이면 429 (가장 오래된 실패가 15분을 넘기면 다시 시도 가능)
- 실패만 기록. 성공하면 그 닉네임의 실패 기록 삭제
- 없는 닉네임도 같은 실패로 기록하고 같은 문구로 응답 (닉네임 존재 여부를 알려 주지 않음)
- IP: 접속한 주소(request.client.host). 접속 주소가 신뢰 프록시(TRUSTED_PROXIES, 예: nginx)면 X-Forwarded-For의 실제 클라이언트 주소
  - 프록시 뒤에서 접속 주소를 그대로 쓰면 모든 사용자가 같은 IP가 되어 IP 기준 제한이 전체 로그인을 막음
  - X-Forwarded-For를 오른쪽부터 보며 신뢰 프록시가 아닌 첫 주소를 사용. 클라이언트가 넣은 왼쪽 값(위조 가능)은 쓰지 않음
  - 신뢰 프록시가 아닌 곳에서 온 요청의 X-Forwarded-For는 무시
- 가입·로그인에 성공할 때 판단 기간(15분)이 지난 실패 기록과 만료된 세션(로그인·체험·개발용)을 함께 삭제 (purge_stale)
  - shortcut: expires_at·attempted_at 단독 인덱스가 없어 표 전체를 훑음, 행이 많아져 로그인이 느려지면 인덱스 추가
'''

import ipaddress
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.activity import KST, record_activity
from app.auth import (aware, clear_session_cookie, current_session, get_current_user_id, get_optional_user_id,
                      get_pending_user_id, now_utc,
                      start_session)
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import (LearnLesson, LoginAttempt, ServerSession, User, UserLearning, UserLessonProgress,
                        UserSectorPref, WithdrawalSurvey)
from app.passwords import (burn_verify_time, check_nickname, check_password, hash_password, needs_rehash,
                           verify_password)

FAIL_WINDOW = timedelta(minutes=15)
NICKNAME_FAIL_LIMIT = 5
IP_FAIL_LIMIT = 20

router = APIRouter(prefix='/api')


class Credentials(BaseModel):
    # 길이 규칙은 가입에서 확인. 여기서는 지나치게 긴 입력만 막음 (긴 비밀번호의 해시 계산 부담)
    nickname: str = Field(max_length=100)
    password: str = Field(max_length=200)


class LoginResult(BaseModel):
    nickname: str
    must_change_password: bool


class Account(BaseModel):
    logged_in: bool
    nickname: str | None
    joined_on: date | None  # 가입일 (한국 시간 기준)
    must_change_password: bool  # 임시 비밀번호로 로그인해 새 비밀번호를 정해야 하면 true (POP-08)
    sector_required: bool = False  # 관심 업종을 아직 고르지 않은 회원이면 true (POP-12)


WithdrawReason = Literal['too_hard', 'too_easy', 'no_time', 'not_useful', 'bugs', 'other_service', 'privacy', 'other']


class Withdrawal(BaseModel):
    reasons: list[WithdrawReason] = Field(default_factory=list, max_length=8)
    comment: str | None = Field(default=None, max_length=500)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


def parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def is_trusted_proxy(value: str) -> bool:
    ip = parse_ip(value)
    return ip is not None and any(ip in net for net in get_settings().trusted_proxies)


def client_ip(request: Request) -> str:
    '''로그인 시도 제한에 쓰는 클라이언트 IP (위 docstring의 IP 규칙)'''
    peer = request.client.host if request.client else 'unknown'
    if not is_trusted_proxy(peer):
        return peer
    forwarded = [v.strip() for h in request.headers.getlist('x-forwarded-for') for v in h.split(',') if v.strip()]
    for value in reversed(forwarded):
        if is_trusted_proxy(value):  # 프록시가 여러 단계면 다음 프록시가 넣은 값으로 넘어감
            continue
        ip = parse_ip(value)
        return str(ip) if ip is not None else peer  # 형식이 틀린 값은 쓰지 않고 프록시 주소로 셈
    return peer


def nickname_key(nickname: str) -> str:
    return nickname.lower()[:30]


def record_failure(db: Session, key: str, ip: str) -> None:
    db.add(LoginAttempt(nickname_key=key, ip=ip, attempted_at=now_utc()))
    db.commit()


def check_attempts(db: Session, key: str, ip: str) -> None:
    since = now_utc() - FAIL_WINDOW
    by_nickname = db.scalar(select(func.count()).select_from(LoginAttempt)
                            .where(LoginAttempt.nickname_key == key, LoginAttempt.attempted_at >= since))
    by_ip = db.scalar(select(func.count()).select_from(LoginAttempt)
                      .where(LoginAttempt.ip == ip, LoginAttempt.attempted_at >= since))
    if by_nickname >= NICKNAME_FAIL_LIMIT or by_ip >= IP_FAIL_LIMIT:
        raise AppError(429, 'RATE_LIMITED', '잠시 후 다시 시도해 주세요')


def purge_stale(db: Session) -> None:
    '''만료된 세션과 판단 기간이 지난 로그인 실패 기록 삭제 (커밋은 호출한 쪽에서)'''
    now = now_utc()
    # synchronize_session=False: 세션에 불러온 행과 시각 비교를 하지 않고 DB에서만 삭제 (SQLite는 시간대 없는 값을 돌려줌)
    db.execute(delete(ServerSession).where(ServerSession.expires_at <= now)
               .execution_options(synchronize_session=False))
    db.execute(delete(LoginAttempt).where(LoginAttempt.attempted_at < now - FAIL_WINDOW)
               .execution_options(synchronize_session=False))


def find_user(db: Session, nickname: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.nickname) == nickname.lower()))


@router.post('/auth/signup', response_model=LoginResult)
def signup(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    check_nickname(body.nickname)
    check_password(body.password)
    if find_user(db, body.nickname) is not None:
        raise AppError(409, 'NICKNAME_TAKEN', '이미 사용 중인 닉네임이에요')
    user = User(nickname=body.nickname, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # 같은 닉네임 가입이 동시에 들어온 경우
        db.rollback()
        raise AppError(409, 'NICKNAME_TAKEN', '이미 사용 중인 닉네임이에요')
    start_session(db, request, response, user.user_id)
    purge_stale(db)
    db.commit()
    record_activity(db, user.user_id)
    return LoginResult(nickname=user.nickname, must_change_password=False)


@router.post('/auth/login', response_model=LoginResult)
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    key, ip = nickname_key(body.nickname), client_ip(request)
    check_attempts(db, key, ip)
    user = find_user(db, body.nickname)
    if user is None:
        burn_verify_time(body.password)
    if user is None or not verify_password(user.password_hash, body.password):
        record_failure(db, key, ip)
        raise AppError(401, 'LOGIN_FAILED', '닉네임 또는 비밀번호가 맞지 않아요')
    # 아래 두 경우는 비밀번호가 맞았을 때만 알려 줌
    if user.status == 'suspended':
        raise AppError(403, 'ACCOUNT_SUSPENDED', '이용이 정지된 계정이에요')
    if user.must_change_password and user.temp_password_expires_at is not None \
            and aware(user.temp_password_expires_at) <= now_utc():
        raise AppError(401, 'TEMP_PASSWORD_EXPIRED', '임시 비밀번호 유효 시간이 지났어요. 다시 요청해 주세요')
    db.execute(delete(LoginAttempt).where(LoginAttempt.nickname_key == key))
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    start_session(db, request, response, user.user_id)
    purge_stale(db)
    db.commit()
    record_activity(db, user.user_id)
    return LoginResult(nickname=user.nickname, must_change_password=user.must_change_password)


@router.post('/auth/logout', status_code=204)
def logout(request: Request, db: Session = Depends(get_db)):
    row = current_session(request, db)
    if row is not None:
        db.delete(row)
        db.commit()
    out = Response(status_code=204)
    clear_session_cookie(out)
    return out


@router.get('/me/account', response_model=Account)
def account(user_id: int | None = Depends(get_optional_user_id), db: Session = Depends(get_db)):
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        return Account(logged_in=False, nickname=None, joined_on=None, must_change_password=False)
    return Account(logged_in=True, nickname=user.nickname, joined_on=aware(user.created_at).astimezone(KST).date(),
                   must_change_password=user.must_change_password,
                   sector_required=db.get(UserSectorPref, user.user_id) is None)


@router.put('/me/password', status_code=204)
def change_password(body: PasswordChange, request: Request, user_id: int = Depends(get_pending_user_id),
                    db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    key, ip = nickname_key(user.nickname), client_ip(request)
    check_attempts(db, key, ip)
    check_password(body.new_password)
    if not verify_password(user.password_hash, body.current_password):
        record_failure(db, key, ip)
        raise AppError(400, 'WRONG_PASSWORD', '현재 비밀번호가 맞지 않아요')
    if body.new_password == body.current_password:
        raise AppError(422, 'SAME_PASSWORD', '현재 비밀번호와 다른 비밀번호로 정해 주세요')
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.temp_password_expires_at = None
    db.execute(delete(LoginAttempt).where(LoginAttempt.nickname_key == key))
    # 현재 세션만 남기고 같은 회원의 다른 세션 삭제 (개발용 헤더 요청이면 현재 세션이 없어 모두 삭제)
    keep = current_session(request, db)
    others = delete(ServerSession).where(ServerSession.user_id == user_id)
    if keep is not None:
        others = others.where(ServerSession.session_id != keep.session_id)
    db.execute(others)
    db.commit()
    return Response(status_code=204)


def survey_of(db: Session, user: User, body: Withdrawal) -> WithdrawalSurvey | None:
    '''설문을 보냈으면 삭제 직전의 이용 일수·완료 레슨 수·수료 여부·마지막 챕터를 담은 익명 설문 행'''
    reasons = list(dict.fromkeys(body.reasons))  # 중복 제거, 보낸 순서 유지
    comment = (body.comment or '').strip() or None
    if not reasons and comment is None:
        return None
    done = (UserLessonProgress.user_id == user.user_id, UserLessonProgress.completed_at.is_not(None))
    lessons = db.scalar(select(func.count(func.distinct(UserLessonProgress.lesson_id))).where(*done))
    last = db.scalar(select(LearnLesson.chapter_no)
                     .join(UserLessonProgress, UserLessonProgress.lesson_id == LearnLesson.lesson_id)
                     .where(*done).order_by(UserLessonProgress.completed_at.desc()).limit(1))
    learning = db.get(UserLearning, user.user_id)
    joined = aware(user.created_at).astimezone(KST).date()
    return WithdrawalSurvey(reasons=reasons, comment=comment,
                            member_days=max((now_utc().astimezone(KST).date() - joined).days, 0),
                            lessons_completed=lessons,
                            course_completed=learning is not None and learning.completed_on is not None,
                            last_chapter=last)


@router.delete('/me', status_code=204)
def withdraw(body: Withdrawal | None = None, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    survey = survey_of(db, user, body or Withdrawal())
    if survey is not None:
        db.add(survey)
    db.flush()
    db.expunge_all()  # 세션에 남은 회원 객체가 삭제 뒤 다시 저장되지 않도록 비움
    # ORM delete 대신 SQL DELETE: 회원 테이블 행은 DB의 외래 키 규칙(CASCADE·SET NULL)이 지움
    db.execute(delete(User).where(User.user_id == user_id))
    db.commit()
    out = Response(status_code=204)
    clear_session_cookie(out)
    return out
