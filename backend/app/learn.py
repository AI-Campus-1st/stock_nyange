'''레슨 완료와 수료 판정 (F-34, F-39, docs/tech_spec.md 6-6)

레슨 완료 (`POST /api/learn/lessons/{id}/complete`)
- 레슨 시작 API가 만든 진행 기록(`user_lesson_progress`)에 완료 시각을 기록
  - 시작 기록이 없으면 409 LESSON_NOT_STARTED. 이미 완료한 레슨이면 기록을 바꾸지 않고 현재 상태만 응답
  - 테스트 문제(건너뛰기 포함)에 모두 답하기 전이면 409 QUESTIONS_REMAINING (화면이 부르는 API에서만 확인)
    - 답한 문제 = 그 문항 단어의 마지막 답안일(user_words.last_answered_on)이 레슨 시작일 이후. 삭제된 문항은 제외
- 응답: 남은 추가 학습 횟수(더 나올 레슨이 없으면 0), 챕터 완료 여부와 열린 다음 챕터, 수료 여부
- 반복 레슨(모든 레슨을 마친 뒤 다시 나온 레슨, round_no 2 이상): 학습일·주간 목표·정답 경험치는 같게 반영
  - 레슨 완료 코인·경험치와 챕터 열림 안내는 첫 회차에만
- 코인: 레슨 완료, 챕터 완료, 7일 연속 학습, 수료, 배지 보상 (같은 사건은 1번만, store.service.award_coins)
- 장 완료 해금 아이템: 챕터를 끝내면 그 장의 냥이 꾸미기 아이템 지급, 응답의 reward_items (store.service.grant_chapter_items)
  - 7일 연속 학습: 레슨(오늘의 레슨, 추가 학습)을 하나라도 완료한 날이 연속 7일, 14일, 21일...이 될 때마다
    - 날짜는 레슨을 시작한 날(learned_on). 참조 키는 7의 배수가 된 날(streak7:날짜)
  - 수료: 수료일을 처음 기록할 때 1번
  - 배지: 새로 받은 배지마다 배지별 코인(shared/store_items.json badge_rewards) 1번. 챕터 완료·수료 코인과 별도
    - 참조 키는 badge:배지 코드:lesson:레슨 번호. 기능 추가 전에 받은 배지는 지급하지 않음 (store.service.award_badge_coins)
  - 응답의 coins는 이 레슨으로 받은 코인 내역 (단어 정답 코인은 채점 때 지급, lesson_coins)
- 경험치: 처음 완료할 때 레슨 완료 경험치. 오늘의 레슨이면 연속 달성 주 갱신 (app.xp)
  - 월~일 7일 모두 오늘의 레슨을 완료하면 학습 주간 리더보드 +10점 (app.leaderboard)
  - 응답의 xp_gained는 이 레슨에서 얻은 경험치 (레슨 완료 + 그 레슨 문제 중 기록에 반영된 정답 수 × 정답 경험치)
- 사용자 점수: 처음 완료한 레슨이면 정답 수로 초기 점수 설정 (app.skill)
- 배지: 완료할 때마다 조건을 확인해 새 배지 지급, 응답의 new_badges (app.badges)

수료
- 수료 조건 챕터(`learn_chapters.required_for_completion`)의 검수 완료 레슨을 모두 완료하면 `user_learning.completed_on` 기록
  - 검수 전 레슨은 출제하지 않으므로 조건에서 제외
- 수료 후 기능은 `get_graduated_user_id` 의존성으로 막음 (수료 전이면 403 COURSE_NOT_COMPLETED)

- 날짜는 한국 시간 기준
- 로그인 사용자만. 비로그인이면 체험 레슨 완료로 처리 (app/trial.py, 보상 없음)
- 회원이 레슨을 완료하면 레슨 시작 때 건 챗봇 잠금 해제 (app.chat.state.unlock_quiz)
'''

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id, get_member_or_guest
from app.chat.state import unlock_quiz
from app.db import get_db
from app.errors import AppError
from app.models import (CoinLedger, LearnChapter, LearnLesson, LearnQuestion, UserLearning, UserLessonProgress,
                        UserWord, UserWordAnswer)
from app.badges import Badge, award_badges, community_open
from app.skill import set_first_rating
from app.store.service import award_badge_coins, award_coins, grant_chapter_items
from app.leaderboard import WEEK_BONUS, add_point
from app.xp import XP_CORRECT, XP_LESSON, XP_PER_LEVEL, add_xp, monday_of, update_streak

KST = timezone(timedelta(hours=9))
FIRST_CHAPTERS = (1, 2)  # 레슨을 섞어 먼저 배우는 챕터. 모두 완료하면 나머지 챕터가 열림
# 배우는 순서: 1·2장은 이어진 seq로 섞여 있고, 나머지 챕터는 그 뒤 (pipeline/process/lessons.py)
LESSON_ORDER = (LearnLesson.chapter_no.not_in(FIRST_CHAPTERS), LearnLesson.seq, LearnLesson.chapter_no)
EXTRA_DAILY_LIMIT = 4
COIN_ORDER = ('lesson_complete', 'word_correct', 'chapter_complete', 'streak_7', 'course_complete', 'badge')
COMPLETE_REASONS = ('chapter_complete', 'streak_7', 'course_complete')  # 레슨 완료 API 안에서만 지급하는 사유

router = APIRouter(prefix='/api')


class CoinGain(BaseModel):
    reason: str  # lesson_complete / word_correct / chapter_complete / streak_7 / course_complete / badge
    amount: int  # 이 사유로 받은 코인 합계
    count: int  # 지급 횟수 (단어 정답이면 코인을 받은 단어 수)


class RewardItem(BaseModel):
    item_id: str
    name: str


class LessonComplete(BaseModel):
    lesson_id: int
    remaining_extra: int  # 오늘 남은 추가 학습 횟수. 오늘의 레슨을 마치기 전이거나 더 나올 레슨이 없으면 0
    chapter_completed: bool  # 이 레슨의 챕터를 모두 완료했는지
    unlocked_chapter: int | None  # 1·2장을 모두 완료해 열린 다음 챕터 번호. 새로 열린 챕터가 없으면 None
    course_completed: bool  # 수료 여부
    completed_on: date | None  # 수료일
    xp_gained: int  # 이 레슨에서 얻은 경험치 (레슨 완료 + 정답)
    xp: int  # 누적 경험치
    level: int
    level_xp: int  # 현재 레벨 안에서 쌓인 경험치 (0 ~ XP_PER_LEVEL - 1)
    new_badges: list[Badge]  # 이번 완료로 새로 받은 배지
    reward_items: list[RewardItem] = []  # 이번 장 완료로 받은 냥이 꾸미기 아이템 (결과 화면 안내)
    coins: list[CoinGain] = []  # 이 레슨으로 받은 코인 내역 (결과 화면 SCR-02-E04). 받은 사유만, 아래 COIN_ORDER 순서


def today_kst() -> date:
    return datetime.now(KST).date()


def remaining_lessons(db: Session, user_id: int, *conditions) -> int:
    '''조건에 맞는 검수 완료 레슨 중 아직 완료하지 않은 레슨 수'''
    done = and_(UserLessonProgress.lesson_id == LearnLesson.lesson_id, UserLessonProgress.user_id == user_id,
                UserLessonProgress.completed_at.is_not(None))
    return db.scalar(select(func.count(LearnLesson.lesson_id)).outerjoin(UserLessonProgress, done)
                     .where(LearnLesson.reviewed.is_(True), UserLessonProgress.lesson_id.is_(None), *conditions))


def update_completion(db: Session, user_id: int, today: date) -> date | None:
    '''수료 조건을 채웠으면 수료일 기록. 수료일(없으면 None) 반환'''
    learning = db.get(UserLearning, user_id)
    if learning is not None and learning.completed_on is not None:
        return learning.completed_on
    required = select(LearnChapter.chapter_no).where(LearnChapter.required_for_completion.is_(True))
    has_lessons = db.scalar(select(func.count(LearnLesson.lesson_id))
                            .where(LearnLesson.reviewed.is_(True), LearnLesson.chapter_no.in_(required)))
    if not has_lessons or remaining_lessons(db, user_id, LearnLesson.chapter_no.in_(required)):
        return None
    if learning is None:
        learning = UserLearning(user_id=user_id, badges=[])
        db.add(learning)
    learning.completed_on = today
    db.commit()
    award_coins(db, user_id, 'course_complete', 'course')
    return today


def award_streak_coins(db: Session, user_id: int, day: date) -> None:
    '''day에 레슨을 완료한 직후 호출. day가 든 연속 학습 구간에서 7의 배수 번째 날마다 7일 연속 코인 지급

    - 연속 학습일: 레슨(종류 무관)을 하나라도 완료한 학습일(learned_on)이 하루도 빠짐없이 이어진 날들
    - 비어 있던 날을 나중에 채워 두 구간이 이어질 수 있어, day 뒤쪽 날짜까지 구간 전체를 확인
    - 이미 지급한 날은 award_coins가 참조 키로 걸러냄
    '''
    days = set(db.scalars(select(UserLessonProgress.learned_on).where(
        UserLessonProgress.user_id == user_id, UserLessonProgress.completed_at.is_not(None))))
    first = day
    while first - timedelta(days=1) in days:
        first -= timedelta(days=1)
    d = day
    while d in days:
        if ((d - first).days + 1) % 7 == 0:
            award_coins(db, user_id, 'streak_7', f'streak7:{d.isoformat()}')
        d += timedelta(days=1)


def remaining_extra(db: Session, user_id: int, today: date) -> int:
    rows = db.execute(select(UserLessonProgress.session_kind, UserLessonProgress.completed_at)
                      .where(UserLessonProgress.user_id == user_id, UserLessonProgress.learned_on == today)).all()
    if not any(kind == 'today' and done is not None for kind, done in rows):
        return 0
    return max(EXTRA_DAILY_LIMIT - sum(kind == 'extra' for kind, _ in rows), 0)


def latest_progress(db: Session, user_id: int, lesson_id: int) -> UserLessonProgress | None:
    '''레슨의 가장 최근 회차 진행 기록'''
    return db.scalar(select(UserLessonProgress)
                     .where(UserLessonProgress.user_id == user_id, UserLessonProgress.lesson_id == lesson_id)
                     .order_by(UserLessonProgress.round_no.desc()).limit(1))


def coin_ref(progress: UserLessonProgress) -> str:
    '''레슨에서 받은 코인의 참조 키. 반복 레슨은 회차를 붙여 첫 회차에 받은 코인과 구분'''
    return f'lesson:{progress.lesson_id}' + (f':{progress.round_no}' if progress.round_no > 1 else '')


def lesson_coins(db: Session, user_id: int, progress: UserLessonProgress) -> list[CoinGain]:
    '''이 레슨으로 받은 코인 내역 (coin_ledger 기준). 이미 완료한 레슨을 다시 요청해도 같은 내역

    - 레슨 완료: 참조 키 lesson:레슨 번호 (반복 레슨은 지급하지 않음)
    - 단어 정답: 채점 때 지급. 이 레슨에서 맞힌 단어(xp_gained와 같은 기준) 중 그날이 처음 맞힌 날이고 코인 기록이 있는 단어
    - 챕터 완료, 7일 연속, 수료: 이 레슨 완료 시각부터 다음 레슨 완료 시각 전까지 기록된 지급
      - 세 사유는 레슨 완료 API 안에서만 지급하므로, 완료 시각 사이의 기록이 이 레슨 완료로 받은 코인
    - 배지: 참조 키 badge:배지 코드:lesson:레슨 번호(반복 레슨은 뒤에 :회차). 받은 배지 수만큼 합산 (count = 이 레슨으로 받은 배지 수)
    '''
    rows: list[tuple[str, int]] = []  # (사유, 금액)
    ledger = select(CoinLedger.reason, CoinLedger.amount).where(CoinLedger.user_id == user_id,
                                                                 CoinLedger.coin_type == 'free')
    rows += db.execute(ledger.where(CoinLedger.reason == 'lesson_complete',
                                    CoinLedger.ref_key == coin_ref(progress))).all()
    rows += db.execute(ledger.where(CoinLedger.reason == 'badge',
                                    CoinLedger.ref_key.like(f'badge:%:{coin_ref(progress)}'))).all()

    answered = db.execute(select(UserWordAnswer.term, UserWordAnswer.category).where(
        UserWordAnswer.user_id == user_id, UserWordAnswer.solved_on == progress.learned_on,
        UserWordAnswer.question_id.in_(list(progress.question_ids)), UserWordAnswer.result == 'correct')).all()
    for term, category in answered:
        earlier = db.scalar(select(func.count()).select_from(UserWordAnswer).where(
            UserWordAnswer.user_id == user_id, UserWordAnswer.term == term, UserWordAnswer.category == category,
            UserWordAnswer.result == 'correct', UserWordAnswer.solved_on < progress.learned_on))
        if not earlier:
            rows += db.execute(ledger.where(CoinLedger.reason == 'word_correct',
                                            CoinLedger.ref_key == f'word:{category}:{term}')).all()

    if progress.completed_at is not None:
        later = db.scalar(select(func.min(UserLessonProgress.completed_at)).where(
            UserLessonProgress.user_id == user_id, UserLessonProgress.completed_at > progress.completed_at))
        window = ledger.where(CoinLedger.reason.in_(COMPLETE_REASONS), CoinLedger.created_at >= progress.completed_at)
        if later is not None:
            window = window.where(CoinLedger.created_at < later)
        rows += db.execute(window).all()

    gains = {}
    for reason, amount in rows:
        amount_sum, count = gains.get(reason, (0, 0))
        gains[reason] = (amount_sum + amount, count + 1)
    return [CoinGain(reason=r, amount=gains[r][0], count=gains[r][1]) for r in COIN_ORDER if r in gains]


def complete_lesson(db: Session, user_id: int, lesson_id: int, today: date) -> LessonComplete:
    lesson = db.get(LearnLesson, lesson_id)
    if lesson is None:
        raise AppError(404, 'LESSON_NOT_FOUND', '없는 레슨이에요')
    progress = latest_progress(db, user_id, lesson_id)
    if progress is None:
        raise AppError(409, 'LESSON_NOT_STARTED', '레슨을 먼저 시작해 주세요')
    first_completion = progress.completed_at is None
    lesson_xp = XP_LESSON if progress.round_no == 1 else 0
    if first_completion:
        set_first_rating(db, user_id, list(progress.question_ids))
        progress.completed_at = datetime.now(timezone.utc)
        if lesson_xp:
            add_xp(db, user_id, lesson_xp)
        if progress.session_kind == 'today':
            db.flush()
            monday = monday_of(progress.learned_on)
            done_days = db.scalar(select(func.count(func.distinct(UserLessonProgress.learned_on))).where(
                UserLessonProgress.user_id == user_id, UserLessonProgress.session_kind == 'today',
                UserLessonProgress.completed_at.is_not(None),
                UserLessonProgress.learned_on.between(monday, progress.learned_on)))
            update_streak(db, user_id, progress.learned_on, done_days)
            if done_days == 7:  # 월~일 모두 완료 (주간 리더보드 보너스)
                add_point(db, user_id, 'learn', 'week7', progress.learned_on, WEEK_BONUS)
        db.commit()
    if progress.round_no == 1:
        award_coins(db, user_id, 'lesson_complete', coin_ref(progress))
    if first_completion:
        award_streak_coins(db, user_id, progress.learned_on)

    chapter_completed = remaining_lessons(db, user_id, LearnLesson.chapter_no == lesson.chapter_no) == 0
    unlocked = None
    reward_items = []
    if chapter_completed:
        award_coins(db, user_id, 'chapter_complete', f'chapter:{lesson.chapter_no}')
        reward_items = [RewardItem(item_id=i.item_id, name=i.name)
                        for i in grant_chapter_items(db, user_id, {lesson.chapter_no})]
        if (progress.round_no == 1 and lesson.chapter_no in FIRST_CHAPTERS
                and remaining_lessons(db, user_id, LearnLesson.chapter_no.in_(FIRST_CHAPTERS)) == 0):
            unlocked = db.scalar(select(func.min(LearnChapter.chapter_no))
                                 .where(LearnChapter.chapter_no.not_in(FIRST_CHAPTERS)))
    completed_on = update_completion(db, user_id, today)
    new_badges = award_badges(db, user_id, today)
    db.commit()  # 배지 저장과 user_learning 행 잠금 해제를 먼저 끝낸 뒤 코인 지급
    award_badge_coins(db, user_id, [b.code for b in new_badges], coin_ref(progress))
    correct = db.scalar(select(func.count()).select_from(UserWordAnswer).where(
        UserWordAnswer.user_id == user_id, UserWordAnswer.solved_on == progress.learned_on,
        UserWordAnswer.question_id.in_(list(progress.question_ids)), UserWordAnswer.result == 'correct'))
    xp = db.scalar(select(UserLearning.xp).where(UserLearning.user_id == user_id)) or 0
    return LessonComplete(lesson_id=lesson_id, remaining_extra=remaining_extra(db, user_id, today),
                          chapter_completed=chapter_completed, unlocked_chapter=unlocked,
                          course_completed=completed_on is not None, completed_on=completed_on,
                          xp_gained=lesson_xp + XP_CORRECT * correct, xp=xp, level=xp // XP_PER_LEVEL + 1,
                          level_xp=xp % XP_PER_LEVEL, new_badges=new_badges, reward_items=reward_items,
                          coins=lesson_coins(db, user_id, progress))


def get_graduated_user_id(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> int:
    '''수료 사용자만 통과시키는 의존성'''
    if db.scalar(select(UserLearning.completed_on).where(UserLearning.user_id == user_id)) is None:
        raise AppError(403, 'COURSE_NOT_COMPLETED', '1~3장을 모두 마치면 열려요')
    return user_id


def get_community_user_id(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> int:
    '''커뮤니티 이용 회원만 통과시키는 의존성: 수료했거나 2주 연속 배지가 있음 (app.badges.community_open)'''
    if not community_open(db.get(UserLearning, user_id)):
        raise AppError(403, 'COMMUNITY_LOCKED', '주간 목표를 2주 연속 달성하거나 1~3장을 모두 마치면 열려요')
    return user_id


def require_answered(db: Session, user_id: int, lesson_id: int) -> None:
    '''완료 전 레슨의 테스트 문제에 모두 답했는지 확인. 진행 기록이 없으면 complete_lesson이 409로 처리'''
    row = latest_progress(db, user_id, lesson_id)
    if row is None or row.completed_at is not None:
        return
    ids = list(row.question_ids)
    words = db.execute(select(LearnQuestion.term, LearnQuestion.term_category)
                       .where(LearnQuestion.question_id.in_(ids))).all() if ids else []
    answered = {(w.term, w.category) for w in db.scalars(
        select(UserWord).where(UserWord.user_id == user_id, UserWord.last_answered_on >= row.learned_on))}
    if any(tuple(w) not in answered for w in words):
        raise AppError(409, 'QUESTIONS_REMAINING', '테스트 문제를 모두 풀어 주세요')


@router.post('/learn/lessons/{lesson_id}/complete', response_model=LessonComplete)
def post_lesson_complete(lesson_id: int, request: Request, response: Response,
                         user_id: int | None = Depends(get_member_or_guest), db: Session = Depends(get_db)):
    if user_id is None:
        from app.trial import trial_complete  # app.trial이 이 모듈을 가져다 쓰므로 함수 안에서 가져옴
        return trial_complete(db, request, response, lesson_id)
    from app.lessons import Progress, lesson_to_start  # app.lessons도 이 모듈을 가져다 씀
    require_answered(db, user_id, lesson_id)
    today = today_kst()
    result = complete_lesson(db, user_id, lesson_id, today)
    if lesson_to_start(db, user_id, Progress(db, user_id), today) is None:
        result.remaining_extra = 0
    unlock_quiz(db, request, user_id)  # 체험 이관도 complete_lesson을 쓰므로 잠금 해제는 라우터에서만
    return result
