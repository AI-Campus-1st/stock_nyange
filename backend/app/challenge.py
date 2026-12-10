'''도전: 자료 세트 목록·세트 조회·답안 채점 (F-44, docs/tech_spec.md 6-6)

열림
- 챕터의 검수 완료 레슨을 모두 완료하면 그 챕터의 도전(자료 세트·실데이터 유형)이 열림
- 잠긴 챕터의 세트 조회·답안 제출은 403 LESSON_LOCKED

목록 (GET /api/challenge/types)
- 챕터마다 검수 완료 자료 세트와 실데이터 유형(6-7), 열림 여부, 푼 수·정답률
- 푼 수 = 한 번이라도 푼 서로 다른 문항 수, 정답률 = 문항별 마지막 답안 중 정답 비율(%, 반올림). 푼 문항이 없으면 null
- 실데이터 유형은 검수 완료 문항이 없으면 data_status = not_available

세트 조회 (GET /api/challenge/sets/{id})
- 세트 1개와 검수 완료 문항(세트 안 순서). 정답·해설·근거는 내려주지 않음
- 조회하면 챗봇 잠금(app.chat.state.lock_for_quiz). 세트 마지막 문항 답안을 내면 해제, 중간에 나가면 30분 뒤 자동 해제

답안 채점 (POST /api/challenge/answers)
- 보기 번호('1'부터)로 채점. 횟수 제한 없이 제출할 때마다 풀이 기록(user_challenge_attempts) 1행
- 정답 번호·해설·근거는 이 응답에서 처음 내려줌
- 경험치·코인은 지급하지 않음
'''

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.chat.state import lock_for_quiz, unlock_quiz
from app.db import get_db
from app.errors import AppError
from app.lessons import Progress
from app.models import Glossary, LearnChallengeSet, LearnChapter, LearnQuestion, UserChallengeAttempt

router = APIRouter(prefix='/api/challenge')

# 실데이터 문항 유형 (docs/tech_spec.md 6-7): 챕터 → [(qtype, 이름)]
REALDATA_TYPES = {
    1: [('vol_pick', '변동폭 큰 종목'), ('mdd_range', '최대낙폭 구간'), ('mcap_order', '시가총액 순서')],
    3: [('jump_cause', '원인 공시'), ('risk_type', '공시 위험 유형')],
}


# ---------- 응답 모양 ----------

class Stats(BaseModel):
    solved: int
    correct_rate: int | None


class SetItem(Stats):
    set_id: int
    title: str | None
    question_count: int


class TypeItem(Stats):
    qtype: str
    name: str
    question_count: int
    data_status: Literal['ok', 'not_available']


class ChallengeChapter(BaseModel):
    chapter_no: int
    title: str
    open: bool
    sets: list[SetItem]
    types: list[TypeItem]


class ChallengeTypes(BaseModel):
    chapters: list[ChallengeChapter]


class Source(BaseModel):
    type: str
    title: str | None
    publisher: str | None
    published_at: date | None
    url: str


class Prereq(BaseModel):
    term: str
    category: str | None


class SetQuestion(BaseModel):
    question_id: int
    seq: int | None
    stage: str | None
    prompt: str
    choices: list[str]
    prereq: list[Prereq]


class ChallengeSet(BaseModel):
    set_id: int
    chapter_no: int
    title: str | None
    passage: str
    passage_format: str
    source: Source
    questions: list[SetQuestion]


class ChallengeAnswerIn(BaseModel):
    question_id: int
    answer: str


class ChallengeAnswerOut(BaseModel):
    question_id: int
    result: Literal['correct', 'wrong']
    answer: str  # 정답 보기 번호
    explanation: str
    evidence: dict | None


# ---------- 계산 ----------

def done_chapters(progress: Progress) -> set[int]:
    '''검수 완료 레슨을 모두 완료한 챕터 번호'''
    chapters = {lesson.chapter_no for lesson in progress.lessons}
    return {no for no in chapters
            if all(progress.done(lesson) for lesson in progress.lessons if lesson.chapter_no == no)}


def require_open(db: Session, user_id: int, chapter_no: int) -> None:
    if chapter_no not in done_chapters(Progress(db, user_id)):
        raise AppError(403, 'LESSON_LOCKED', f'{chapter_no}장 레슨을 모두 완료하면 열려요')


def last_results(db: Session, user_id: int) -> dict[int, bool]:
    '''문항 ID → 그 문항 마지막 답안의 정답 여부'''
    rows = db.execute(select(UserChallengeAttempt.question_id, UserChallengeAttempt.correct)
                      .where(UserChallengeAttempt.user_id == user_id)
                      .order_by(UserChallengeAttempt.answered_at, UserChallengeAttempt.attempt_id)).all()
    return {qid: correct for qid, correct in rows}  # 뒤에 온 답안이 앞의 값을 덮어써 마지막 답안만 남음


def stats_of(question_ids: list[int], results: dict[int, bool]) -> dict:
    solved = [results[q] for q in question_ids if q in results]
    rate = round(sum(solved) * 100 / len(solved)) if solved else None
    return {'solved': len(solved), 'correct_rate': rate}


def challenge_types(db: Session, user_id: int) -> ChallengeTypes:
    opened = done_chapters(Progress(db, user_id))
    results = last_results(db, user_id)
    questions = db.execute(select(LearnQuestion.question_id, LearnQuestion.set_id, LearnQuestion.qtype)
                           .where(LearnQuestion.purpose == 'challenge', LearnQuestion.reviewed.is_(True))).all()
    by_set, by_type = {}, {}
    for qid, set_id, qtype in questions:
        if set_id is not None:
            by_set.setdefault(set_id, []).append(qid)
        else:
            by_type.setdefault(qtype, []).append(qid)

    sets = db.scalars(select(LearnChallengeSet).where(LearnChallengeSet.reviewed.is_(True))
                      .order_by(LearnChallengeSet.chapter_no, LearnChallengeSet.set_id)).all()
    out = []
    for c in db.scalars(select(LearnChapter).order_by(LearnChapter.chapter_no)):
        set_items = [SetItem(set_id=s.set_id, title=s.title, question_count=len(by_set.get(s.set_id, [])),
                             **stats_of(by_set.get(s.set_id, []), results))
                     for s in sets if s.chapter_no == c.chapter_no and by_set.get(s.set_id)]
        type_items = [TypeItem(qtype=qtype, name=name, question_count=len(by_type.get(qtype, [])),
                               data_status='ok' if by_type.get(qtype) else 'not_available',
                               **stats_of(by_type.get(qtype, []), results))
                      for qtype, name in REALDATA_TYPES.get(c.chapter_no, [])]
        out.append(ChallengeChapter(chapter_no=c.chapter_no, title=c.title, open=c.chapter_no in opened,
                                    sets=set_items, types=type_items))
    return ChallengeTypes(chapters=out)


def prereq_of(db: Session, questions: list[LearnQuestion]) -> dict[str, str]:
    '''선수 용어 → 용어 사전 분류. 같은 용어가 여러 분류에 있으면 가나다순 첫 분류'''
    terms = {t for q in questions for t in (q.prereq_terms or [])}
    rows = db.execute(select(Glossary.term, func.min(Glossary.category))
                      .where(Glossary.term.in_(terms)).group_by(Glossary.term)).all() if terms else []
    return dict(rows)


def challenge_set(db: Session, request: Request, user_id: int, set_id: int) -> ChallengeSet:
    s = db.get(LearnChallengeSet, set_id)
    if s is None or not s.reviewed:
        raise AppError(404, 'SET_NOT_FOUND', '자료 세트를 찾을 수 없어요')
    require_open(db, user_id, s.chapter_no)
    questions = db.scalars(select(LearnQuestion)
                           .where(LearnQuestion.set_id == set_id, LearnQuestion.purpose == 'challenge',
                                  LearnQuestion.reviewed.is_(True))
                           .order_by(LearnQuestion.set_seq, LearnQuestion.question_id)).all()
    if not questions:
        raise AppError(404, 'SET_NOT_FOUND', '자료 세트를 찾을 수 없어요')
    categories = prereq_of(db, questions)
    lock_for_quiz(db, request, user_id)
    return ChallengeSet(
        set_id=s.set_id, chapter_no=s.chapter_no, title=s.title, passage=s.passage, passage_format=s.passage_format,
        source=Source(type=s.source_type, title=s.source_title, publisher=s.publisher, published_at=s.published_at,
                      url=s.source_url),
        questions=[SetQuestion(question_id=q.question_id, seq=q.set_seq, stage=q.stage, prompt=q.prompt,
                               choices=q.choices or [],
                               prereq=[Prereq(term=t, category=categories.get(t)) for t in (q.prereq_terms or [])])
                   for q in questions])


def grade_challenge(db: Session, request: Request, user_id: int, body: ChallengeAnswerIn) -> ChallengeAnswerOut:
    q = db.get(LearnQuestion, body.question_id)
    if q is None or q.purpose != 'challenge' or not q.reviewed:
        raise AppError(404, 'QUESTION_NOT_FOUND', '문제를 찾을 수 없어요')
    require_open(db, user_id, q.chapter_no)
    if body.answer not in {str(i) for i in range(1, len(q.choices or []) + 1)}:
        raise AppError(422, 'INVALID_ANSWER', '보기 번호로 답해 주세요')
    correct = body.answer == q.answer
    db.add(UserChallengeAttempt(user_id=user_id, question_id=q.question_id, answer=body.answer, correct=correct))
    db.commit()
    if q.set_id is not None:
        last_seq = db.scalar(select(func.max(LearnQuestion.set_seq))
                             .where(LearnQuestion.set_id == q.set_id, LearnQuestion.reviewed.is_(True)))
        if q.set_seq == last_seq:  # 세트 마지막 문항을 풀면 챗봇 잠금 해제
            unlock_quiz(db, request, user_id)
    return ChallengeAnswerOut(question_id=q.question_id, result='correct' if correct else 'wrong', answer=q.answer,
                              explanation=q.explanation, evidence=q.evidence)


# ---------- 라우터 ----------

@router.get('/types', response_model=ChallengeTypes)
def get_types(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return challenge_types(db, user_id)


@router.get('/sets/{set_id}', response_model=ChallengeSet)
def get_set(set_id: int, request: Request, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return challenge_set(db, request, user_id, set_id)


@router.post('/answers', response_model=ChallengeAnswerOut)
def post_answer(body: ChallengeAnswerIn, request: Request, user_id: int = Depends(get_current_user_id),
                db: Session = Depends(get_db)):
    return grade_challenge(db, request, user_id, body)
