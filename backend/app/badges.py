'''배지 (F-38, docs/tech_spec.md 6-6)

- 종류 8개 (BADGES). 레슨 완료 API가 레슨을 완료할 때마다 조건을 모두 확인해 아직 없는 배지를 지급
  - 조건을 매번 전부 확인하므로 배지 기능 전에 조건을 채운 회원도 다음 레슨 완료 때 받음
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

from app.models import LearnChapter, LearnLesson, UserLearning, UserLessonProgress
from app.xp import ensure_learning

BADGES = [
    {'code': 'first_lesson', 'name': '첫 레슨', 'condition': '레슨을 처음 완료'},
    {'code': 'chapter_1', 'name': '1장 완료', 'condition': '1장 레슨을 모두 완료'},
    {'code': 'chapter_2', 'name': '2장 완료', 'condition': '2장 레슨을 모두 완료'},
    {'code': 'chapter_3', 'name': '3장 완료', 'condition': '3장 레슨을 모두 완료'},
    {'code': 'course', 'name': '수료', 'condition': '1~3장 레슨을 모두 완료'},
    {'code': 'first_week_goal', 'name': '첫 주간 목표', 'condition': '한 주(월~일)에 오늘의 레슨 5일 완료'},
    {'code': 'streak_2', 'name': '2주 연속', 'condition': '주간 목표 2주 연속 달성'},
    {'code': 'streak_4', 'name': '4주 연속', 'condition': '주간 목표 4주 연속 달성'},
]
NAMES = {b['code']: b['name'] for b in BADGES}
COMMUNITY_BADGES = {'streak_2', 'streak_4'}  # 커뮤니티를 여는 배지


class Badge(BaseModel):
    code: str
    name: str
    earned_on: date | None = None


class BadgeStatus(Badge):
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


def award_badges(db: Session, user_id: int, today: date) -> list[Badge]:
    '''레슨 완료 직후 호출. 새로 받은 배지 반환 (커밋은 호출한 쪽에서, 커밋할 때 행 잠금 해제)'''
    ensure_learning(db, user_id)
    db.flush()  # 아래에서 행을 DB 값으로 다시 채우므로 이 세션의 바뀐 값을 먼저 반영
    # populate_existing: 세션에 이미 불러온 행이 있어도 DB에서 다시 읽음 (다른 요청이 넣은 배지 반영)
    row = db.get(UserLearning, user_id, with_for_update=True, populate_existing=True)
    have = {b.code for b in earned_of(row)}
    chapters = done_chapters(db, user_id)
    required = set(db.scalars(select(LearnChapter.chapter_no).where(LearnChapter.required_for_completion.is_(True))))
    met = {
        'first_lesson': True,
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
