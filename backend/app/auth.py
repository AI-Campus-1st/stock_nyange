'''현재 사용자 식별과 로그인 세션 (F-03, docs/tech_spec.md 6-4)

세션 로그인
- 로그인·가입하면 무작위 토큰을 HttpOnly 쿠키(sn_session)로 보내고, sessions 테이블에는 토큰의 SHA-256 해시만 저장
  - DB가 유출돼도 해시로는 쿠키를 만들 수 없음
- 로그인 세션은 마지막 요청 후 30일 유지. 요청이 오면 만료 시각과 쿠키를 연장
  - 요청마다 DB에 쓰지 않도록 마지막 연장 후 1시간이 지났을 때만 연장
- 로그인할 때마다 새 세션 ID 발급 (로그인 전 세션 ID를 이어 쓰는 세션 고정 공격 방지)
- 정지된 계정(users.status = suspended)의 세션은 지우고 403
- 임시 비밀번호로 로그인한 회원(users.must_change_password)은 새 비밀번호를 정할 때까지 403 PASSWORD_CHANGE_REQUIRED
  - 예외: 비밀번호 변경(get_pending_user_id)과 계정 정보·로그아웃(get_optional_user_id 또는 인증 없음)

개발 모드 (AUTH_MODE=dev, APP_ENV가 production이 아닐 때만)
- `X-Dev-User` 헤더가 있으면 그 닉네임의 사용자를 찾고, 없으면 생성
  - 한글 닉네임은 퍼센트 인코딩해서 전송 (예: 냥이 → %EB%83%A5%EC%9D%B4)
- 헤더가 없으면 세션 쿠키로 확인 (개발 모드에서도 가입·로그인 흐름 시험 가능)

요청 위조(CSRF) 방어
- 쿠키는 SameSite=Lax라 다른 사이트의 폼·이미지 요청에 붙지 않음
- 변경 요청(POST·PUT·PATCH·DELETE)에 Origin 헤더가 있으면 허용 주소(ALLOWED_ORIGINS)에서 온 요청만 허용
  - Vite 개발 서버와 nginx는 /api를 넘길 때 Host 헤더를 backend 주소로 바꾸므로 Host 비교 대신 허용 주소 목록 사용
  - ALLOWED_ORIGINS를 비우면 개발 환경에서만 Vite 개발 서버 주소(localhost:5173) 허용. 배포 시 서비스 주소 설정 필요

- 사용자를 확인할 때마다 활동일 기록 (app/activity.py)
'''

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.activity import record_activity
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import ServerSession, User

DEV_NICKNAME = re.compile(r'^[0-9A-Za-z가-힣_]{2,20}$')
DEV_PASSWORD_PLACEHOLDER = '!dev-user-no-password'  # 해시가 아닌 표식. 이 값으로는 로그인 불가

SESSION_COOKIE = 'sn_session'
SESSION_DAYS = 30
EXTEND_AFTER = timedelta(hours=1)
UNSAFE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: datetime) -> datetime:
    '''SQLite는 시간대 없는 값을 돌려주므로 UTC로 간주'''
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 24 * 3600, path='/', httponly=True,
                        samesite='lax', secure=get_settings().app_env == 'production')


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path='/', httponly=True, samesite='lax',
                           secure=get_settings().app_env == 'production')


def current_session(request: Request, db: Session) -> ServerSession | None:
    '''요청 쿠키의 세션 행 (만료 여부는 확인하지 않음)'''
    token = request.cookies.get(SESSION_COOKIE)
    return db.get(ServerSession, token_hash(token)) if token else None


def start_session(db: Session, request: Request, response: Response, user_id: int) -> None:
    '''로그인 세션 시작. 요청에 있던 이전 세션은 지우고 새 ID 발급 (커밋은 호출한 쪽에서)'''
    old = current_session(request, db)
    if old is not None:
        db.delete(old)
    token = secrets.token_urlsafe(32)
    now = now_utc()
    db.add(ServerSession(session_id=token_hash(token), user_id=user_id, data={}, created_at=now, last_seen_at=now,
                         expires_at=now + timedelta(days=SESSION_DAYS)))
    set_session_cookie(response, token)


def _dev_allowed() -> bool:
    settings = get_settings()
    return settings.auth_mode == 'dev' and settings.app_env != 'production'


def _dev_user_id(db: Session, header: str) -> int:
    # 헤더에는 한글을 그대로 넣을 수 없어 프론트가 퍼센트 인코딩해서 보냄. 영문·숫자만 있으면 unquote 전후가 같음
    nickname = unquote(header)
    if not DEV_NICKNAME.match(nickname):
        raise AppError(401, 'UNAUTHORIZED', '개발 모드: X-Dev-User 헤더에 닉네임(2~20자)을 넣어 주세요')
    user = db.scalar(select(User).where(User.nickname == nickname))
    if user is None:
        try:
            user = User(nickname=nickname, password_hash=DEV_PASSWORD_PLACEHOLDER)
            db.add(user)
            db.commit()
        except IntegrityError:
            # 첫 화면의 동시 요청이 같은 사용자를 함께 만들려 한 경우. 먼저 만든 행 사용
            db.rollback()
            user = db.scalar(select(User).where(User.nickname == nickname))
    return user.user_id


def _session_user_id(request: Request, response: Response, db: Session) -> int:
    row = current_session(request, db)
    if row is None or row.user_id is None:
        raise AppError(401, 'UNAUTHORIZED', '로그인이 필요해요')
    now = now_utc()
    if aware(row.expires_at) <= now:
        db.delete(row)
        db.commit()
        clear_session_cookie(response)
        raise AppError(401, 'UNAUTHORIZED', '로그인 시간이 지났어요. 다시 로그인해 주세요')
    user = db.get(User, row.user_id)
    if user.status == 'suspended':
        db.delete(row)
        db.commit()
        clear_session_cookie(response)
        raise AppError(403, 'ACCOUNT_SUSPENDED', '이용이 정지된 계정이에요')
    if now - aware(row.last_seen_at) >= EXTEND_AFTER:
        row.last_seen_at = now
        row.expires_at = now + timedelta(days=SESSION_DAYS)
        db.commit()
        set_session_cookie(response, request.cookies[SESSION_COOKIE])
    return user.user_id


def _resolve_user_id(request: Request, response: Response, db: Session, allow_pending: bool) -> int:
    '''allow_pending: 새 비밀번호 설정 전(임시 비밀번호 로그인)이어도 허용'''
    header = request.headers.get('X-Dev-User')
    if header is not None and _dev_allowed():
        user_id = _dev_user_id(db, header)
    elif _dev_allowed() and SESSION_COOKIE not in request.cookies:
        raise AppError(401, 'UNAUTHORIZED', '개발 모드: X-Dev-User 헤더에 닉네임(2~20자)을 넣거나 로그인해 주세요')
    else:
        user_id = _session_user_id(request, response, db)
    if not allow_pending and db.get(User, user_id).must_change_password:
        raise AppError(403, 'PASSWORD_CHANGE_REQUIRED', '새 비밀번호를 먼저 정해 주세요')
    record_activity(db, user_id)
    return user_id


def get_current_user_id(request: Request, response: Response, db: Session = Depends(get_db)) -> int:
    return _resolve_user_id(request, response, db, allow_pending=False)


def get_pending_user_id(request: Request, response: Response, db: Session = Depends(get_db)) -> int:
    '''비밀번호 변경 API 전용: 임시 비밀번호로 로그인해 새 비밀번호를 정하기 전에도 허용'''
    return _resolve_user_id(request, response, db, allow_pending=True)


def get_optional_user_id(request: Request, response: Response, db: Session = Depends(get_db)) -> int | None:
    '''로그인하지 않았거나 세션이 만료·정지됐으면 None (계정 화면처럼 비로그인도 쓰는 API). 새 비밀번호 설정 전이어도 회원으로 봄'''
    try:
        return _resolve_user_id(request, response, db, allow_pending=True)
    except AppError as e:
        if e.status_code in (401, 403):
            return None
        raise


def register_origin_check(app: FastAPI) -> None:
    '''변경 요청은 허용 주소에서 온 것만 허용. Origin이 없는 요청(앱 밖 도구·테스트)은 통과'''

    @app.middleware('http')
    async def _check_origin(request: Request, call_next):
        origin = request.headers.get('origin')
        if request.method in UNSAFE_METHODS and origin and origin.rstrip('/') not in get_settings().allowed_origins:
            return JSONResponse(status_code=403, content={'error': {'code': 'ORIGIN_NOT_ALLOWED',
                                                                    'message': '허용되지 않은 요청이에요'}})
        return await call_next(request)
