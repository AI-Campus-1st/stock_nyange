'''레슨 시작·다시 보기·답안 채점, 학습 홈·챕터 목록 (F-34, F-37, docs/tech_spec.md 6-6)

레슨 순서
- 검수 완료(reviewed) 레슨을 LESSON_ORDER(app.learn)로 정렬한 순서가 진도: 1·2장을 섞어 먼저, 3장은 그 뒤
- 진도상 다음 레슨 = 아직 완료하지 않은 첫 레슨 (시작만 하고 마치지 않은 레슨 포함)
- 챕터 열림: 1·2장은 처음부터 열림. 1·2장의 레슨을 모두 완료하면 3장이 열림

레슨 시작 (POST /api/learn/lessons/{key}/start, 본문 {"kind": "today" | "extra"})
- key: 'today' 또는 'next'면 진도상 다음 레슨, 숫자면 그 레슨 (열린 챕터의 완료 전 레슨만)
- 오늘의 레슨(today): 하루 1개. 오늘 이미 마쳤으면 409 TODAY_LESSON_DONE
- 추가 학습(extra): 오늘의 레슨을 마친 뒤(409 TODAY_LESSON_REQUIRED) 하루 4회까지(409 EXTRA_LIMIT_REACHED)
- 오늘 시작하고 마치지 않은 같은 종류의 레슨이 있으면 key와 관계없이 그 레슨을 이어서 응답 (같은 문제, 횟수 차감 없음)
- 새로 시작하면
  - 레슨 단어를 단어 학습 상태(user_words)에 untested로 추가 (이미 있는 단어는 그대로)
  - 테스트 5문제를 골라 진행 기록(user_lesson_progress.question_ids)에 고정
    1. 다시 나올 단어(retry, 어제 이전에 틀림)를 틀린 날 오래된 순으로, 틀린 문항 그대로. 출제 중지된 문항이면 같은 단어의 다른 문항
    2. 테스트 전 단어(untested)를 배운 날, 레슨 순서, 카드 순서대로. 단어마다 검수 완료 단어 문항 1개
    - 단어의 문항은 사용자 점수로 계산한 예상 정답 확률이 0.75에 가장 가까운 것 (app.skill.choose)
    - 문항이 없는 단어는 건너뜀 (테스트 전으로 남음). 그래서 문제가 5개보다 적을 수 있음

답안 채점 (POST /api/learn/answers)
- 보기 번호('1'부터)로 채점, null은 건너뛰기(오답과 같게 기록)
- 맞히면 correct, 틀리거나 건너뛰면 retry(틀린 문항을 다음 날부터 다시 출제)
- 같은 단어는 하루 1번만 기록에 반영. 다시 제출하면 기록을 바꾸지 않고 채점 결과만 응답
- 반영한 답안은 답안 기록(user_word_answers)에 풀이일·문항·결과로 남김 (단어장 테스트 기록)
- 반영한 답안이 그 문항의 첫 답안이면 사용자 점수·문항 점수 갱신 (app.skill, 첫 레슨 평가를 마친 뒤부터)
- 단어를 처음 맞히면 코인 지급 (단어마다 1번, store.service.award_coins)
- 기록에 반영한 정답은 경험치 지급 (app.xp)과 학습 주간 리더보드 1점 (app.leaderboard, 같은 문항은 한 주에 1번)

챗봇 잠금: 회원이 레슨을 시작하면(이어서 하기 포함) 챗봇 잠금(app.chat.state.lock_for_quiz), 레슨 완료 API가 해제
- 중간에 나가면 30분 뒤 자동 해제. 체험 레슨은 잠금 없음

다시 보기 (GET /api/learn/lessons/{id}): 완료한 레슨의 단어 카드만. 기록을 바꾸지 않음
학습 홈 (GET /api/learn/today), 챕터 목록 (GET /api/learn/chapters)

- 날짜는 한국 시간 기준. 로그인 사용자만
  - 예외: 레슨 시작(today)·답안 채점은 비로그인이면 체험 레슨으로 처리 (app/trial.py)
- 경험치·레벨·연속 달성 주는 app.xp, 배지는 app.badges (레슨 완료 때 지급)
'''

import random
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user_id, get_member_or_guest
from app.chat.state import lock_for_quiz
from app.db import get_db
from app.errors import AppError
from app.leaderboard import add_point
from app.learn import EXTRA_DAILY_LIMIT, FIRST_CHAPTERS, LESSON_ORDER, remaining_extra, today_kst
from app.models import (Glossary, LearnChapter, LearnLesson, LearnLessonWord, LearnQuestion, UserLearning,
                        UserLessonProgress, UserWord, UserWordAnswer)
from app.skill import apply_answer, choose, question_ratings, user_rating
from app.store.service import award_coins, grant_badges
from app.xp import WEEK_GOAL, XP_CORRECT, add_xp, current_streak

LESSON_QUESTIONS = 5

router = APIRouter(prefix='/api')


# ---------- 응답 형식 ----------

class Word(BaseModel):
    term: str
    english: str | None
    explanation: str
    example: dict | None  # 실제 자료 예시 문장 (glossary.card의 example). 없으면 null
    related: list[str]  # 관련 단어 (glossary.card의 related)


class Question(BaseModel):
    question_id: int
    term: str | None
    level: str | None
    qtype: str
    prompt: str
    materials: dict | None
    choices: list | None
    retry: bool  # 전날까지 틀린 문항을 다시 내는 것("다시" 표시)


class LessonCards(BaseModel):
    lesson_id: int
    chapter_no: int
    chapter_title: str
    seq: int
    title: str
    words: list[Word]


class LessonStart(LessonCards):
    kind: str
    extra_used_today: int  # 이 레슨 전에 오늘 시작한 추가 학습 수
    questions: list[Question]


class StartIn(BaseModel):
    kind: Literal['today', 'extra']


class AnswerIn(BaseModel):
    lesson_id: int
    question_id: int
    answer: str | None  # 보기 번호('1'부터). 건너뛰기는 null


class AnswerOut(BaseModel):
    question_id: int
    result: Literal['correct', 'wrong', 'skipped']
    answer: str
    explanation: str
    source_url: str | None


class LessonBrief(BaseModel):
    lesson_id: int
    chapter_no: int
    chapter_title: str
    seq: int
    title: str


class TodayLesson(LessonBrief):
    words: list[str]
    completed: bool


class Week(BaseModel):
    done_days: int  # 이번 주(월~일) 오늘의 레슨을 마친 날 수
    goal: int
    streak_weeks: int
    days: list[bool]  # 월~일 7칸, 오늘의 레슨을 마친 날 true


class ChapterProgress(BaseModel):
    chapter_no: int
    title: str
    correct: int  # 이 챕터 레슨 단어 중 맞힌 단어 수
    total: int  # 이 챕터 레슨 단어 수


class LearnToday(BaseModel):
    graduated: bool
    today_lesson: TodayLesson | None  # 오늘의 레슨 (오늘 시작했으면 그 레슨, 아니면 진도상 다음 레슨). 모두 마쳤으면 null
    retry_count: int  # 다음 테스트에 다시 나올 단어 수
    extra_remaining: int  # 오늘 남은 추가 학습 횟수. 오늘의 레슨을 마치기 전이면 0
    next_extra: LessonBrief | None  # 추가 학습으로 할 다음 레슨
    week: Week
    chapter: ChapterProgress | None  # 지금 진행 중인 챕터


class ChapterLesson(BaseModel):
    lesson_id: int
    seq: int
    title: str
    status: Literal['done', 'in_progress', 'open', 'locked']


class Chapter(BaseModel):
    chapter_no: int
    title: str
    status: Literal['done', 'open', 'locked']
    lessons: list[ChapterLesson]


# ---------- 진도 ----------

class Progress:
    '''회원의 레슨 진도: 검수 완료 레슨 순서, 진행 기록, 열린 챕터'''

    def __init__(self, db: Session, user_id: int):
        self.lessons = db.scalars(select(LearnLesson).where(LearnLesson.reviewed.is_(True))
                                  .order_by(*LESSON_ORDER)).all()
        self.rows = {p.lesson_id: p for p in db.scalars(
            select(UserLessonProgress).where(UserLessonProgress.user_id == user_id))}
        self.titles = {c.chapter_no: c.title for c in db.scalars(select(LearnChapter))}
        self.open_chapters = set(FIRST_CHAPTERS)
        if all(self.done(lesson) for lesson in self.lessons if lesson.chapter_no in FIRST_CHAPTERS):
            self.open_chapters |= {lesson.chapter_no for lesson in self.lessons}

    def done(self, lesson: LearnLesson) -> bool:
        row = self.rows.get(lesson.lesson_id)
        return row is not None and row.completed_at is not None

    def next_lesson(self) -> LearnLesson | None:
        return next((lesson for lesson in self.lessons if not self.done(lesson)), None)

    def brief(self, lesson: LearnLesson) -> LessonBrief:
        return LessonBrief(lesson_id=lesson.lesson_id, chapter_no=lesson.chapter_no,
                           chapter_title=self.titles.get(lesson.chapter_no, ''), seq=lesson.seq, title=lesson.title)

    def today_rows(self, today: date, kind: str) -> list[UserLessonProgress]:
        return [p for p in self.rows.values() if p.learned_on == today and p.session_kind == kind]


def lesson_words(db: Session, lesson_id: int) -> list[Word]:
    rows = db.execute(select(LearnLessonWord, Glossary)
                      .join(Glossary, (Glossary.term == LearnLessonWord.term) & (Glossary.category == LearnLessonWord.category))
                      .where(LearnLessonWord.lesson_id == lesson_id).order_by(LearnLessonWord.word_no)).all()
    words = []
    for _, g in rows:
        card = g.card or {}
        words.append(Word(term=g.term, english=g.english, explanation=g.explanation,
                          example=card.get('example'), related=card.get('related') or []))
    return words


def cards_of(db: Session, progress: Progress, lesson: LearnLesson) -> dict:
    return {**progress.brief(lesson).model_dump(), 'words': lesson_words(db, lesson.lesson_id)}


# ---------- 레슨 시작 ----------

def word_questions(db: Session, words: list[UserWord]) -> dict[tuple[str, str], list[LearnQuestion]]:
    '''단어별 검수 완료 단어 문항 (한 번에 조회)'''
    if not words:
        return {}
    found: dict[tuple[str, str], list[LearnQuestion]] = {}
    for q in db.scalars(select(LearnQuestion)
                        .where(LearnQuestion.purpose == 'word', LearnQuestion.reviewed.is_(True),
                               LearnQuestion.paused.is_(False),
                               LearnQuestion.term.in_({w.term for w in words}))
                        .order_by(LearnQuestion.question_id)):
        found.setdefault((q.term, q.term_category), []).append(q)
    return found


def pick_questions(db: Session, user_id: int, today: date, rng: random.Random) -> list[int]:
    '''테스트 문제 고르기: 다시 나올 단어 먼저, 남은 칸은 테스트 전 단어 (모듈 설명 참고)'''
    # 같은 조건이면 배운 날, 레슨 순서, 카드 순서
    in_lesson_order = (select(UserWord)
                       .join(LearnLessonWord, (LearnLessonWord.term == UserWord.term)
                             & (LearnLessonWord.category == UserWord.category))
                       .join(LearnLesson, LearnLesson.lesson_id == LearnLessonWord.lesson_id)
                       .where(UserWord.user_id == user_id))
    order = (UserWord.learned_on, *LESSON_ORDER, LearnLessonWord.word_no)
    retry = db.scalars(in_lesson_order.where(UserWord.status == 'retry', UserWord.last_wrong_on < today)
                       .order_by(UserWord.last_wrong_on, *order)).all()
    untested = db.scalars(in_lesson_order.where(UserWord.status == 'untested').order_by(*order)).all()
    pool = word_questions(db, [*retry, *untested])
    rating = user_rating(db, user_id)
    ratings = question_ratings(db, [q for same in pool.values() for q in same])

    picked = []
    for w in retry:
        same = pool.get((w.term, w.category), [])
        q = next((q for q in same if q.question_id == w.retry_question_id), None)  # 틀린 문항 그대로
        if q is None and same:
            q = choose(same, ratings, rating, rng)  # 출제 중지된 문항이면 같은 단어의 다른 문항
        if q is not None:
            picked.append(q.question_id)
    for w in untested:
        same = pool.get((w.term, w.category))
        if same:
            picked.append(choose(same, ratings, rating, rng).question_id)
    return picked[:LESSON_QUESTIONS]


def questions_of(db: Session, user_id: int, progress_row: UserLessonProgress) -> list[Question]:
    ids = list(progress_row.question_ids)
    by_id = {q.question_id: q for q in db.scalars(select(LearnQuestion).where(LearnQuestion.question_id.in_(ids)))}
    words = {(w.term, w.category): w for w in db.scalars(select(UserWord).where(UserWord.user_id == user_id))}
    out = []
    for qid in ids:
        q = by_id.get(qid)
        if q is None:
            continue
        w = words.get((q.term, q.term_category))
        # 이 레슨을 시작한 날보다 전에 틀린 단어 = 다시 내는 문항
        retry = w is not None and w.last_wrong_on is not None and w.last_wrong_on < progress_row.learned_on
        out.append(Question(question_id=q.question_id, term=q.term, level=q.level, qtype=q.qtype, prompt=q.prompt,
                            materials=q.materials, choices=q.choices, retry=retry))
    return out


def target_lesson(db: Session, progress: Progress, key: str) -> LearnLesson:
    if key in ('today', 'next'):
        lesson = progress.next_lesson()
        if lesson is None:
            raise AppError(409, 'ALL_LESSONS_DONE', '모든 레슨을 마쳤어요')
        return lesson
    if not key.isdigit():
        raise AppError(404, 'LESSON_NOT_FOUND', '없는 레슨이에요')
    lesson = next((lesson for lesson in progress.lessons if lesson.lesson_id == int(key)), None)
    if lesson is None:
        raise AppError(404, 'LESSON_NOT_FOUND', '없는 레슨이에요')
    if lesson.chapter_no not in progress.open_chapters:
        raise AppError(403, 'LESSON_LOCKED', '1·2장 레슨을 모두 완료하면 열려요')
    if progress.done(lesson):
        raise AppError(409, 'LESSON_ALREADY_COMPLETED', '이미 마친 레슨이에요. 다시 보기로 볼 수 있어요')
    return lesson


def start_lesson(db: Session, user_id: int, key: str, kind: str, today: date,
                 rng: random.Random | None = None) -> LessonStart:
    try:
        return _start_lesson(db, user_id, key, kind, today, rng)
    except IntegrityError:
        # 같은 레슨 시작 요청이 동시에 들어와 먼저 만든 단어·진행 기록과 겹친 경우. 다시 계산하면 그 기록을 이어서 응답
        db.rollback()
        return _start_lesson(db, user_id, key, kind, today, rng)


def _start_lesson(db: Session, user_id: int, key: str, kind: str, today: date,
                  rng: random.Random | None) -> LessonStart:
    progress = Progress(db, user_id)
    todays = progress.today_rows(today, 'today')
    extras = progress.today_rows(today, 'extra')

    # 오늘 시작하고 마치지 않은 레슨이 있으면 이어서
    if kind == 'today':
        if any(p.completed_at is not None for p in todays):
            raise AppError(409, 'TODAY_LESSON_DONE', '오늘의 레슨은 이미 마쳤어요. 추가 학습을 해 보세요')
        resume = todays[0] if todays else None
    else:
        if not any(p.completed_at is not None for p in todays):
            raise AppError(409, 'TODAY_LESSON_REQUIRED', '오늘의 레슨을 먼저 마쳐 주세요')
        resume = next((p for p in extras if p.completed_at is None), None)
        if resume is None and len(extras) >= EXTRA_DAILY_LIMIT:
            raise AppError(409, 'EXTRA_LIMIT_REACHED', f'추가 학습은 하루 {EXTRA_DAILY_LIMIT}번까지예요')

    if resume is not None:  # 하루에 오늘의 레슨 1개, 진행 중인 추가 학습 1개만 (주소의 key와 관계없이 이어서)
        row = resume
        lesson = next(lesson for lesson in progress.lessons if lesson.lesson_id == row.lesson_id)
    else:
        lesson = target_lesson(db, progress, key)
        row = progress.rows.get(lesson.lesson_id)  # 전날 시작하고 마치지 않은 레슨이면 같은 기록을 오늘 것으로
        words = db.scalars(select(LearnLessonWord).where(LearnLessonWord.lesson_id == lesson.lesson_id)).all()
        for w in words:
            if db.get(UserWord, (user_id, w.term, w.category)) is None:
                db.add(UserWord(user_id=user_id, term=w.term, category=w.category, learned_on=today))
        db.flush()
        if row is None:
            row = UserLessonProgress(user_id=user_id, lesson_id=lesson.lesson_id, session_kind=kind, learned_on=today,
                                     question_ids=pick_questions(db, user_id, today, rng or random.Random()))
            db.add(row)
        else:
            row.session_kind, row.learned_on = kind, today
        db.commit()

    extra_used = sum(p is not row for p in extras)  # 이 레슨 전에 오늘 시작한 추가 학습 수 (화면은 +1해서 'N/4회'로 표시)
    return LessonStart(**cards_of(db, progress, lesson), kind=kind, extra_used_today=extra_used,
                       questions=questions_of(db, user_id, row))


# ---------- 답안 채점 ----------

def grade(db: Session, user_id: int, body: AnswerIn, today: date) -> AnswerOut:
    row = db.get(UserLessonProgress, (user_id, body.lesson_id))
    if row is None:
        raise AppError(409, 'LESSON_NOT_STARTED', '레슨을 먼저 시작해 주세요')
    q = db.get(LearnQuestion, body.question_id)
    if q is None or body.question_id not in list(row.question_ids):
        raise AppError(404, 'QUESTION_NOT_FOUND', '이 레슨의 문제가 아니에요')
    result = 'skipped' if body.answer is None else 'correct' if body.answer == q.answer else 'wrong'

    word = db.get(UserWord, (user_id, q.term, q.term_category))
    if word is None:  # 레슨 시작 때 추가되지만, 관리자가 레슨 단어를 바꾼 경우 대비
        word = UserWord(user_id=user_id, term=q.term, category=q.term_category, learned_on=today)
        db.add(word)
    if word.last_answered_on != today:  # 같은 단어는 하루 1번만 기록에 반영
        apply_answer(db, user_id, q, result == 'correct')
        word.last_answered_on = today
        if result == 'correct':
            word.status, word.retry_question_id = 'correct', None
            word.correct_count = (word.correct_count or 0) + 1
        else:
            word.status, word.retry_question_id, word.last_wrong_on = 'retry', q.question_id, today
            word.wrong_count = (word.wrong_count or 0) + 1
        db.add(UserWordAnswer(user_id=user_id, term=q.term, category=q.term_category, solved_on=today,
                              question_id=q.question_id, result=result))
        if result == 'correct':
            add_xp(db, user_id, XP_CORRECT)
            add_point(db, user_id, 'learn', f'q:{q.question_id}', today)
        try:
            db.commit()
        except IntegrityError:  # 같은 단어 답안이 동시에 들어와 먼저 기록된 경우. 채점 결과만 응답
            db.rollback()
        else:
            if result == 'correct':
                award_coins(db, user_id, 'word_correct', f'word:{q.term_category}:{q.term}')
                grant_badges(db, user_id, today, f'word:{q.question_id}')  # 단어 50개, 다시 도전, 레벨 5
    return AnswerOut(question_id=q.question_id, result=result, answer=q.answer, explanation=q.explanation,
                     source_url=q.source_url)


# ---------- 다시 보기, 학습 홈, 챕터 목록 ----------

def review_lesson(db: Session, user_id: int, lesson_id: int) -> LessonCards:
    progress = Progress(db, user_id)
    lesson = next((lesson for lesson in progress.lessons if lesson.lesson_id == lesson_id), None)
    if lesson is None:
        raise AppError(404, 'LESSON_NOT_FOUND', '없는 레슨이에요')
    if not progress.done(lesson):
        raise AppError(403, 'LESSON_LOCKED', '레슨을 마친 뒤 다시 볼 수 있어요')
    return LessonCards(**cards_of(db, progress, lesson))


def week_of(db: Session, user_id: int, progress: Progress, today: date) -> Week:
    monday = today - timedelta(days=today.weekday())
    done_days = {p.learned_on for p in progress.rows.values()
                 if p.session_kind == 'today' and p.completed_at is not None and monday <= p.learned_on <= today}
    days = [monday + timedelta(days=i) in done_days for i in range(7)]
    streak = current_streak(db.get(UserLearning, user_id), today)
    return Week(done_days=sum(days), goal=WEEK_GOAL, streak_weeks=streak, days=days)


def chapter_progress(db: Session, user_id: int, progress: Progress, chapter_no: int) -> ChapterProgress:
    ids = [lesson.lesson_id for lesson in progress.lessons if lesson.chapter_no == chapter_no]
    words = db.execute(select(LearnLessonWord.term, LearnLessonWord.category)
                       .where(LearnLessonWord.lesson_id.in_(ids))).all()
    correct = set(db.execute(select(UserWord.term, UserWord.category)
                             .where(UserWord.user_id == user_id, UserWord.status == 'correct')).all())
    return ChapterProgress(chapter_no=chapter_no, title=progress.titles.get(chapter_no, ''),
                           correct=sum(tuple(w) in correct for w in words), total=len(words))


def learn_today(db: Session, user_id: int, today: date) -> LearnToday:
    progress = Progress(db, user_id)
    graduated = db.scalar(select(UserLearning.completed_on).where(UserLearning.user_id == user_id)) is not None
    todays = progress.today_rows(today, 'today')
    nxt = progress.next_lesson()
    by_id = {lesson.lesson_id: lesson for lesson in progress.lessons}
    lesson = by_id.get(todays[0].lesson_id) if todays else nxt
    today_lesson = None
    if lesson is not None:
        today_lesson = TodayLesson(**progress.brief(lesson).model_dump(),
                                   words=[w.term for w in lesson_words(db, lesson.lesson_id)],
                                   completed=progress.done(lesson))
    retry_count = len(db.scalars(select(UserWord.term).where(UserWord.user_id == user_id, UserWord.status == 'retry',
                                                             UserWord.last_wrong_on < today)).all())
    extra = remaining_extra(db, user_id, today)
    current = nxt or (progress.lessons[-1] if progress.lessons else None)
    return LearnToday(
        graduated=graduated, today_lesson=today_lesson, retry_count=retry_count, extra_remaining=extra,
        next_extra=progress.brief(nxt) if extra and nxt is not None else None,
        week=week_of(db, user_id, progress, today),
        chapter=chapter_progress(db, user_id, progress, current.chapter_no) if current else None)


def chapters(db: Session, user_id: int) -> list[Chapter]:
    progress = Progress(db, user_id)
    out = []
    for c in db.scalars(select(LearnChapter).order_by(LearnChapter.chapter_no)):
        is_open = c.chapter_no in progress.open_chapters
        lessons = []
        for lesson in (lesson for lesson in progress.lessons if lesson.chapter_no == c.chapter_no):
            row = progress.rows.get(lesson.lesson_id)
            status = ('done' if progress.done(lesson) else 'in_progress' if row is not None
                      else 'open' if is_open else 'locked')
            lessons.append(ChapterLesson(lesson_id=lesson.lesson_id, seq=lesson.seq, title=lesson.title, status=status))
        status = 'done' if lessons and all(x.status == 'done' for x in lessons) else 'open' if is_open else 'locked'
        out.append(Chapter(chapter_no=c.chapter_no, title=c.title, status=status, lessons=lessons))
    return out


# ---------- 라우터 ----------

@router.post('/learn/lessons/{key}/start', response_model=LessonStart)
def post_start(key: str, body: StartIn, request: Request, response: Response,
               user_id: int | None = Depends(get_member_or_guest), db: Session = Depends(get_db)):
    if user_id is None:
        if key != 'today' or body.kind != 'today':  # 체험은 오늘의 레슨(1장 첫 레슨)만
            raise AppError(401, 'UNAUTHORIZED', '로그인이 필요해요')
        from app.trial import trial_start  # app.trial이 이 모듈을 가져다 쓰므로 함수 안에서 가져옴 (순환 import 방지)
        return trial_start(db, request, response)
    result = start_lesson(db, user_id, key, body.kind, today_kst())
    lock_for_quiz(db, request, user_id)
    return result


@router.get('/learn/lessons/{lesson_id}', response_model=LessonCards)
def get_review(lesson_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return review_lesson(db, user_id, lesson_id)


@router.post('/learn/answers', response_model=AnswerOut)
def post_answer(body: AnswerIn, request: Request, response: Response,
                user_id: int | None = Depends(get_member_or_guest), db: Session = Depends(get_db)):
    if user_id is None:
        from app.trial import trial_grade
        return trial_grade(db, request, response, body)
    return grade(db, user_id, body, today_kst())


@router.get('/learn/today', response_model=LearnToday)
def get_today(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return learn_today(db, user_id, today_kst())


@router.get('/learn/chapters', response_model=list[Chapter])
def get_chapters(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return chapters(db, user_id)
