'''현재 사용자 식별

- 세션 로그인(F-03)은 아직 미구현이라, 개발 모드(AUTH_MODE=dev)에서만 헤더로 사용자 지정
- 개발 모드: `X-Dev-User` 헤더의 닉네임으로 사용자를 찾고, 없으면 생성
  - 한글 닉네임은 퍼센트 인코딩해서 전송 (예: 냥이 → %EB%83%A5%EC%9D%B4)
- 운영 모드에서 개발용 인증을 쓰면 401. 세션 인증 구현 시 이 의존성만 교체
- 사용자를 확인할 때마다 활동일 기록 (app/activity.py)
'''

import re
from urllib.parse import unquote

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.activity import record_activity
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import User

DEV_NICKNAME = re.compile(r'^[0-9A-Za-z가-힣_]{2,20}$')
DEV_PASSWORD_PLACEHOLDER = '!dev-user-no-password'  # 해시가 아닌 표식. 이 값으로는 로그인 불가


def get_current_user_id(request: Request, db: Session = Depends(get_db)) -> int:
    settings = get_settings()
    if settings.auth_mode != 'dev' or settings.app_env == 'production':
        raise AppError(401, 'UNAUTHORIZED', '로그인이 필요해요')
    # 헤더에는 한글을 그대로 넣을 수 없어 프론트가 퍼센트 인코딩해서 보냄. 영문·숫자만 있으면 unquote 전후가 같음
    nickname = unquote(request.headers.get('X-Dev-User', ''))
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
    record_activity(db, user.user_id)
    return user.user_id
