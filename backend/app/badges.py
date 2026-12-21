'''배지 (F-38, docs/tech_spec.md 6-6)

- 종류 19개 (BADGES). group은 프로필 화면에서 묶어 보여 줄 종류 (목록 순서대로 처음 나온 묶음부터 표시)
  - 레슨 7개, 주간 목표 4개, 단어장 2개, 도전 2개, 오늘의 뉴스 2개, 리더보드 1개, 냥이 꾸미기 1개
- 배지가 바뀔 수 있는 API가 끝날 때마다 조건을 모두 확인해 아직 없는 배지를 지급 (award_badges)
  - 레슨 완료, 단어 답안, 도전 답안, 오늘의 문제 답안, 아이템 구매, 주간 순위 보상(cron)
  - 조건을 매번 전부 확인하므로 배지 기능 전에 조건을 채운 회원도 다음 확인 때 받음
- 받은 배지는 user_learning.badges에 [{"code": ..., "earned_on": "YYYY-MM-DD"}]로 저장. 한 번 받으면 유지
- 같은 회원의 레슨 완료가 동시에 와도 배지가 빠지지 않도록 user_learning 행을 잠그고(SELECT ... FOR UPDATE) 다시 읽은 뒤 지급
  - 뒤에 온 요청은 앞 요청이 커밋할 때까지 기다렸다가 앞 요청이 넣은 배지를 포함해 읽음
- 커뮤니티 해금: 2주 연속(streak_2) 또는 4주 연속(streak_4) 배지가 있거나 수료하면 커뮤니티 이용 (community_open)
  - 4주 연속은 2주 연속을 거쳐야 받으므로 같이 인정 (2주 연속 배지 추가 전에 4주 연속을 받은 회원 포함)
'''

from datetime import date

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (CoinLedger, LearnChapter, LearnLesson, UserChallengeAttempt, UserLearning, UserLessonProgress,
                        UserNewsAnswer, UserWord, WeeklyPoint)
from app.xp import XP_PER_LEVEL, ensure_learning

BADGES = [
    {'code': 'first_lesson', 'group': '레슨', 'name': '첫 레슨', 'condition': '레슨을 처음 완료'},
    {'code': 'chapter_1', 'group': '레슨', 'name': '1장 완료', 'condition': '1장 레슨을 모두 완료'},
    {'code': 'chapter_2', 'group': '레슨', 'name': '2장 완료', 'condition': '2장 레슨을 모두 완료'},
    {'code': 'chapter_3', 'group': '레슨', 'name': '3장 완료', 'condition': '3장 레슨을 모두 완료'},
    {'code': 'course', 'group': '레슨', 'name': '수료', 'condition': '1~3장 레슨을 모두 완료'},
    {'code': 'lessons_10', 'group': '레슨', 'name': '레슨 10개', 'condition': '레슨 10개 완료'},
    {'code': 'level_5', 'group': '레슨', 'name': '레벨 5', 'condition': '레벨 5 도달'},
    {'code': 'first_week_goal', 'group': '주간 목표', 'name': '첫 주간 목표', 'condition': '한 주(월~일)에 오늘의 레슨 5일 완료'},
    {'code': 'streak_2', 'group': '주간 목표', 'name': '2주 연속', 'condition': '주간 목표 2주 연속 달성'},
    {'code': 'streak_4', 'group': '주간 목표', 'name': '4주 연속', 'condition': '주간 목표 4주 연속 달성'},
    {'code': 'perfect_week', 'group': '주간 목표', 'name': '일주일 개근', 'condition': '한 주(월~일) 7일 모두 오늘의 레슨 완료'},
    {'code': 'words_50', 'group': '단어장', 'name': '단어 50개', 'condition': '단어 50개 맞힘'},
    {'code': 'retry_10', 'group': '단어장', 'name': '다시 도전', 'condition': '틀렸던 단어 10개를 다시 맞힘'},
    {'code': 'first_challenge', 'group': '도전', 'name': '첫 도전', 'condition': '도전 문항을 처음 풀이'},
    {'code': 'challenge_20', 'group': '도전', 'name': '도전 20문항', 'condition': '서로 다른 도전 문항 20개 맞힘'},
    {'code': 'first_news', 'group': '오늘의 뉴스', 'name': '첫 뉴스 문제', 'condition': '오늘의 문제를 처음 맞힘'},
    {'code': 'news_7', 'group': '오늘의 뉴스', 'name': '뉴스 7일', 'condition': '오늘의 문제를 맞힌 날 7일'},
    {'code': 'weekly_top3', 'group': '리더보드', 'name': '이번 주 3등 안', 'condition': '주간 학습 순위 1~3등'},
    {'code': 'first_item', 'group': '냥이 꾸미기', 'name': '첫 꾸미기', 'condition': '냥이 꾸미기 아이템을 처음 구매'},
]
NAMES = {b['code']: b['name'] for b in BADGES}
COMMUNITY_BADGES = {'streak_2', 'streak_4'}  # 커뮤니티를 여는 배지


class Badge(BaseModel):
    code: str
    name: str
    earned_on: date | None = None


class BadgeStatus(Badge):
    group: str      # 묶음 (레슨, 주간 목표, 단어장, 도전, 오늘의 뉴스, 리더보드, 냥이 꾸미기)
    condition: str  # 받는 조건 (받지 못한 배지에 표시)


def earned_of(row: UserLearning | None) -> list[Badge]:
    '''받은 배지 (받은 순서). 목록에 없는 코드는 건너뜀'''
    return [Badge(code=b['code'], name=NAMES[b['code']], earned_on=b.get('earned_on'))
            for b in (row.badges if row else []) if b.get('code') in NAMES]


def catalog_of(row: UserLearning | None) -> list[BadgeStatus]:
    '''전체 배지와 받은 날 (받지 못했으면 null)'''
    got = {b.code: b.earned_on for b in earned_of(row)}
    return [BadgeStatus(**b, earned_on=got.get(b['code'])) for b in BADGES]


def community_open(row: UserLearning | None) -> bool:
    '''커뮤니티 이용 가능 여부: 수료했거나 2주 연속(또는 4주 연속) 배지가 있음'''
    if row is None:
        return False
    return row.completed_on is not None or any(b.get('code') in COMMUNITY_BADGES for b in row.badges or [])


def done_chapters(db: Session, user_id: int) -> set[int]:
    '''검수 완료 레슨을 모두 완료한 챕터 번호 (레슨이 없는 챕터 제외)'''
    done = (select(LearnLesson.chapter_no, func.count(LearnLesson.lesson_id), func.count(UserLessonProgress.lesson_id))
            .outerjoin(UserLessonProgress, (UserLessonProgress.lesson_id == LearnLesson.lesson_id)
                       & (UserLessonProgress.user_id == user_id) & UserLessonProgress.completed_at.is_not(None))
            .where(LearnLesson.reviewed.is_(True)).group_by(LearnLesson.chapter_no))
    return {no for no, total, finished in db.execute(done).all() if total == finished}


def _count(db: Session, stmt) -> int:
    return db.scalar(stmt) or 0


def _exists(db: Session, stmt) -> bool:
    return db.scalar(stmt.limit(1)) is not None


def activity_met(db: Session, user_id: int, row: UserLearning) -> dict[str, bool]:
    '''레슨 완료 밖에서도 채울 수 있는 배지 조건 (레슨 수·레벨·단어장·도전·오늘의 뉴스·리더보드·꾸미기)'''
    lessons = _count(db, select(func.count(func.distinct(UserLessonProgress.lesson_id))).where(
        UserLessonProgress.user_id == user_id, UserLessonProgress.completed_at.is_not(None)))
    words = _count(db, select(func.count()).select_from(UserWord).where(
        UserWord.user_id == user_id, UserWord.status == 'correct'))
    retried = _count(db, select(func.count()).select_from(UserWord).where(
        UserWord.user_id == user_id, UserWord.status == 'correct', UserWord.wrong_count > 0))
    challenge_correct = _count(db, select(func.count(func.distinct(UserChallengeAttempt.question_id))).where(
        UserChallengeAttempt.user_id == user_id, UserChallengeAttempt.correct.is_(True)))
    news_days = _count(db, select(func.count(func.distinct(UserNewsAnswer.answered_on))).where(
        UserNewsAnswer.user_id == user_id, UserNewsAnswer.correct.is_(True)))
    return {
        'first_lesson': lessons >= 1,
        'lessons_10': lessons >= 10,
        'level_5': (row.xp or 0) // XP_PER_LEVEL + 1 >= 5,
        # 7일 모두 오늘의 레슨을 마치면 주간 리더보드 보너스(week7)가 기록됨
        'perfect_week': _exists(db, select(WeeklyPoint.user_id).where(
            WeeklyPoint.user_id == user_id, WeeklyPoint.board == 'learn', WeeklyPoint.ref_key == 'week7')),
        'words_50': words >= 50,
        'retry_10': retried >= 10,
        'first_challenge': _exists(db, select(UserChallengeAttempt.attempt_id).where(
            UserChallengeAttempt.user_id == user_id)),
        'challenge_20': challenge_correct >= 20,
        'first_news': news_days >= 1,
        'news_7': news_days >= 7,
        'weekly_top3': _exists(db, select(CoinLedger.ledger_id).where(
            CoinLedger.user_id == user_id, CoinLedger.reason == 'weekly_rank')),
        # 장 완료로 받은 아이템은 구매가 아니므로 구매 원장 기록으로 판단
        'first_item': _exists(db, select(CoinLedger.ledger_id).where(
            CoinLedger.user_id == user_id, CoinLedger.reason == 'item_purchase')),
    }


def award_badges(db: Session, user_id: int, today: date) -> list[Badge]:
    '''배지가 바뀔 수 있는 API의 기록을 커밋한 뒤 호출. 새로 받은 배지 반환 (커밋은 호출한 쪽에서, 커밋할 때 행 잠금 해제)'''
    ensure_learning(db, user_id)
    db.flush()  # 아래에서 행을 DB 값으로 다시 채우므로 이 세션의 바뀐 값을 먼저 반영
    # populate_existing: 세션에 이미 불러온 행이 있어도 DB에서 다시 읽음 (다른 요청이 넣은 배지 반영)
    row = db.get(UserLearning, user_id, with_for_update=True, populate_existing=True)
    have = {b.code for b in earned_of(row)}
    chapters = done_chapters(db, user_id)
    required = set(db.scalars(select(LearnChapter.chapter_no).where(LearnChapter.required_for_completion.is_(True))))
    met = {
        **activity_met(db, user_id, row),
        'chapter_1': 1 in chapters,
        'chapter_2': 2 in chapters,
        'chapter_3': 3 in chapters,
        'course': row.completed_on is not None or (bool(required) and required <= chapters),
        'first_week_goal': row.last_achieved_week is not None,
        'streak_2': row.streak_weeks >= 2,
        'streak_4': row.streak_weeks >= 4,
    }
    new = [b for b in BADGES if met[b['code']] and b['code'] not in have]
    if new:
        # JSON 열은 안의 값만 바꾸면 변경으로 잡히지 않아 새 목록을 넣음
        row.badges = list(row.badges or []) + [{'code': b['code'], 'earned_on': today.isoformat()} for b in new]
    return [Badge(code=b['code'], name=b['name'], earned_on=today) for b in new]
