'''오늘의 뉴스 카드와 오늘의 문제 (F-57, F-58, docs/tech_spec.md 6-13)

카드 (GET /api/news/today)
- 일반 시황 카드: 카드 날짜(brief_date)가 오늘(한국 시간) 이하인 가장 최근 카드. 비로그인 포함 전체
- 개인화 카드: 로그인 사용자의 개인화 업종(app.sectors.personal_sector) 카드 중 일반 시황 카드와 같은 날짜 카드
  - 그날 그 업종 카드가 없으면(당일 업종 변경, 생성 실패) null
- 카드마다 오늘의 문제 수(출제 중지 제외)와 내가 푼 수

카드 상세 (GET /api/news/{brief_id}): 팝업(POP-13)과 풀이 화면(SCR-13)
- 헤드라인, 요약(줄 목록), 심화 내용, 카드 날짜, 출처, 오늘의 문제(정답 제외, 이미 푼 문항은 내 답·결과·정답·해설 포함)
- 없는 카드 404 BRIEF_NOT_FOUND, 업종 카드는 비로그인이면 401

답안 (POST /api/news/answers)
- 서버 채점. 오늘의 문제가 아니거나 출제 중지 문항이면 404 QUESTION_NOT_FOUND, 보기 번호가 아니면 422 INVALID_ANSWER
- 로그인 사용자: user_news_answers에 문항별 첫 제출만 기록. 다시 제출하면 채점 결과만 응답(보상 없음)
  - 보상: 홈 탭의 두 카드(일반 시황, 개인화 업종) 문항을 모두 푼 순간 경험치 10과 학습 코인(earn_rules.news_quiz)을 1번 지급
    - 맞힌 수와 관계없이 같은 양. 카드가 없거나 출제 중인 문항이 없는 카드는 푼 것으로 처리
    - 코인 원장 UNIQUE(사유 news_quiz, 참조 news:카드 날짜)가 카드 날짜마다 1번을 보장. 코인이 지급된 답안에만 경험치를 더하고 rewarded = TRUE
  - 단어장·레슨 진도·주간 목표·사용자 점수에는 반영하지 않음
- 비로그인: 체험 세션 data.news {문항 ID: {answer, result, answered_on}}에 첫 결과만 보관, 보상 없음
  - 로그인·가입하면 app.auth.start_session이 import_guest_answers로 계정에 옮김 (계정 기록이 있으면 계정 기록 유지, 보상 없음)
'''

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import current_session, get_member_or_guest, guest_session
from app.db import get_db
from app.errors import AppError
from app.learn import today_kst
from app.models import LearnQuestion, NewsBrief, NewsBriefQuestion, ServerSession, UserNewsAnswer
from app.sectors import personal_sector
from app.store.catalog import earn_amount
from app.store.service import award_coins, grant_badges
from app.xp import XP_NEWS, add_xp

REWARD_REASON = 'news_quiz'

router = APIRouter(prefix='/api')


class NewsCard(BaseModel):
    brief_id: int
    kind: Literal['market', 'sector']
    sector_name: str | None
    brief_date: date
    headline: str
    summary: list[str]
    question_count: int
    answered_count: int


class NewsToday(BaseModel):
    market: NewsCard | None
    sector: NewsCard | None  # 로그인 사용자의 개인화 업종 카드. 비로그인·업종 없음·그날 카드 없음이면 null


class NewsQuestion(BaseModel):
    question_id: int
    term: str | None
    level: str | None
    qtype: str
    prompt: str
    materials: dict | None
    choices: list | None
    my_answer: str | None  # 푼 문항만. 아래 세 값도 푼 문항만
    result: Literal['correct', 'wrong'] | None
    answer: str | None
    explanation: str | None


class NewsDetail(BaseModel):
    brief_id: int
    kind: Literal['market', 'sector']
    sector_name: str | None
    brief_date: date
    headline: str
    summary: list[str]
    body: str
    sources: list[dict]
    questions: list[NewsQuestion]


class AnswerIn(BaseModel):
    question_id: int
    answer: str = Field(max_length=2)  # 보기 번호('1'부터)


class Reward(BaseModel):
    xp: int
    coins: int


class AnswerOut(BaseModel):
    question_id: int
    result: Literal['correct', 'wrong']
    answer: str
    explanation: str
    reward: Reward | None  # 이번 제출로 받은 보상. 없으면 null


# ---------- 조회 ----------

def guest_answers(row: ServerSession | None) -> dict[str, dict]:
    return dict((row.data or {}).get('news') or {}) if row is not None and row.user_id is None else {}


def my_answers(db: Session, user_id: int | None, request: Request, question_ids: list[int]) -> dict[int, dict]:
    '''문항 ID → {answer, result} (로그인은 계정 기록, 비로그인은 체험 세션)'''
    if not question_ids:
        return {}
    if user_id is not None:
        rows = db.scalars(select(UserNewsAnswer).where(UserNewsAnswer.user_id == user_id,
                                                       UserNewsAnswer.question_id.in_(question_ids)))
        return {a.question_id: {'answer': a.answer, 'result': 'correct' if a.correct else 'wrong'} for a in rows}
    saved = guest_answers(current_session(request, db))
    return {qid: saved[str(qid)] for qid in question_ids if str(qid) in saved}


def live_questions(db: Session, brief_id: int) -> list[LearnQuestion]:
    '''카드의 출제 중인 문항 (카드 안 순서)'''
    return list(db.scalars(select(LearnQuestion)
                           .join(NewsBriefQuestion, NewsBriefQuestion.question_id == LearnQuestion.question_id)
                           .where(NewsBriefQuestion.brief_id == brief_id, LearnQuestion.purpose == 'news',
                                  LearnQuestion.paused.is_(False))
                           .order_by(NewsBriefQuestion.seq)))


def card_of(db: Session, brief: NewsBrief, user_id: int | None, request: Request) -> NewsCard:
    ids = [q.question_id for q in live_questions(db, brief.brief_id)]
    return NewsCard(brief_id=brief.brief_id, kind=brief.kind, sector_name=brief.sector_name,
                    brief_date=brief.brief_date, headline=brief.headline, summary=brief.summary.splitlines(),
                    question_count=len(ids), answered_count=len(my_answers(db, user_id, request, ids)))


def today_briefs(db: Session, user_id: int | None, today: date) -> tuple[NewsBrief | None, NewsBrief | None]:
    '''홈 탭에 보여 줄 (일반 시황 카드, 개인화 업종 카드). 없는 카드는 None'''
    market = db.scalar(select(NewsBrief).where(NewsBrief.kind == 'market', NewsBrief.brief_date <= today)
                       .order_by(NewsBrief.brief_date.desc()).limit(1))
    sector = None
    if user_id is not None:
        name = personal_sector(db, user_id, today)
        day = market.brief_date if market else today
        if name is not None:
            sector = db.scalar(select(NewsBrief).where(NewsBrief.kind == 'sector', NewsBrief.sector_name == name,
                                                       NewsBrief.brief_date == day))
    return market, sector


def news_today(db: Session, user_id: int | None, request: Request, today: date) -> NewsToday:
    market, sector = today_briefs(db, user_id, today)
    return NewsToday(market=card_of(db, market, user_id, request) if market else None,
                     sector=card_of(db, sector, user_id, request) if sector else None)


def brief_or_404(db: Session, brief_id: int, user_id: int | None) -> NewsBrief:
    brief = db.get(NewsBrief, brief_id)
    if brief is None:
        raise AppError(404, 'BRIEF_NOT_FOUND', '없는 뉴스 카드예요')
    if brief.kind == 'sector' and user_id is None:
        raise AppError(401, 'UNAUTHORIZED', '로그인이 필요해요')
    return brief


def news_detail(db: Session, brief_id: int, user_id: int | None, request: Request) -> NewsDetail:
    brief = brief_or_404(db, brief_id, user_id)
    questions = live_questions(db, brief_id)
    done = my_answers(db, user_id, request, [q.question_id for q in questions])
    items = []
    for q in questions:
        mine = done.get(q.question_id)
        items.append(NewsQuestion(question_id=q.question_id, term=q.term, level=q.level, qtype=q.qtype, prompt=q.prompt,
                                  materials=q.materials, choices=q.choices,
                                  my_answer=mine['answer'] if mine else None, result=mine['result'] if mine else None,
                                  answer=q.answer if mine else None, explanation=q.explanation if mine else None))
    return NewsDetail(brief_id=brief.brief_id, kind=brief.kind, sector_name=brief.sector_name,
                      brief_date=brief.brief_date, headline=brief.headline, summary=brief.summary.splitlines(),
                      body=brief.body, sources=brief.sources or [], questions=items)


# ---------- 채점 ----------

def news_question(db: Session, question_id: int, user_id: int | None) -> LearnQuestion:
    '''채점할 오늘의 문제. 카드에 연결되지 않았거나 출제 중지면 404, 업종 카드 문항은 비로그인이면 401'''
    link = db.scalar(select(NewsBriefQuestion).where(NewsBriefQuestion.question_id == question_id))
    q = db.get(LearnQuestion, question_id)
    if link is None or q is None or q.purpose != 'news' or q.paused:
        raise AppError(404, 'QUESTION_NOT_FOUND', '오늘의 문제가 아니에요')
    brief_or_404(db, link.brief_id, user_id)
    return q


def check_answer(q: LearnQuestion, answer: str) -> str:
    if answer not in {str(i) for i in range(1, len(q.choices or []) + 1)}:
        raise AppError(422, 'INVALID_ANSWER', '보기 번호를 골라 주세요')
    return 'correct' if answer == q.answer else 'wrong'


def finished_day(db: Session, user_id: int, question_id: int, today: date) -> date | None:
    '''방금 푼 문항으로 홈 탭 두 카드의 문제를 모두 풀었으면 카드 날짜, 아니면 None

    - 두 카드의 출제 중인 문항을 한 목록으로 모아 푼 수와 비교. 카드가 없거나 문항이 없으면 목록에 더할 것이 없어 푼 것으로 처리됨
    - 지난 카드의 문항처럼 목록에 없는 문항은 보상 대상이 아님
    '''
    briefs = [b for b in today_briefs(db, user_id, today) if b is not None]
    ids = [q.question_id for b in briefs for q in live_questions(db, b.brief_id)]
    if question_id not in ids:
        return None
    solved = db.scalar(select(func.count()).select_from(UserNewsAnswer)
                       .where(UserNewsAnswer.user_id == user_id, UserNewsAnswer.question_id.in_(ids)))
    return briefs[0].brief_date if solved == len(ids) else None


def grade_member(db: Session, user_id: int, body: AnswerIn, today: date) -> AnswerOut:
    q = news_question(db, body.question_id, user_id)
    result = check_answer(q, body.answer)
    reward = None
    if db.get(UserNewsAnswer, (user_id, q.question_id)) is None:  # 문항별 첫 제출만 기록
        row = UserNewsAnswer(user_id=user_id, question_id=q.question_id, answered_on=today, answer=body.answer,
                             correct=result == 'correct')
        db.add(row)
        try:
            db.commit()
        except IntegrityError:  # 같은 문항 답안이 동시에 들어와 먼저 기록된 경우. 채점 결과만 응답
            db.rollback()
        else:
            # 모두 풀었을 때: 코인 원장 UNIQUE(사유, 참조 카드 날짜)가 1번을 보장하므로 코인이 지급됐을 때만 경험치
            day = finished_day(db, user_id, q.question_id, today)
            if day is not None and award_coins(db, user_id, REWARD_REASON, f'news:{day.isoformat()}'):
                row.rewarded = True
                add_xp(db, user_id, XP_NEWS)
                db.commit()
                reward = Reward(xp=XP_NEWS, coins=earn_amount(REWARD_REASON))
            if result == 'correct' or reward is not None:  # 마지막 답이 오답이어도 경험치로 레벨이 오를 수 있음
                grant_badges(db, user_id, today, f'news:{q.question_id}')  # 첫 뉴스 문제, 뉴스 7일, 레벨 5
    return AnswerOut(question_id=q.question_id, result=result, answer=q.answer, explanation=q.explanation, reward=reward)


def grade_guest(db: Session, request: Request, response: Response, body: AnswerIn, today: date) -> AnswerOut:
    q = news_question(db, body.question_id, None)
    result = check_answer(q, body.answer)
    row = guest_session(request, response, db, create=True)
    saved = guest_answers(row)
    if str(q.question_id) not in saved:  # 처음 제출한 결과만 보관
        saved[str(q.question_id)] = {'answer': body.answer, 'result': result, 'answered_on': today.isoformat()}
        row.data = {**(row.data or {}), 'news': saved}  # JSON 열은 새 dict로 바꿔야 변경으로 감지됨
    db.commit()
    return AnswerOut(question_id=q.question_id, result=result, answer=q.answer, explanation=q.explanation, reward=None)


def import_guest_answers(db: Session, user_id: int, saved: dict) -> int:
    '''로그인·가입 때 체험 세션의 오늘의 문제 풀이를 계정 기록으로 옮김 → 옮긴 수 (커밋은 호출한 쪽에서)

    - 계정에 같은 문항 기록이 있으면 계정 기록 유지. 그 뒤 삭제된 문항은 건너뜀. 옮긴 답안은 보상 없음
    '''
    moved = 0
    for key, a in (saved or {}).items():
        if not str(key).isdigit() or not isinstance(a, dict):
            continue
        qid = int(key)
        if db.get(UserNewsAnswer, (user_id, qid)) is not None or db.get(LearnQuestion, qid) is None:
            continue
        db.add(UserNewsAnswer(user_id=user_id, question_id=qid, answered_on=date.fromisoformat(a['answered_on']),
                              answer=a['answer'], correct=a['result'] == 'correct', rewarded=False))
        moved += 1
    return moved


# ---------- 라우터 ----------

@router.get('/news/today', response_model=NewsToday)
def get_news_today(request: Request, user_id: int | None = Depends(get_member_or_guest),
                   db: Session = Depends(get_db)):
    return news_today(db, user_id, request, today_kst())


@router.get('/news/{brief_id}', response_model=NewsDetail)
def get_news_detail(brief_id: int, request: Request, user_id: int | None = Depends(get_member_or_guest),
                    db: Session = Depends(get_db)):
    return news_detail(db, brief_id, user_id, request)


@router.post('/news/answers', response_model=AnswerOut)
def post_news_answer(body: AnswerIn, request: Request, response: Response,
                     user_id: int | None = Depends(get_member_or_guest), db: Session = Depends(get_db)):
    if user_id is None:
        return grade_guest(db, request, response, body, today_kst())
    return grade_member(db, user_id, body, today_kst())
