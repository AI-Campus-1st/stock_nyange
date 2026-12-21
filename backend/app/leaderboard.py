'''주간 리더보드: 학습 탭 활동 점수(learn)·도전 탭 점수(challenge) (Issue #487)

점수
- 학습(learn): 단어 테스트 정답 1문제당 1점 (기록에 반영된 정답, app.lessons.grade)
  - 월~일 7일 모두 오늘의 레슨을 완료하면 +10점 (app.learn.complete_lesson)
- 도전(challenge): 도전 문항 정답 1문제당 1점 (app.challenge.grade_challenge)
- 같은 문항은 한 주에 한 번만 셈 (weekly_points 기본 키)
- 주는 월요일 0시 ~ 일요일 24시(한국 시간). 주가 바뀌면 week_start가 달라져 0점부터 다시 시작

순위 (GET /api/leaderboard/{board})
- 그 주 점수 합 내림차순. 같으면 마지막 점수를 먼저 얻은 사람(그 점수에 먼저 도달)이 위, 그래도 같으면 가입 순
- 정지(suspended) 회원은 빼고 순위를 매김
- 상위 10명과 내 순위(점수가 없으면 null)

보상 (학습만)
- 지난주 1·2·3등에게 shared/store_items.json rank_rewards 코인 (50·30·15) 지급
- 매주 월요일 0시(KST) cron이 `python -m app.leaderboard` 실행 (pipeline/crontab.example)
- 같은 주는 한 번만 지급 (coin_ledger 사유 weekly_rank, 참조 learn:그 주 월요일)
'''

from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.models import User, WeeklyPoint
from app.store import catalog
from app.store.service import award_coins, grant_badges
from app.xp import monday_of

router = APIRouter(prefix='/api')
KST = timezone(timedelta(hours=9))
TOP = 10
WEEK_BONUS = 10  # 7일 모두 오늘의 레슨 완료


def add_point(db: Session, user_id: int, board: str, ref_key: str, day: date, points: int = 1) -> None:
    '''그 주에 같은 참조로 받은 점수가 없으면 1행 추가 (커밋은 호출한 쪽에서)'''
    week = monday_of(day)
    if db.get(WeeklyPoint, (user_id, board, week, ref_key)) is None:
        db.add(WeeklyPoint(user_id=user_id, board=board, week_start=week, ref_key=ref_key, points=points))


def ranking(db: Session, board: str, week: date) -> list[tuple[int, str, int]]:
    '''그 주 (user_id, 닉네임, 점수)를 순위 순서로

    shortcut: 그 주 참여자 전체를 읽어 순위를 셈. 주간 참여자가 수만 명을 넘으면 SQL 창 함수(rank)로 바꿀 것
    '''
    score = func.sum(WeeklyPoint.points)
    return [tuple(r) for r in db.execute(
        select(WeeklyPoint.user_id, User.nickname, score)
        .join(User, User.user_id == WeeklyPoint.user_id)
        .where(WeeklyPoint.board == board, WeeklyPoint.week_start == week, User.status == 'active')
        .group_by(WeeklyPoint.user_id, User.nickname)
        .order_by(score.desc(), func.max(WeeklyPoint.earned_at), WeeklyPoint.user_id))]


def load_rewards() -> list[int]:
    return catalog.load_catalog()['rank_rewards']


def settle(db: Session, week: date) -> list[int]:
    '''그 주 학습 순위 1·2·3등에게 코인 지급. 이미 지급한 주는 건너뜀. 지급한 user_id 목록'''
    paid = []
    for (user_id, _, _), amount in zip(ranking(db, 'learn', week), load_rewards()):
        if award_coins(db, user_id, 'weekly_rank', f'learn:{week.isoformat()}', amount):
            paid.append(user_id)
            grant_badges(db, user_id, datetime.now(KST).date(), f'rank:{week.isoformat()}')  # 이번 주 3등 안
    return paid


class RankRow(BaseModel):
    rank: int
    nickname: str
    score: int
    mine: bool


class Leaderboard(BaseModel):
    board: str
    week_start: date            # 이번 주 월요일
    week_end: date              # 이번 주 일요일 (다음 날 0시에 초기화)
    items: list[RankRow]        # 상위 10명
    me: RankRow | None          # 내 순위 (이번 주 점수가 없으면 null)
    rewards: list[int]          # 1·2·3등 코인 (도전은 빈 목록)


def leaderboard(db: Session, user_id: int, board: str, today: date) -> Leaderboard:
    week = monday_of(today)
    rows = [RankRow(rank=i, nickname=name, score=score, mine=uid == user_id)
            for i, (uid, name, score) in enumerate(ranking(db, board, week), start=1)]
    return Leaderboard(board=board, week_start=week, week_end=week + timedelta(days=6), items=rows[:TOP],
                       me=next((r for r in rows if r.mine), None),
                       rewards=load_rewards() if board == 'learn' else [])


@router.get('/leaderboard/{board}', response_model=Leaderboard)
def get_leaderboard(board: Literal['learn', 'challenge'], user_id: int = Depends(get_current_user_id),
                    db: Session = Depends(get_db)):
    return leaderboard(db, user_id, board, datetime.now(KST).date())


if __name__ == '__main__':  # cron: 월요일 0시(KST)에 지난주 학습 순위 보상 지급
    from app.db import get_engine

    with Session(get_engine()) as session:
        last_week = monday_of(datetime.now(KST).date()) - timedelta(days=7)
        print(f'weekly_rank {last_week}: paid {settle(session, last_week)}')
