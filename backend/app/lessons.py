'''레슨 시작·다시 보기·답안 채점, 학습 홈·챕터 목록 (F-34, F-37, docs/tech_spec.md 6-6)

레슨 순서
- 검수 완료(reviewed) 레슨을 LESSON_ORDER(app.learn)로 정렬한 순서가 진도: 1·2장을 섞어 먼저, 3장은 그 뒤
- 진도상 다음 레슨 = 아직 완료하지 않은 첫 레슨 (시작만 하고 마치지 않은 레슨 포함)
- 모든 레슨을 마친 뒤(수료 여부와 관계없음)에도 출제할 단어가 있으면 레슨이 계속 나옴 (반복 레슨)
  - 출제할 첫 단어가 든 레슨을 회차(user_lesson_progress.round_no)를 올려 새로 기록. 처음 기록은 그대로 남음
  - 출제할 단어가 없으면 나올 레슨 없음 (409 ALL_LESSONS_DONE). 오늘 틀린 단어는 다음 날부터 다시 나옴
- 챕터 열림: 1·2장은 처음부터 열림. 1·2장의 레슨을 모두 완료하면 3장이 열림

레슨 시작 (POST /api/learn/lessons/{key}/start, 본문 {"kind": "today" | "extra"})
- key: 'today' 또는 'next'면 진도상 다음 레슨, 숫자면 그 레슨 (열린 챕터의 완료 전 레슨만)
- 오늘의 레슨(today): 하루 1개. 오늘 이미 마쳤으면 409 TODAY_LESSON_DONE
- 추가 학습(extra): 오늘의 레슨을 마친 뒤(409 TODAY_LESSON_REQUIRED) 하루 4회까지(409 EXTRA_LIMIT_REACHED)
- 오늘 시작하고 마치지 않은 같은 종류의 레슨이 있으면 key와 관계없이 그 레슨을 이어서 응답 (같은 문제, 횟수 차감 없음)
- 새로 시작하면
  - 레슨 단어를 단어 학습 상태(user_words)에 untested로 추가 (이미 있는 단어는 그대로)
  - 테스트 5문제를 골라 진행 기록(user_lesson_progress.question_ids)에 고정 (검수 완료 여부는 출제 조건이 아님)
    1. 다시 나올 단어(retry, 어제 이전에 틀림)를 틀린 날 오래된 순으로, 틀린 문항 그대로. 출제 중지된 문항이면 같은 단어의 다른 문항
    2. 복습할 단어(correct)를 복습할 날이 오래된 순으로 최대 2개. 같은 단어의 다른 문항
      - 복습할 날: 마지막으로 맞힌 날부터 5일(1번 맞힘), 15일(2번), 30일(3번) 뒤. 4번 맞힌 단어는 더 내지 않음
      - 틀리면 다른 단어와 같이 retry가 되어 맞힐 때까지 다시 출제. 맞힌 횟수가 그대로라 다음 간격으로 넘어가지 않음
    3. 테스트 전 단어(untested)를 배운 날, 레슨 순서, 카드 순서대로. 단어마다 단어 문항 1개
    - 단어의 문항은 사용자 점수로 계산한 예상 정답 확률이 0.75에 가장 가까운 것 (app.skill.choose)
    - 낼 수 있는 문항이 없는 단어는 건너뜀 (테스트 전으로 남음). 그래서 문제가 5개보다 적을 수 있음
  - 단어 카드는 고정한 문제의 단어 (문제와 1:1, 같은 순서). 레슨에 정해진 단어와 다를 수 있음
    - 레슨 제목도 카드 단어로 표시. 학습 홈의 단어 미리보기와 제목도 시작하면 나올 단어로 맞춤
    - 문제가 0개면 레슨에 정해진 단어의 카드만 보여 줌 (카드가 없으면 레슨을 마칠 수 없음)

답안 채점 (POST /api/learn/answers)
- 보기 번호('1'부터)로 채점, null은 건너뛰기(오답과 같게 기록)
- 맞히면 correct(복습 간격에 따라 다시 출제), 틀리거나 건너뛰면 retry(틀린 문항을 다음 날부터 다시 출제)
- 같은 단어는 하루 1번만 기록에 반영. 다시 제출하면 기록을 바꾸지 않고 채점 결과만 응답
- 반영한 답안은 답안 기록(user_word_answers)에 풀이일·문항·결과로 남김 (단어장 테스트 기록)
- 반영한 답안이 그 문항의 첫 답안이면 사용자 점수·문항 점수 갱신 (app.skill, 첫 레슨 평가를 마친 뒤부터)
- 단어를 처음 맞히면 코인 지급 (단어마다 1번, store.service.award_coins)
- 기록에 반영한 정답은 경험치 지급 (app.xp)과 학습 주간 리더보드 1점 (app.leaderboard, 같은 문항은 한 주에 1번)

챗봇 잠금: 회원이 레슨을 시작하면(이어서 하기 포함) 챗봇 잠금(app.chat.state.lock_for_quiz), 레슨 완료 API가 해제
- 중간에 나가면 30분 뒤 자동 해제. 체험 레슨은 잠금 없음

다시 보기 (GET /api/learn/lessons/{id}?round=회차): 완료한 레슨에서 출제된 단어의 카드만. 기록을 바꾸지 않음
- round를 주지 않으면 마지막으로 완료한 회차
학습 홈 (GET /api/learn/today), 챕터 목록 (GET /api/learn/chapters)
- 챕터 목록의 correct_lessons: 카드 단어를 모두 맞힌 상태인 레슨 (학습 탭 아래에 접어 두는 '맞힌 레슨')
  - 틀린 단어가 생기면 빠지고, 그 단어를 다시 맞히면 돌아옴

- 날짜는 한국 시간 기준. 로그인 사용자만
  - 예외: 레슨 시작(today)·답안 채점은 비로그인이면 체험 레슨으로 처리 (app/trial.py)
- 경험치·레벨·연속 달성 주는 app.xp, 배지는 app.badges (레슨 완료 때 지급)
'''

import random
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user_id, get_member_or_guest
from app.chat.state import lock_for_quiz
from app.db import get_db
from app.errors import AppError
from app.leaderboard import add_point
from app.learn import (EXTRA_DAILY_LIMIT, FIRST_CHAPTERS, LESSON_ORDER, latest_progress, remaining_extra,
                       today_kst)
from app.models import (Glossary, LearnChapter, LearnLesson, LearnLessonWord, LearnQuestion, UserLearning,
                        UserLessonProgress, UserWord, UserWordAnswer)
from app.skill import apply_answer, choose, question_ratings, user_rating
from app.store.service import award_coins, grant_badges
from app.xp import WEEK_GOAL, XP_CORRECT, add_xp, current_streak

LESSON_QUESTIONS = 5
LESSON_REVIEWS = 2  # 테스트 5문제 중 복습 문항 최대 수
REVIEW_DAYS = (5, 15, 30)  # 맞힌 횟수(1, 2, 3번)별로 다음 복습까지의 날 수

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
    words: list[str]  # 레슨을 시작하면 카드와 테스트에 나올 단어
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
    today_lesson: TodayLesson | None  # 오늘의 레슨 (오늘 시작했으면 그 레슨, 아니면 다음에 나올 레슨). 나올 레슨이 없으면 null
    retry_count: int  # 다음 테스트에 다시 나올 단어 수
    extra_remaining: int  # 오늘 남은 추가 학습 횟수. 오늘의 레슨을 마치기 전이거나 더 나올 레슨이 없으면 0
    next_extra: LessonBrief | None  # 추가 학습으로 할 다음 레슨
    lessons_left: bool  # 오늘이나 내일 나올 레슨이 있는지 (오늘 횟수를 다 썼어도 true, 오늘 틀린 단어도 포함)
    week: Week
    chapter: ChapterProgress | None  # 지금 진행 중인 챕터


class ChapterLesson(BaseModel):
    lesson_id: int
    seq: int
    title: str
    status: Literal['done', 'in_progress', 'open', 'locked']


class CorrectLesson(BaseModel):
    lesson_id: int
    round_no: int  # 2 이상이면 반복 레슨
    seq: int
    title: str  # 카드 단어를 이은 제목


class Chapter(BaseModel):
    chapter_no: int
    title: str
    status: Literal['done', 'open', 'locked']
    lessons: list[ChapterLesson]
    correct_lessons: list[CorrectLesson]


# ---------- 진도 ----------

class Progress:
    '''회원의 레슨 진도: 검수 완료 레슨 순서, 진행 기록, 열린 챕터'''

    def __init__(self, db: Session, user_id: int):
        self.lessons = db.scalars(select(LearnLesson).where(LearnLesson.reviewed.is_(True))
                                  .order_by(*LESSON_ORDER)).all()
        # 회차 순 진행 기록. rows는 레슨별 가장 최근 회차
        self.sessions = db.scalars(select(UserLessonProgress).where(UserLessonProgress.user_id == user_id)
                                   .order_by(UserLessonProgress.round_no)).all()
        self.rows = {p.lesson_id: p for p in self.sessions}
        self.finished = {p.lesson_id for p in self.sessions if p.completed_at is not None}
        self.titles = {c.chapter_no: c.title for c in db.scalars(select(LearnChapter))}
        self.open_chapters = set(FIRST_CHAPTERS)
        if all(self.done(lesson) for lesson in self.lessons if lesson.chapter_no in FIRST_CHAPTERS):
            self.open_chapters |= {lesson.chapter_no for lesson in self.lessons}

    def done(self, lesson: LearnLesson) -> bool:
        return lesson.lesson_id in self.finished

    def unfinished(self, lesson: LearnLesson) -> UserLessonProgress | None:
        '''시작만 하고 마치지 않은 진행 기록'''
        row = self.rows.get(lesson.lesson_id)
        return row if row is not None and row.completed_at is None else None

    def next_lesson(self) -> LearnLesson | None:
        return next((lesson for lesson in self.lessons if not self.done(lesson)), None)

    def brief(self, lesson: LearnLesson) -> LessonBrief:
        return LessonBrief(lesson_id=lesson.lesson_id, chapter_no=lesson.chapter_no,
                           chapter_title=self.titles.get(lesson.chapter_no, ''), seq=lesson.seq, title=lesson.title)

    def today_rows(self, today: date, kind: str) -> list[UserLessonProgress]:
        return [p for p in self.sessions if p.learned_on == today and p.session_kind == kind]


def lesson_words(db: Session, lesson_id: int) -> list[LearnLessonWord]:
    return db.scalars(select(LearnLessonWord).where(LearnLessonWord.lesson_id == lesson_id)
                      .order_by(LearnLessonWord.word_no)).all()


def question_words(db: Session, question_ids: list[int]) -> list[tuple[str, str]]:
    '''문항 ID → 문항의 (단어, 분류). 같은 순서이며 삭제된 문항은 제외'''
    found = {i: (term, category) for i, term, category in db.execute(
        select(LearnQuestion.question_id, LearnQuestion.term, LearnQuestion.term_category)
        .where(LearnQuestion.question_id.in_(question_ids)))}
    return [found[i] for i in question_ids if i in found]


def word_cards(db: Session, keys: list[tuple[str, str]]) -> list[Word]:
    found = {(g.term, g.category): g for g in db.scalars(select(Glossary).where(Glossary.term.in_({t for t, _ in keys})))}
    words = []
    for g in (found[k] for k in keys):
        card = g.card or {}
        words.append(Word(term=g.term, english=g.english, explanation=g.explanation,
                          example=card.get('example'), related=card.get('related') or []))
    return words


def brief_of(db: Session, progress: Progress, lesson: LearnLesson,
             keys: list[tuple[str, str]]) -> tuple[LessonBrief, list[tuple[str, str]]]:
    '''출제 단어(keys)로 제목을 맞춘 레슨 요약과 카드 단어. 출제 단어가 없으면 레슨에 정해진 제목과 단어'''
    brief = progress.brief(lesson)
    if not keys:
        return brief, [(w.term, w.category) for w in lesson_words(db, lesson.lesson_id)]
    return brief.model_copy(update={'title': '·'.join(term for term, _ in keys)}), keys


def cards_of(db: Session, progress: Progress, lesson: LearnLesson, question_ids: list[int]) -> dict:
    '''레슨 요약과 단어 카드. 카드는 출제 문항의 단어 (문항과 1:1, 같은 순서)'''
    brief, keys = brief_of(db, progress, lesson, question_words(db, question_ids))
    return {**brief.model_dump(), 'words': word_cards(db, keys)}


# ---------- 레슨 시작 ----------

def word_questions(db: Session, words: list[UserWord | LearnLessonWord]) -> dict[tuple[str, str], list[LearnQuestion]]:
    '''단어별 낼 수 있는 단어 문항 (한 번에 조회)

    - 검수 완료 여부(reviewed)는 보지 않음. 출제 중지 문항과 검수 결과가 수정 필요·폐기인 문항만 제외
      (admin_core.db.serving_state와 같은 기준)
    '''
    if not words:
        return {}
    found: dict[tuple[str, str], list[LearnQuestion]] = {}
    for q in db.scalars(select(LearnQuestion)
                        .where(LearnQuestion.purpose == 'word', LearnQuestion.paused.is_(False),
                               or_(LearnQuestion.review_result.is_(None), LearnQuestion.review_result == 'pass'),
                               LearnQuestion.term.in_({w.term for w in words}))
                        .order_by(LearnQuestion.question_id)):
        found.setdefault((q.term, q.term_category), []).append(q)
    return found


def review_on(w: UserWord) -> date:
    '''맞힌 단어를 복습할 날'''
    return w.last_answered_on + timedelta(days=REVIEW_DAYS[w.correct_count - 1])


def review_questions(db: Session, w: UserWord, same: list[LearnQuestion]) -> list[LearnQuestion]:
    '''복습에 낼 문항 후보: 아직 풀지 않은 문항. 모두 풀었으면 마지막에 푼 문항만 제외, 문항이 1개뿐이면 그 문항'''
    solved = db.scalars(select(UserWordAnswer.question_id)
                        .where(UserWordAnswer.user_id == w.user_id, UserWordAnswer.term == w.term,
                               UserWordAnswer.category == w.category).order_by(UserWordAnswer.solved_on)).all()
    return ([q for q in same if q.question_id not in solved]
            or [q for q in same if q.question_id != solved[-1]] or same)


def word_queue(db: Session, user_id: int, today: date) -> list[UserWord]:
    '''출제할 순서의 단어: 다시 나올 단어, 복습할 단어, 테스트 전 단어 (모듈 설명 참고)'''
    # 같은 조건이면 배운 날, 레슨 순서, 카드 순서
    in_lesson_order = (select(UserWord)
                       .join(LearnLessonWord, (LearnLessonWord.term == UserWord.term)
                             & (LearnLessonWord.category == UserWord.category))
                       .join(LearnLesson, LearnLesson.lesson_id == LearnLessonWord.lesson_id)
                       .where(UserWord.user_id == user_id))
    order = (UserWord.learned_on, *LESSON_ORDER, LearnLessonWord.word_no)
    retry = db.scalars(in_lesson_order.where(UserWord.status == 'retry', UserWord.last_wrong_on < today)
                       .order_by(UserWord.last_wrong_on, *order)).all()
    correct = db.scalars(in_lesson_order.where(UserWord.status == 'correct',
                                               UserWord.correct_count.between(1, len(REVIEW_DAYS)),
                                               UserWord.last_answered_on <= today - timedelta(days=REVIEW_DAYS[0]))
                         .order_by(*order)).all()
    review = sorted((w for w in correct if review_on(w) <= today), key=review_on)
    pool = word_questions(db, review)  # 낼 문항이 없는 단어가 복습 칸을 차지하지 않게 먼저 제외
    review = [w for w in review if (w.term, w.category) in pool][:LESSON_REVIEWS]
    untested = db.scalars(in_lesson_order.where(UserWord.status == 'untested').order_by(*order)).all()
    return [*retry, *review, *untested]


def pick_questions(db: Session, user_id: int, today: date, rng: random.Random) -> list[int]:
    '''테스트 문제 고르기: 출제할 순서의 앞 5개 단어에서 1문항씩'''
    queue = word_queue(db, user_id, today)
    pool = word_questions(db, queue)
    queue = [w for w in queue if (w.term, w.category) in pool][:LESSON_QUESTIONS]
    rating = user_rating(db, user_id)
    ratings = question_ratings(db, [q for w in queue for q in pool[(w.term, w.category)]])
    picked = []
    for w in queue:
        same = pool[(w.term, w.category)]
        if w.status == 'correct':
            same = review_questions(db, w, same)
        q = next((q for q in same if q.question_id == w.retry_question_id), None)  # 틀린 문항 그대로
        # 테스트 전·복습 단어이거나, 틀린 문항이 출제 중지됐으면 단어의 문항 중에서 선택
        picked.append((q or choose(same, ratings, rating, rng)).question_id)
    return picked


def lesson_to_start(db: Session, user_id: int, progress: Progress, today: date) -> LearnLesson | None:
    '''다음에 나올 레슨: 진도상 다음 레슨. 모두 마쳤으면 시작만 한 반복 레슨, 없으면 출제할 첫 단어가 든 레슨'''
    lesson = progress.next_lesson() or next((x for x in progress.lessons if progress.unfinished(x)), None)
    if lesson is not None or not progress.lessons:
        return lesson
    queue = word_queue(db, user_id, today)
    pool = word_questions(db, queue)
    word = next((w for w in queue if (w.term, w.category) in pool), None)
    if word is None:
        return None
    lesson_id = db.scalar(select(LearnLessonWord.lesson_id).where(LearnLessonWord.term == word.term,
                                                                  LearnLessonWord.category == word.category))
    # 단어가 든 레슨이 검수 취소됐으면 마지막 레슨으로 기록
    return next((x for x in progress.lessons if x.lesson_id == lesson_id), progress.lessons[-1])


def upcoming_words(db: Session, user_id: int, progress: Progress, lesson: LearnLesson, today: date) -> list[tuple[str, str]]:
    '''레슨을 (이어서) 시작하면 나올 단어. 시작한 레슨은 고정된 문항의 단어, 아니면 pick_questions가 고를 단어'''
    row = progress.unfinished(lesson)
    if row is not None:
        return question_words(db, list(row.question_ids))
    known = set(db.execute(select(UserWord.term, UserWord.category).where(UserWord.user_id == user_id)).all())
    new = [w for w in lesson_words(db, lesson.lesson_id) if (w.term, w.category) not in known]  # 시작할 때 추가될 단어
    queue = [*word_queue(db, user_id, today), *new]
    pool = word_questions(db, queue)
    return [(w.term, w.category) for w in queue if (w.term, w.category) in pool][:LESSON_QUESTIONS]


def questions_of(db: Session, user_id: int, progress_row: UserLessonProgress) -> list[Question]:
    ids = list(progress_row.question_ids)
    by_id = {q.question_id: q for q in db.scalars(select(LearnQuestion).where(LearnQuestion.question_id.in_(ids)))}
    # 단어 → 이 레슨을 시작한 날 전의 마지막 답안 결과 (날짜순으로 넣어 마지막 값이 남음)
    last = {(term, category): result for term, category, result in db.execute(
        select(UserWordAnswer.term, UserWordAnswer.category, UserWordAnswer.result)
        .where(UserWordAnswer.user_id == user_id, UserWordAnswer.solved_on < progress_row.learned_on)
        .order_by(UserWordAnswer.solved_on))}
    out = []
    for qid in ids:
        q = by_id.get(qid)
        if q is None:
            continue
        # 마지막 답안이 오답·건너뛰기인 단어 = 다시 내는 문항. 맞힌 뒤의 복습 문항은 해당하지 않음
        retry = last.get((q.term, q.term_category), 'correct') != 'correct'
        out.append(Question(question_id=q.question_id, term=q.term, level=q.level, qtype=q.qtype, prompt=q.prompt,
                            materials=q.materials, choices=q.choices, retry=retry))
    return out


def target_lesson(db: Session, user_id: int, progress: Progress, key: str, today: date) -> LearnLesson:
    if key in ('today', 'next'):
        lesson = lesson_to_start(db, user_id, progress, today)
        if lesson is None:
            raise AppError(409, 'ALL_LESSONS_DONE', '지금 나올 레슨이 없어요. 틀린 단어와 복습할 단어는 다음에 다시 나와요')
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
        lesson = target_lesson(db, user_id, progress, key, today)
        row = progress.unfinished(lesson)  # 전날 시작하고 마치지 않은 레슨이면 같은 기록을 오늘 것으로
        for w in lesson_words(db, lesson.lesson_id):
            if db.get(UserWord, (user_id, w.term, w.category)) is None:
                db.add(UserWord(user_id=user_id, term=w.term, category=w.category, learned_on=today))
        db.flush()
        if row is None:
            last = progress.rows.get(lesson.lesson_id)  # 있으면 이미 마친 레슨의 반복
            row = UserLessonProgress(user_id=user_id, lesson_id=lesson.lesson_id, session_kind=kind, learned_on=today,
                                     round_no=last.round_no + 1 if last else 1,
                                     question_ids=pick_questions(db, user_id, today, rng or random.Random()))
            db.add(row)
        else:
            row.session_kind, row.learned_on = kind, today
        db.commit()

    extra_used = sum(p is not row for p in extras)  # 이 레슨 전에 오늘 시작한 추가 학습 수 (화면은 +1해서 'N/4회'로 표시)
    return LessonStart(**cards_of(db, progress, lesson, list(row.question_ids)), kind=kind, extra_used_today=extra_used,
                       questions=questions_of(db, user_id, row))


# ---------- 답안 채점 ----------

def grade(db: Session, user_id: int, body: AnswerIn, today: date) -> AnswerOut:
    row = latest_progress(db, user_id, body.lesson_id)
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

def review_lesson(db: Session, user_id: int, lesson_id: int, round_no: int | None = None) -> LessonCards:
    progress = Progress(db, user_id)
    lesson = next((lesson for lesson in progress.lessons if lesson.lesson_id == lesson_id), None)
    if lesson is None:
        raise AppError(404, 'LESSON_NOT_FOUND', '없는 레슨이에요')
    done = [p for p in progress.sessions if p.lesson_id == lesson_id and p.completed_at is not None
            and round_no in (None, p.round_no)]
    if not done:
        raise AppError(403, 'LESSON_LOCKED', '레슨을 마친 뒤 다시 볼 수 있어요')
    return LessonCards(**cards_of(db, progress, lesson, list(done[-1].question_ids)))


def lessons_done_on(db: Session, user_id: int, day: date) -> list[tuple[int, LessonCards]]:
    '''그날 완료한 레슨의 (회차, 카드). 추가 학습과 반복 레슨도 포함하며 완료한 순서'''
    progress = Progress(db, user_id)
    lessons = {lesson.lesson_id: lesson for lesson in progress.lessons}
    done = sorted((p for p in progress.sessions
                   if p.learned_on == day and p.completed_at is not None and p.lesson_id in lessons),
                  key=lambda p: p.completed_at)
    return [(p.round_no, LessonCards(**cards_of(db, progress, lessons[p.lesson_id], list(p.question_ids)))) for p in done]


def week_of(db: Session, user_id: int, progress: Progress, today: date) -> Week:
    monday = today - timedelta(days=today.weekday())
    done_days = {p.learned_on for p in progress.sessions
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
    nxt = lesson_to_start(db, user_id, progress, today)
    by_id = {lesson.lesson_id: lesson for lesson in progress.lessons}
    lesson = by_id.get(todays[0].lesson_id) if todays else nxt
    today_lesson = None
    if lesson is not None:
        keys = (question_words(db, list(todays[0].question_ids)) if todays
                else upcoming_words(db, user_id, progress, lesson, today))
        brief, keys = brief_of(db, progress, lesson, keys)
        today_lesson = TodayLesson(**brief.model_dump(), words=[term for term, _ in keys],
                                   completed=bool(todays) and todays[0].completed_at is not None)
    retry_count = len(db.scalars(select(UserWord.term).where(UserWord.user_id == user_id, UserWord.status == 'retry',
                                                             UserWord.last_wrong_on < today)).all())
    extra = remaining_extra(db, user_id, today) if nxt is not None else 0
    next_extra = None
    if extra:
        next_extra, _ = brief_of(db, progress, nxt, upcoming_words(db, user_id, progress, nxt, today))
    # 오늘 틀린 단어는 내일부터 나오므로, 오늘 나올 레슨이 없으면 내일 기준으로 한 번 더 확인
    lessons_left = nxt is not None or lesson_to_start(db, user_id, progress, today + timedelta(days=1)) is not None
    current = nxt or (progress.lessons[-1] if progress.lessons else None)
    return LearnToday(
        graduated=graduated, today_lesson=today_lesson, retry_count=retry_count, extra_remaining=extra,
        next_extra=next_extra, lessons_left=lessons_left,
        week=week_of(db, user_id, progress, today),
        chapter=chapter_progress(db, user_id, progress, current.chapter_no) if current else None)


def correct_lessons(db: Session, user_id: int, progress: Progress) -> dict[int, list[CorrectLesson]]:
    '''챕터별 맞힌 레슨: 완료했고 카드 단어가 모두 맞힌 상태인 레슨 (레슨 순서)

    - 반복 레슨은 앞의 맞힌 레슨에 없는 단어가 있을 때만 포함 (같은 단어만 반복한 레슨이 쌓이지 않게)
    '''
    correct = set(db.execute(select(UserWord.term, UserWord.category)
                             .where(UserWord.user_id == user_id, UserWord.status == 'correct')).all())
    done = [p for p in progress.sessions if p.completed_at is not None]
    ids = {i for p in done for i in p.question_ids}
    by_question = {i: (term, category) for i, term, category in db.execute(
        select(LearnQuestion.question_id, LearnQuestion.term, LearnQuestion.term_category)
        .where(LearnQuestion.question_id.in_(ids)))}
    own: dict[int, list[tuple[str, str]]] = {}  # 문항 기록이 없는 레슨은 레슨에 정해진 단어
    for w in db.scalars(select(LearnLessonWord).order_by(LearnLessonWord.word_no)):
        own.setdefault(w.lesson_id, []).append((w.term, w.category))
    order = {lesson.lesson_id: (i, lesson) for i, lesson in enumerate(progress.lessons)}
    out: dict[int, list[CorrectLesson]] = {}
    seen = set()
    for p in sorted((p for p in done if p.lesson_id in order), key=lambda p: (p.round_no, order[p.lesson_id][0])):
        lesson = order[p.lesson_id][1]
        words = [by_question[i] for i in p.question_ids if i in by_question] or own.get(p.lesson_id, [])
        if not set(words) <= correct or (p.round_no > 1 and set(words) <= seen):
            continue
        seen.update(words)
        out.setdefault(lesson.chapter_no, []).append(CorrectLesson(
            lesson_id=p.lesson_id, round_no=p.round_no, seq=lesson.seq, title='·'.join(term for term, _ in words)))
    return out


def chapters(db: Session, user_id: int) -> list[Chapter]:
    progress = Progress(db, user_id)
    correct = correct_lessons(db, user_id, progress)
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
        out.append(Chapter(chapter_no=c.chapter_no, title=c.title, status=status, lessons=lessons,
                           correct_lessons=correct.get(c.chapter_no, [])))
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
def get_review(lesson_id: int, round_no: int | None = Query(None, alias='round'),
               user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return review_lesson(db, user_id, lesson_id, round_no)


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
