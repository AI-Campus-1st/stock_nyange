'''챗봇 상태: 세션 대화 맥락(F-19, F-25), 문제 풀이 중 잠금, 하루 요청 수

- 대화와 잠금은 요청 쿠키의 로그인 세션(sessions.data)에 보관. 로그아웃하거나 세션이 만료되면 함께 사라짐
  - 기기(브라우저)마다 로그인 세션이 따로라 대화와 잠금도 기기별
  - 로그인 세션의 만료 시각 연장은 app/auth.py가 처리
- 로그인 세션이 없는 요청(개발 모드 X-Dev-User 헤더, 테스트)은 회원별 고정 개발용 세션 사용
- 문제 풀이 잠금: 레슨 시작·도전 세트 조회 때 lock_for_quiz, 레슨 완료·세트 마지막 문항 답안 때 unlock_quiz 호출 (app/lessons.py, app/learn.py, app/challenge.py).
  잠금은 QUIZ_LOCK_MINUTES 뒤 자동으로 풀려, 중간에 나간 경우에도 계속 막히지 않음
'''

import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import current_session
from app.models import LlmUsage, ServerSession

KST = timezone(timedelta(hours=9))
HISTORY_TURNS = 20          # 세션에 보관하는 최근 대화 수 (화면 표시용)
CONTEXT_TURNS = 3           # LLM에 함께 보내는 최근 대화 수 (맥락 유지용)
DEV_SESSION_HOURS = 12
QUIZ_LOCK_MINUTES = 30


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    '''SQLite는 시간대 정보를 버리므로 UTC로 간주'''
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def session_key_for(user_id: int) -> str:
    '''개발용 세션 ID (회원별 고정값의 SHA-256). 로그인 세션이 없는 요청에서만 사용'''
    return hashlib.sha256(f'dev-user-session:{user_id}'.encode()).hexdigest()


def load_session(db: Session, request: Request | None, user_id: int) -> ServerSession:
    '''이 회원의 로그인 세션. 없으면 개발용 세션을 찾거나 만들고 만료 시각 연장 (만료됐으면 대화를 비우고 다시 시작)
    - 로그인 세션의 유효성(만료·정지)은 같은 요청의 인증 의존성이 이미 확인
    '''
    row = current_session(request, db) if request is not None else None
    if row is not None and row.user_id == user_id:
        return row
    key = session_key_for(user_id)
    now = now_utc()
    row = db.get(ServerSession, key)
    if row is None:
        row = ServerSession(session_id=key, user_id=user_id, data={}, expires_at=now + timedelta(hours=DEV_SESSION_HOURS))
        db.add(row)
        try:
            db.flush()
        except IntegrityError:  # 같은 회원의 동시 요청이 먼저 만든 경우
            db.rollback()
            row = db.get(ServerSession, key)
    elif _aware(row.expires_at) <= now:
        row.data = {}
    row.last_seen_at = now
    row.expires_at = now + timedelta(hours=DEV_SESSION_HOURS)
    return row


def history(row: ServerSession) -> list[dict]:
    return list(row.data.get('chat', []))


def append_turn(row: ServerSession, turn: dict) -> None:
    # JSON 열은 내부 값만 바꾸면 변경으로 감지되지 않으므로 새 dict를 할당
    row.data = {**row.data, 'chat': (history(row) + [turn])[-HISTORY_TURNS:]}


def context_messages(row: ServerSession) -> list[dict]:
    '''최근 대화를 LLM 메시지 형식으로 (질문·답변 문장만, 출처 카드·회원 정보 제외)'''
    messages = []
    for turn in history(row)[-CONTEXT_TURNS:]:
        messages.append({'role': 'user', 'content': turn['question']})
        messages.append({'role': 'assistant', 'content': turn['answer']})
    return messages


def quiz_locked(row: ServerSession) -> bool:
    until = row.data.get('quiz_lock_until')
    return bool(until) and datetime.fromisoformat(until) > now_utc()


def lock_for_quiz(db: Session, request: Request | None, user_id: int, minutes: int = QUIZ_LOCK_MINUTES) -> None:
    row = load_session(db, request, user_id)
    row.data = {**row.data, 'quiz_lock_until': (now_utc() + timedelta(minutes=minutes)).isoformat()}
    db.commit()


def unlock_quiz(db: Session, request: Request | None, user_id: int) -> None:
    row = load_session(db, request, user_id)
    row.data = {k: v for k, v in row.data.items() if k != 'quiz_lock_until'}
    db.commit()


def take_daily_quota(db: Session, user_id: int, limit: int) -> int | None:
    '''오늘 요청 수를 1 늘리고 남은 횟수 반환. 이미 한도면 늘리지 않고 None'''
    key, today = f'user:{user_id}', datetime.now(KST).date()
    usage = db.scalar(select(LlmUsage).where(LlmUsage.usage_key == key, LlmUsage.usage_date == today).with_for_update())
    if usage is None:
        usage = LlmUsage(usage_key=key, usage_date=today, request_count=0)
        db.add(usage)
    if usage.request_count >= limit:
        return None
    usage.request_count += 1
    return limit - usage.request_count
