'''체험 모드 레슨 (F-01, docs/tech_spec.md 6-4·6-6)

- 비로그인 사용자는 1장 첫 레슨(검수 완료 레슨 순서의 첫 레슨)을 맨 처음 1번만 할 수 있음
- 레슨 시작·답안 채점·레슨 완료는 회원과 같은 API로 받고(app/lessons.py, app/learn.py), 비로그인이면 이 모듈이 처리
- 기록은 체험 세션의 data.trial에만 보관하고 DB 학습 테이블에는 쓰지 않음 (app/auth.py guest_session)
  - {'lesson_id', 'started_on', 'question_ids', 'answers': {문항 ID: 결과}, 'completed'}
- 시작: 마친 체험이 있으면 403 TRIAL_ALREADY_USED. 시작만 했으면 같은 문제로 이어서
  - 테스트 문제는 레슨 단어마다 검수 완료 단어 문항 1개 무작위 (문항 없는 단어는 건너뜀)
- 채점: 회원과 같은 응답. 같은 문항은 처음 제출한 결과만 기록
- 완료: completed 표시. 경험치·코인·배지는 없으므로 0으로 응답
- 요약(GET /api/learn/trial): 마친 체험 기록 (레슨, 맞힌 수, 단어). 로그인 직후 POP-02가 같은 기록을 보여 주도록 로그인 세션에서도 응답
'''

import random

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import current_session, guest_session, now_utc
from app.db import get_db
from app.errors import AppError
from app.learn import LessonComplete, today_kst
from app.models import LearnLessonWord, LearnQuestion, ServerSession
from app.lessons import AnswerIn, AnswerOut, LessonStart, Progress, Question, cards_of, word_questions

router = APIRouter(prefix='/api')


class TrialRecord(BaseModel):
    lesson_id: int
    chapter_no: int
    chapter_title: str
    seq: int
    title: str
    correct: int
    total: int  # 테스트 문제 수
    words: list[str]  # 체험한 단어 (카드 순서)


def _save(row: ServerSession, trial: dict) -> None:
    # JSON 열은 안쪽 값을 바꿔도 변경으로 감지되지 않아 새 dict로 교체
    row.data = {**(row.data or {}), 'trial': trial}


def first_lesson(db: Session):
    progress = Progress(db, None)  # 회원 기록이 없는 진도 = 첫 레슨부터
    if not progress.lessons:
        raise AppError(404, 'LESSON_NOT_FOUND', '아직 준비된 레슨이 없어요')
    return progress, progress.lessons[0]


def trial_start(db: Session, request: Request, response: Response, rng: random.Random | None = None) -> LessonStart:
    row = guest_session(request, response, db, create=True)
    trial = (row.data or {}).get('trial')
    if trial and trial.get('completed'):
        raise AppError(403, 'TRIAL_ALREADY_USED', '체험은 1번만 할 수 있어요. 로그인하면 기록이 저장되고 다음 레슨이 열려요')
    progress, lesson = first_lesson(db)
    if not trial or trial['lesson_id'] != lesson.lesson_id:
        rng = rng or random.Random()
        words = db.scalars(select(LearnLessonWord).where(LearnLessonWord.lesson_id == lesson.lesson_id)
                           .order_by(LearnLessonWord.word_no)).all()
        pool = word_questions(db, words)
        ids = [rng.choice(pool[(w.term, w.category)]).question_id for w in words if pool.get((w.term, w.category))]
        trial = {'lesson_id': lesson.lesson_id, 'started_on': today_kst().isoformat(), 'question_ids': ids,
                 'answers': {}, 'completed': False}
        _save(row, trial)
    db.commit()
    by_id = {q.question_id: q for q in db.scalars(select(LearnQuestion)
                                                  .where(LearnQuestion.question_id.in_(trial['question_ids'])))}
    questions = [Question(question_id=q.question_id, term=q.term, level=q.level, qtype=q.qtype, prompt=q.prompt,
                          materials=q.materials, choices=q.choices, retry=False)
                 for q in (by_id.get(i) for i in trial['question_ids']) if q is not None]
    return LessonStart(**cards_of(db, progress, lesson), kind='today', extra_used_today=0, questions=questions)


def _started(db: Session, request: Request, response: Response, lesson_id: int) -> tuple[ServerSession, dict]:
    row = guest_session(request, response, db, create=False)
    trial = (row.data or {}).get('trial') if row is not None else None
    if not trial or trial['lesson_id'] != lesson_id:
        raise AppError(409, 'LESSON_NOT_STARTED', '레슨을 먼저 시작해 주세요')
    return row, trial


def trial_grade(db: Session, request: Request, response: Response, body: AnswerIn) -> AnswerOut:
    row, trial = _started(db, request, response, body.lesson_id)
    q = db.get(LearnQuestion, body.question_id)
    if q is None or body.question_id not in trial['question_ids']:
        raise AppError(404, 'QUESTION_NOT_FOUND', '이 레슨의 문제가 아니에요')
    result = 'skipped' if body.answer is None else 'correct' if body.answer == q.answer else 'wrong'
    if not trial.get('completed') and str(q.question_id) not in trial['answers']:  # 처음 제출한 결과만 기록
        _save(row, {**trial, 'answers': {**trial['answers'], str(q.question_id): result}})
    db.commit()
    return AnswerOut(question_id=q.question_id, result=result, answer=q.answer, explanation=q.explanation,
                     source_url=q.source_url)


def trial_complete(db: Session, request: Request, response: Response, lesson_id: int) -> LessonComplete:
    row, trial = _started(db, request, response, lesson_id)
    if not trial.get('completed'):
        _save(row, {**trial, 'completed': True, 'completed_at': now_utc().isoformat()})
    db.commit()
    return LessonComplete(lesson_id=lesson_id, remaining_extra=0, chapter_completed=False, unlocked_chapter=None,
                          course_completed=False, completed_on=None, xp_gained=0, xp=0, level=1, level_xp=0,
                          new_badges=[])


def trial_record(db: Session, row: ServerSession | None) -> TrialRecord | None:
    '''세션의 마친 체험 기록 요약. 없거나 마치지 않았으면 None'''
    trial = (row.data or {}).get('trial') if row is not None else None
    if not trial or not trial.get('completed'):
        return None
    progress, _ = first_lesson(db)
    lesson = next((x for x in progress.lessons if x.lesson_id == trial['lesson_id']), None)
    if lesson is None:  # 관리자가 레슨을 검수 취소한 경우
        return None
    brief = progress.brief(lesson)
    words = db.scalars(select(LearnLessonWord.term).where(LearnLessonWord.lesson_id == lesson.lesson_id)
                       .order_by(LearnLessonWord.word_no)).all()
    correct = sum(r == 'correct' for r in trial['answers'].values())
    return TrialRecord(**brief.model_dump(), correct=correct, total=len(trial['question_ids']), words=list(words))


@router.get('/learn/trial', response_model=TrialRecord | None)
def get_trial(request: Request, response: Response, db: Session = Depends(get_db)):
    row = current_session(request, db)
    if row is not None and row.user_id is None:
        row = guest_session(request, response, db, create=False)  # 만료된 체험 세션은 지움
        db.commit()
    return trial_record(db, row)
