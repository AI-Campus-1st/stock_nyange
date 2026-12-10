'''도전: 자료 세트 목록·세트 조회·실데이터 문항·맞춤 문제·답안 채점 (F-44, F-40, docs/tech_spec.md 6-6)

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

실데이터 문항 (GET /api/challenge/questions?type=)
- 열린 챕터 유형의 검수 완료 문항 1개. 최근 30일 안에 푼 문항과 같은 사례(case_key) 문항은 빼고, 안 푼 문항부터 최신순
- 남은 문항이 없으면 404 QUESTION_NOT_FOUND, 모르는 유형이면 404 TYPE_NOT_FOUND
- 조회하면 챗봇 잠금, 답안을 내면 해제

맞춤 문제 (GET /api/me/custom-questions, 수료 사용자만)
- 이번 주(월요일 0시 KST 이후)에 만들어진 내 관심 종목의 purpose = 'custom' 문항
- 출제 조건: 관리자 출제 중지(paused)가 아니고, 검수 완료이거나 자동 검사(auto_check) 오류가 없음 (검수 부담을 줄이는 제안 규칙, 표본 검수)
- 이번 주 전 30일 안에 푼 사례(case_key)는 뺌. 이번 주에 푼 문항은 목록에 남기고 마지막 결과(result)를 붙임
- 조회하면 챗봇 잠금, 목록 마지막 문항 답안을 내면 해제

문항 자료 (실데이터·맞춤 공통, docs/quiz/quiz_pipeline_spec.md 7장)
- table: materials.table(풀이용 표) 그대로
- chart: materials.chart가 있으면 materials.stock(1종목) 또는 stocks(여러 종목)의 기준일(base_date)까지 period_days 거래일 시세
  - 1종목은 종가(원), 여러 종목은 첫날을 0%로 둔 누적 수익률(%). 시세 없는 날은 null
  - mark_date: 차트에 표시할 날 (급변일 문항)

답안 채점 (POST /api/challenge/answers)
- 보기 번호('1'부터)로 채점. 횟수 제한 없이 제출할 때마다 풀이 기록(user_challenge_attempts) 1행
- 맞춤 문항은 수료 사용자만 (403 COURSE_NOT_COMPLETED)
- 정답 번호·해설·근거는 이 응답에서 처음 내려줌
- 경험치·코인은 지급하지 않음
'''

from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.chat.state import lock_for_quiz, unlock_quiz
from app.data_status import PRICE_SOURCE
from app.db import get_db
from app.errors import AppError
from app.learn import KST, get_graduated_user_id, today_kst
from app.lessons import Progress
from app.models import (Glossary, LearnChallengeSet, LearnChapter, LearnQuestion, RawPrice, UserChallengeAttempt,
                        UserWatchlist)
from app.rewards import stock_info
from app.xp import monday_of

router = APIRouter(prefix='/api/challenge')
me_router = APIRouter(prefix='/api/me')

CASE_GAP_DAYS = 30  # 같은 사례(case_key)는 같은 사용자에게 30일 안에 다시 내지 않음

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


class ChartSeries(BaseModel):
    code: str
    name: str | None


class Chart(BaseModel):
    unit: Literal['won', 'pct']  # 1종목은 종가(원), 여러 종목은 누적 수익률(%)
    series: list[ChartSeries]
    points: list[dict]  # {'date': 'YYYY-MM-DD', <종목코드>: 값}
    mark_date: date | None


class DataQuestion(BaseModel):
    question_id: int
    chapter_no: int
    qtype: str
    type_name: str
    stage: str | None
    prompt: str
    choices: list[str]
    prereq: list[Prereq]
    table: dict | None
    chart: Chart | None


class CustomQuestion(DataQuestion):
    stock_code: str | None
    stock_name: str | None
    result: Literal['correct', 'wrong'] | None  # 이번 주 마지막 답안 결과. 안 풀었으면 null


class CustomQuestions(BaseModel):
    week_start: date
    questions: list[CustomQuestion]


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
                           .where(LearnQuestion.purpose == 'challenge', LearnQuestion.reviewed.is_(True),
                                  LearnQuestion.paused.is_(False))).all()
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
                                  LearnQuestion.reviewed.is_(True), LearnQuestion.paused.is_(False))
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


TYPE_NAMES = {qtype: name for types in REALDATA_TYPES.values() for qtype, name in types}


def chart_of(db: Session, materials: dict | None) -> Chart | None:
    m = materials or {}
    codes = m.get('stocks') or ([m['stock']] if m.get('stock') else [])
    if not m.get('chart') or not codes:
        return None
    q = (select(RawPrice.trade_date).distinct()
         .where(RawPrice.source == PRICE_SOURCE, RawPrice.stock_code.in_(codes)))
    if m.get('base_date'):
        q = q.where(RawPrice.trade_date <= date.fromisoformat(m['base_date']))
    dates = sorted(db.scalars(q.order_by(RawPrice.trade_date.desc()).limit(int(m.get('period_days') or 120))).all())
    if not dates:
        return None
    rows = db.execute(select(RawPrice.stock_code, RawPrice.trade_date, RawPrice.close)
                      .where(RawPrice.source == PRICE_SOURCE, RawPrice.stock_code.in_(codes),
                             RawPrice.trade_date.in_(dates))).all()
    close = {(c, d): float(v) for c, d, v in rows}
    single = len(codes) == 1

    def value(code, d):
        v, first = close.get((code, d)), close.get((code, dates[0]))
        if single or v is None:
            return v
        return round((v / first - 1) * 100, 2) if first else None

    names = stock_info(db, codes)
    return Chart(unit='won' if single else 'pct',
                 series=[ChartSeries(code=c, name=names[c].stock_name if c in names else None) for c in codes],
                 points=[{'date': d.isoformat(), **{c: value(c, d) for c in codes}} for d in dates],
                 mark_date=m.get('mark_date'))


def data_question(db: Session, q: LearnQuestion) -> dict:
    '''실데이터·맞춤 문항 공통 응답 (정답·해설·근거 제외)'''
    categories = prereq_of(db, [q])
    return dict(question_id=q.question_id, chapter_no=q.chapter_no, qtype=q.qtype,
                type_name=TYPE_NAMES.get(q.qtype, q.qtype), stage=q.stage, prompt=q.prompt, choices=q.choices or [],
                prereq=[Prereq(term=t, category=categories.get(t)) for t in (q.prereq_terms or [])],
                table=(q.materials or {}).get('table'), chart=chart_of(db, q.materials))


def answered_since(db: Session, user_id: int, start: datetime, end: datetime | None = None):
    '''기간 안에 푼 (문항 ID, 사례 키) 목록'''
    q = (select(UserChallengeAttempt.question_id, LearnQuestion.case_key)
         .join(LearnQuestion, LearnQuestion.question_id == UserChallengeAttempt.question_id)
         .where(UserChallengeAttempt.user_id == user_id, UserChallengeAttempt.answered_at >= start))
    if end is not None:
        q = q.where(UserChallengeAttempt.answered_at < end)
    return db.execute(q).all()


def next_question(db: Session, request: Request, user_id: int, qtype: str) -> DataQuestion:
    chapter = next((no for no, types in REALDATA_TYPES.items() if qtype in dict(types)), None)
    if chapter is None:
        raise AppError(404, 'TYPE_NOT_FOUND', '문제 유형을 찾을 수 없어요')
    require_open(db, user_id, chapter)
    recent = answered_since(db, user_id, datetime.now(timezone.utc) - timedelta(days=CASE_GAP_DAYS))
    recent_ids, recent_cases = {qid for qid, _ in recent}, {case for _, case in recent if case}
    ever = set(last_results(db, user_id))
    candidates = [q for q in db.scalars(select(LearnQuestion)
                                        .where(LearnQuestion.purpose == 'challenge', LearnQuestion.set_id.is_(None),
                                               LearnQuestion.qtype == qtype, LearnQuestion.reviewed.is_(True),
                                               LearnQuestion.paused.is_(False))
                                        .order_by(LearnQuestion.question_id.desc()))
                  if q.question_id not in recent_ids and q.case_key not in recent_cases]
    if not candidates:
        raise AppError(404, 'QUESTION_NOT_FOUND', '지금 풀 수 있는 문제가 없어요')
    q = min(candidates, key=lambda x: x.question_id in ever)  # 안 푼 문항 먼저, 같으면 최신 (min은 앞의 것을 고름)
    lock_for_quiz(db, request, user_id)
    return DataQuestion(**data_question(db, q))


def servable_custom(q: LearnQuestion) -> bool:
    '''맞춤 문항 출제 조건: 관리자 출제 중지가 아니고, 검수 완료이거나 자동 검사 오류가 없음'''
    if q.paused:
        return False
    return q.reviewed or (q.auto_check is not None and not q.auto_check.get('errors'))


def week_custom(db: Session, user_id: int) -> tuple[date, list[LearnQuestion]]:
    '''이번 주 맞춤 문항 (월요일 0시 KST 이후 생성, 관심 종목, 출제 조건 통과, 이번 주 전 30일 안에 푼 사례 제외)'''
    monday = monday_of(today_kst())
    start = datetime.combine(monday, time(), tzinfo=KST).astimezone(timezone.utc)  # SQLite 시험 DB는 시각을 UTC로 저장
    codes = db.scalars(select(UserWatchlist.stock_code).where(UserWatchlist.user_id == user_id)).all()
    if not codes:
        return monday, []
    seen = {case for _, case in answered_since(db, user_id, start - timedelta(days=CASE_GAP_DAYS), start) if case}
    rows = db.scalars(select(LearnQuestion)
                      .where(LearnQuestion.purpose == 'custom', LearnQuestion.stock_code.in_(codes),
                             LearnQuestion.created_at >= start)
                      .order_by(LearnQuestion.question_id)).all()
    return monday, [q for q in rows if servable_custom(q) and q.case_key not in seen]


def custom_questions(db: Session, request: Request, user_id: int) -> CustomQuestions:
    monday, questions = week_custom(db, user_id)
    if questions:
        lock_for_quiz(db, request, user_id)
    results = last_results(db, user_id)
    names = stock_info(db, [q.stock_code for q in questions if q.stock_code])
    return CustomQuestions(week_start=monday, questions=[
        CustomQuestion(**data_question(db, q), stock_code=q.stock_code,
                       stock_name=names[q.stock_code].stock_name if q.stock_code in names else None,
                       result=None if q.question_id not in results
                       else 'correct' if results[q.question_id] else 'wrong')
        for q in questions])


def grade_challenge(db: Session, request: Request, user_id: int, body: ChallengeAnswerIn) -> ChallengeAnswerOut:
    q = db.get(LearnQuestion, body.question_id)
    if q is not None and q.purpose == 'custom' and servable_custom(q):
        get_graduated_user_id(user_id, db)
    elif q is None or q.purpose != 'challenge' or not q.reviewed or q.paused:
        raise AppError(404, 'QUESTION_NOT_FOUND', '문제를 찾을 수 없어요')
    else:
        require_open(db, user_id, q.chapter_no)
    if body.answer not in {str(i) for i in range(1, len(q.choices or []) + 1)}:
        raise AppError(422, 'INVALID_ANSWER', '보기 번호로 답해 주세요')
    correct = body.answer == q.answer
    db.add(UserChallengeAttempt(user_id=user_id, question_id=q.question_id, answer=body.answer, correct=correct))
    db.commit()
    if q.set_id is not None:
        last_seq = db.scalar(select(func.max(LearnQuestion.set_seq))
                             .where(LearnQuestion.set_id == q.set_id, LearnQuestion.reviewed.is_(True),
                                    LearnQuestion.paused.is_(False)))
        if q.set_seq == last_seq:  # 세트 마지막 문항을 풀면 챗봇 잠금 해제
            unlock_quiz(db, request, user_id)
    elif q.purpose == 'challenge':
        unlock_quiz(db, request, user_id)
    else:
        week = week_custom(db, user_id)[1]
        if not week or week[-1].question_id == q.question_id:  # 이번 주 목록 마지막 문항을 풀면 해제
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


@router.get('/questions', response_model=DataQuestion)
def get_question(type: str, request: Request, user_id: int = Depends(get_current_user_id),
                 db: Session = Depends(get_db)):
    return next_question(db, request, user_id, type)


@me_router.get('/custom-questions', response_model=CustomQuestions)
def get_custom_questions(request: Request, user_id: int = Depends(get_graduated_user_id),
                         db: Session = Depends(get_db)):
    return custom_questions(db, request, user_id)


@router.post('/answers', response_model=ChallengeAnswerOut)
def post_answer(body: ChallengeAnswerIn, request: Request, user_id: int = Depends(get_current_user_id),
                db: Session = Depends(get_db)):
    return grade_challenge(db, request, user_id, body)
