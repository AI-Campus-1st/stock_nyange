'''경험치·레벨·주간 목표 연속 달성 주 (F-38, docs/tech_spec.md 6-6)

경험치
- 단어 테스트 정답 1문제마다 10 (오답·건너뜀은 0). 같은 단어는 하루 1번만 기록에 반영하는 채점 규칙을 따름
- 레슨을 처음 완료하면 20 (테스트 문제가 없는 레슨 포함). 같은 레슨을 다시 완료 요청해도 다시 주지 않음
- 오늘의 뉴스와 관심 업종의 오늘의 문제를 모두 풀면 10 (맞힌 수와 무관, 카드 날짜마다 1번. app/news.py)
- 다시 보기는 경험치 없음

레벨
- 경험치 100마다 1레벨: 레벨 = 경험치 // 100 + 1
- 경험치 막대는 현재 레벨 안에서 쌓인 양 (경험치 % 100, 0~99)

연속 달성 주 (월~일 한 주에 오늘의 레슨 5일 이상 완료하면 그 주 달성)
- 오늘의 레슨을 완료해 이번 주 완료일이 5일이 되는 순간 갱신
  - 지난주도 달성했으면 +1, 아니면 1부터
  - 이번 주를 이미 달성했으면 바꾸지 않음
- 화면에 보여 줄 값: 마지막 달성 주가 이번 주나 지난주면 저장된 값, 그보다 오래됐으면 0 (끊김). 경험치·배지는 유지
'''

from datetime import date, timedelta

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import UserLearning

XP_CORRECT = 10
XP_LESSON = 20
XP_NEWS = 10
XP_PER_LEVEL = 100
WEEK_GOAL = 5


def level_of(xp: int) -> int:
    return xp // XP_PER_LEVEL + 1


def ensure_learning(db: Session, user_id: int) -> None:
    '''user_learning 행이 없으면 추가 (INSERT ... ON CONFLICT DO NOTHING: 동시 요청에도 중복 행 없음)'''
    insert = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
    db.execute(insert(UserLearning).values(user_id=user_id, badges=[]).on_conflict_do_nothing(index_elements=['user_id']))


def add_xp(db: Session, user_id: int, amount: int) -> None:
    '''경험치를 더하고 레벨을 다시 계산 (커밋은 호출한 쪽에서)

    - 읽고 더해서 쓰지 않고 UPDATE 한 문장(xp = xp + amount)으로 처리해 동시 요청에도 값을 잃지 않음
    '''
    if amount <= 0:
        return
    ensure_learning(db, user_id)
    new_xp = UserLearning.xp + amount
    db.execute(update(UserLearning).where(UserLearning.user_id == user_id)
               .values(xp=new_xp, level=new_xp // XP_PER_LEVEL + 1)  # //는 몫만 남기는 나눗셈
               .execution_options(synchronize_session='fetch'))  # 세션에 이미 불러온 행도 새 값으로 맞춤


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def update_streak(db: Session, user_id: int, today: date, done_days: int) -> None:
    '''오늘의 레슨 완료 직후 호출. done_days는 이번 주 오늘의 레슨 완료일 수 (이번 완료 포함, 커밋은 호출한 쪽에서)'''
    if done_days < WEEK_GOAL:
        return
    ensure_learning(db, user_id)
    row = db.get(UserLearning, user_id)
    monday = monday_of(today)
    if row.last_achieved_week == monday:
        return
    row.streak_weeks = row.streak_weeks + 1 if row.last_achieved_week == monday - timedelta(days=7) else 1
    row.last_achieved_week = monday


def current_streak(row: UserLearning | None, today: date) -> int:
    '''화면에 보여 줄 연속 달성 주: 지난주까지 이어져 있으면 저장된 값, 끊겼으면 0'''
    if row is None or row.last_achieved_week is None:
        return 0
    return row.streak_weeks if row.last_achieved_week >= monday_of(today) - timedelta(days=7) else 0
