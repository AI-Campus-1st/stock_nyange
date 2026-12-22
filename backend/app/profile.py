'''프로필 화면: 학습 현황·챕터 지도(GET /api/me/profile), 학습 달력·레슨 기록·배지(GET /api/me/learning) (F-34, F-38)

프로필
- 학습 현황: 레벨·경험치(app.xp가 지급)와 경험치 막대(현재 레벨 안에서 쌓인 양), 받은 배지 수 / 전체 배지 수, 최근 배지(app.badges)
- 커뮤니티 이용 가능 여부(community_open): 수료했거나 2주 연속 배지가 있음. 화면의 커뮤니티 탭 잠금에 사용
- 이번 주 목표와 연속 달성 주는 학습 홈(GET /api/learn/today)과 같은 계산
- 총 학습일: 레슨(오늘의 레슨·추가 학습)을 1개 이상 완료한 날짜 수 (수료 화면 SCR-05-E01)
- 챕터 지도: 챕터 상태(done / open / locked), 맞힌 단어 수 / 레슨 단어 수, 완료 레슨 수 / 레슨 수
  - 레슨 목록과 레슨별 상태는 챕터 목록(GET /api/learn/chapters)에서 조회

학습 기록
- 달력: 한 달(month=YYYY-MM, 기본 이번 달)의 오늘의 레슨 완료일과 그 달에 걸친 주(월~일)별 완료일 수·목표 달성 여부(5일 이상)
- 레슨 기록: 완료한 레슨을 최근 순으로 offset부터 limit개. 맞힌 수와 다시 나온 단어 수는 답안 기록(user_word_answers)으로 계산
  - 맞힌 수: 그 레슨 문제 중 시작일에 정답으로 기록된 문제 수
  - 다시 나온 단어 수: 그 레슨 문제의 단어 중 시작일 전 마지막 답안이 오답·건너뛰기인 단어 수
- 배지: 전체 배지 목록(app.badges.BADGES)과 받은 날·조건
'''

from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.learn import today_kst
from app.lessons import Progress, Week, chapter_progress, chapters, week_of
from app.models import LearnQuestion, UserLearning, UserWordAnswer
from app.badges import BADGES, Badge, BadgeStatus, catalog_of, community_open, earned_of
from app.xp import WEEK_GOAL, XP_PER_LEVEL, current_streak

router = APIRouter(prefix='/api')


class ProfileChapter(BaseModel):
    chapter_no: int
    title: str
    status: Literal['done', 'open', 'locked']
    correct: int  # 맞힌 단어 수
    total: int  # 레슨 단어 수
    lessons_done: int
    lessons_total: int


class Profile(BaseModel):
    graduated: bool
    completed_on: date | None  # 수료일
    study_days: int  # 총 학습일 (레슨을 완료한 날짜 수)
    level: int
    xp: int
    level_xp: int  # 현재 레벨 안에서 쌓인 경험치 (경험치 막대)
    level_xp_total: int  # 한 레벨에 필요한 경험치
    week: Week
    recent_badge: Badge | None
    badges_earned: int
    badges_total: int
    community_open: bool  # 커뮤니티 이용 가능 (수료 또는 2주 연속 배지)
    chapters: list[ProfileChapter]


class CalendarWeek(BaseModel):
    monday: date
    done_days: int
    achieved: bool  # 오늘의 레슨 5일 이상


class Calendar(BaseModel):
    month: str  # YYYY-MM
    done_dates: list[date]  # 오늘의 레슨을 마친 날
    weeks: list[CalendarWeek]
    streak_weeks: int


class LessonLog(BaseModel):
    learned_on: date
    lesson_id: int
    chapter_no: int
    chapter_title: str
    seq: int
    title: str
    kind: Literal['today', 'extra']
    correct: int
    total: int  # 출제한 문제 수 (문항이 없는 단어가 있으면 5보다 적음)
    retry_words: int


class Learning(BaseModel):
    calendar: Calendar
    lessons: list[LessonLog]
    has_more: bool  # 더 오래된 레슨 기록이 있으면 true ([더 보기])
    badges: list[BadgeStatus]  # 전체 배지 19개와 묶음, 받은 날(받지 못했으면 null), 조건


def learning_row(db: Session, user_id: int) -> UserLearning | None:
    return db.get(UserLearning, user_id)


def profile(db: Session, user_id: int, today: date) -> Profile:
    progress = Progress(db, user_id)
    row = learning_row(db, user_id)
    badges = earned_of(row)
    out = []
    for c in chapters(db, user_id):
        p = chapter_progress(db, user_id, progress, c.chapter_no)
        out.append(ProfileChapter(chapter_no=c.chapter_no, title=c.title, status=c.status, correct=p.correct,
                                  total=p.total, lessons_done=sum(x.status == 'done' for x in c.lessons),
                                  lessons_total=len(c.lessons)))
    return Profile(graduated=row is not None and row.completed_on is not None,
                   completed_on=row.completed_on if row else None,
                   study_days=len({p.learned_on for p in progress.sessions if p.completed_at is not None}),
                   level=row.level if row else 1,
                   xp=row.xp if row else 0, level_xp=(row.xp if row else 0) % XP_PER_LEVEL,
                   level_xp_total=XP_PER_LEVEL, week=week_of(db, user_id, progress, today),
                   recent_badge=max(badges, key=lambda b: b.earned_on or date.min) if badges else None,
                   badges_earned=len(badges), badges_total=len(BADGES),
                   community_open=community_open(row), chapters=out)


def calendar(progress: Progress, month: date, streak_weeks: int) -> Calendar:
    '''month는 그 달 1일'''
    nxt = (month + timedelta(days=32)).replace(day=1)
    done = sorted({p.learned_on for p in progress.sessions
                   if p.session_kind == 'today' and p.completed_at is not None})
    weeks = []
    monday = month - timedelta(days=month.weekday())
    while monday < nxt:
        n = sum(monday <= d < monday + timedelta(days=7) for d in done)
        weeks.append(CalendarWeek(monday=monday, done_days=n, achieved=n >= WEEK_GOAL))
        monday += timedelta(days=7)
    return Calendar(month=month.strftime('%Y-%m'), done_dates=[d for d in done if month <= d < nxt],
                    weeks=weeks, streak_weeks=streak_weeks)


def lesson_logs(db: Session, user_id: int, progress: Progress, offset: int, limit: int) -> tuple[list[LessonLog], bool]:
    by_id = {lesson.lesson_id: lesson for lesson in progress.lessons}
    rows = sorted((p for p in progress.sessions if p.completed_at is not None and p.lesson_id in by_id),
                  key=lambda p: p.completed_at, reverse=True)
    page = rows[offset:offset + limit]
    qids = {q for p in page for q in p.question_ids}
    words = {q.question_id: (q.term, q.term_category)
             for q in db.scalars(select(LearnQuestion).where(LearnQuestion.question_id.in_(qids)))}
    answers = db.scalars(select(UserWordAnswer).where(
        UserWordAnswer.user_id == user_id,
        UserWordAnswer.term.in_({t for t, _ in words.values()}))
        .order_by(UserWordAnswer.solved_on)).all() if words else []
    logs = []
    for p in page:
        lesson = by_id[p.lesson_id]
        mine = [words[q] for q in p.question_ids if q in words]
        correct = sum(a.question_id in p.question_ids and a.solved_on == p.learned_on and a.result == 'correct'
                      for a in answers)
        # 레슨 시작 전 마지막 답안이 오답·건너뛰기인 단어 (answers가 날짜순이라 마지막 값이 남음)
        last = {(a.term, a.category): a.result for a in answers if a.solved_on < p.learned_on}
        retry = sum(last.get(w, 'correct') != 'correct' for w in mine)
        logs.append(LessonLog(**progress.brief(lesson).model_dump(), learned_on=p.learned_on, kind=p.session_kind,
                              correct=correct, total=len(p.question_ids), retry_words=retry))
    return logs, len(rows) > offset + limit


def learning(db: Session, user_id: int, today: date, month: date | None = None, offset: int = 0,
             limit: int = 10) -> Learning:
    progress = Progress(db, user_id)
    row = learning_row(db, user_id)
    logs, has_more = lesson_logs(db, user_id, progress, offset, limit)
    return Learning(calendar=calendar(progress, month or today.replace(day=1), current_streak(row, today)),
                    lessons=logs, has_more=has_more, badges=catalog_of(row))


@router.get('/me/profile', response_model=Profile)
def get_profile(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return profile(db, user_id, today_kst())


@router.get('/me/learning', response_model=Learning)
def get_learning(month: Annotated[str | None, Query(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')] = None,
                 offset: Annotated[int, Query(ge=0)] = 0,
                 limit: Annotated[int, Query(ge=1, le=50)] = 10,
                 user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    first = date.fromisoformat(f'{month}-01') if month else None
    return learning(db, user_id, today_kst(), first, offset, limit)
