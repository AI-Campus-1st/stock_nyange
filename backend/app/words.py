'''단어장: 요약, 목록, 단어 상세 (F-43, docs/tech_spec.md 6-6)

- 요약: 시작한 레슨에 정해진 모든 단어(user_words)의 상태별 수
- 목록: 배운 단어(user_words)를 먼저, 아직 배우지 않은 검수 완료 레슨의 단어(상태 new)를 그 뒤에 표시. 틀린 문항·복습 문항에 밀려 카드와 테스트가 아직 안 나온 단어는
  untested로 표시. 단어장에서는 문제를 풀지 않으며 기록을 바꾸지 않음
- 목록 필터: 상태(untested / retry / correct / new), 챕터(그 단어가 들어 있는 레슨의 챕터), 검색(단어 부분 일치)
- 정렬: recent(배운 날 최근 순, 같은 날은 레슨·카드 순서) / name(가나다순). 어느 정렬이든 배운 단어가 먼저
  - 배우지 않은 단어는 배운 날이 없으므로 recent에서는 배울 순서(레슨·카드 순서)
- 단어 상세: 단어 카드(glossary)와 테스트 기록(user_word_answers, 풀이일 순)
- 같은 단어가 여러 분류에 있을 수 있어 상세는 분류(category)로 구분
'''

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.errors import AppError
from app.learn import LESSON_ORDER
from app.models import Glossary, LearnChapter, LearnLesson, LearnLessonWord, UserWord, UserWordAnswer

STATUSES = ('untested', 'retry', 'correct')
NEW = 'new'  # 배우기 전 (user_words에 없는 단어. DB에는 저장하지 않는 값)

router = APIRouter(prefix='/api')


class WordsSummary(BaseModel):
    learned: int  # 배운 단어 수
    correct: int
    retry: int
    untested: int


class WordItem(BaseModel):
    term: str
    category: str
    explanation: str
    status: str  # untested / retry / correct / new(배우기 전)
    learned_on: date | None  # 배우기 전이면 null
    chapter_no: int | None  # 레슨에서 빠진 단어면 null
    chapter_title: str | None
    lesson_seq: int | None
    correct_count: int
    wrong_count: int  # 틀린 횟수 + 건너뛴 횟수


class WordList(BaseModel):
    items: list[WordItem]
    total: int


class Answer(BaseModel):
    solved_on: date
    result: str  # correct / wrong / skipped


class WordDetail(WordItem):
    english: str | None
    example: dict | None
    related: list[str]
    history: list[Answer]


def word_query(user_id: int):
    '''회원 단어 + 용어 사전 + 그 단어가 들어 있는 레슨(없으면 NULL)'''
    return (select(UserWord, Glossary, LearnLesson, LearnChapter.title)
            .join(Glossary, (Glossary.term == UserWord.term) & (Glossary.category == UserWord.category))
            .outerjoin(LearnLessonWord,
                       (LearnLessonWord.term == UserWord.term) & (LearnLessonWord.category == UserWord.category))
            .outerjoin(LearnLesson, LearnLesson.lesson_id == LearnLessonWord.lesson_id)
            .outerjoin(LearnChapter, LearnChapter.chapter_no == LearnLesson.chapter_no)
            .where(UserWord.user_id == user_id))


def item_of(w: UserWord, g: Glossary, lesson: LearnLesson | None, chapter_title: str | None) -> dict:
    return {'term': w.term, 'category': w.category, 'explanation': g.explanation, 'status': w.status,
            'learned_on': w.learned_on, 'chapter_no': lesson.chapter_no if lesson else None,
            'chapter_title': chapter_title, 'lesson_seq': lesson.seq if lesson else None,
            'correct_count': w.correct_count, 'wrong_count': w.wrong_count}


def new_word_query(user_id: int):
    '''검수 완료 레슨의 단어 중 회원이 아직 배우지 않은 단어 + 용어 사전 + 레슨'''
    return (select(Glossary, LearnLesson, LearnChapter.title)
            .select_from(LearnLessonWord)
            .join(Glossary, (Glossary.term == LearnLessonWord.term) & (Glossary.category == LearnLessonWord.category))
            .join(LearnLesson, LearnLesson.lesson_id == LearnLessonWord.lesson_id)
            .join(LearnChapter, LearnChapter.chapter_no == LearnLesson.chapter_no)
            .outerjoin(UserWord, (UserWord.term == LearnLessonWord.term)
                       & (UserWord.category == LearnLessonWord.category) & (UserWord.user_id == user_id))
            .where(LearnLesson.reviewed.is_(True), UserWord.term.is_(None)))  # 짝이 없는 행 = 배우지 않은 단어


def new_item_of(g: Glossary, lesson: LearnLesson, chapter_title: str) -> dict:
    return {'term': g.term, 'category': g.category, 'explanation': g.explanation, 'status': NEW, 'learned_on': None,
            'chapter_no': lesson.chapter_no, 'chapter_title': chapter_title, 'lesson_seq': lesson.seq,
            'correct_count': 0, 'wrong_count': 0}


def summary(db: Session, user_id: int) -> WordsSummary:
    counts = dict(db.execute(select(UserWord.status, func.count()).where(UserWord.user_id == user_id)
                             .group_by(UserWord.status)).all())
    return WordsSummary(learned=sum(counts.values()), **{s: counts.get(s, 0) for s in STATUSES})


def list_words(db: Session, user_id: int, status: str | None = None, chapter: int | None = None,
               q: str | None = None, sort: str = 'recent') -> WordList:
    def narrow(stmt, term):  # 두 조회에 같은 챕터·검색 조건 적용
        if chapter:
            stmt = stmt.where(LearnLesson.chapter_no == chapter)
        if q:
            stmt = stmt.where(term.contains(q, autoescape=True))  # %, _도 글자 그대로 검색
        return stmt

    by_name = sort == 'name'
    items = []
    if status != NEW:
        stmt = narrow(word_query(user_id), UserWord.term)
        if status:
            stmt = stmt.where(UserWord.status == status)
        order = ((UserWord.term, UserWord.category) if by_name
                 else (UserWord.learned_on.desc(), *LESSON_ORDER, LearnLessonWord.word_no, UserWord.term))
        items += [WordItem(**item_of(*row)) for row in db.execute(stmt.order_by(*order)).all()]
    if status in (None, NEW):
        order = (Glossary.term, Glossary.category) if by_name else (*LESSON_ORDER, LearnLessonWord.word_no)
        stmt = narrow(new_word_query(user_id), Glossary.term).order_by(*order)
        items += [WordItem(**new_item_of(*row)) for row in db.execute(stmt).all()]
    return WordList(items=items, total=len(items))


def word_detail(db: Session, user_id: int, term: str, category: str) -> WordDetail:
    row = db.execute(word_query(user_id).where(UserWord.term == term, UserWord.category == category)).first()
    if row is not None:
        item, g = item_of(*row), row[1]
    else:
        row = db.execute(new_word_query(user_id).where(Glossary.term == term, Glossary.category == category)).first()
        if row is None:
            raise AppError(404, 'WORD_NOT_FOUND', '단어장에 없는 단어예요')
        item, g = new_item_of(*row), row[0]
    card = g.card or {}
    history = db.scalars(select(UserWordAnswer)
                         .where(UserWordAnswer.user_id == user_id, UserWordAnswer.term == term,
                                UserWordAnswer.category == category)
                         .order_by(UserWordAnswer.solved_on)).all()
    return WordDetail(**item, english=g.english, example=card.get('example'),
                      related=card.get('related') or [],
                      history=[Answer(solved_on=a.solved_on, result=a.result) for a in history])


@router.get('/me/words/summary', response_model=WordsSummary)
def get_summary(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return summary(db, user_id)


@router.get('/me/words', response_model=WordList)
def get_words(status: Literal['untested', 'retry', 'correct', 'new'] | None = None,
              chapter: Annotated[int | None, Query(ge=1)] = None,
              q: Annotated[str | None, Query(max_length=30)] = None,
              sort: Literal['recent', 'name'] = 'recent',
              user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return list_words(db, user_id, status, chapter, (q or '').strip() or None, sort)


@router.get('/me/words/{term}', response_model=WordDetail)
def get_word(term: str, category: str, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return word_detail(db, user_id, term, category)
