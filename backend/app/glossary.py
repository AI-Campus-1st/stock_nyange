'''용어 사전 API (CMP-02 용어 풀이 툴팁, F-27)

- 응답: 툴팁에 필요한 열만 (용어, 분류, 하위 분류, 영문·약어, 쉬운 풀이). 단어 카드 예시·빈도 등은 제외
- 같은 용어가 분류마다 따로 있을 수 있음 (용어 + 분류가 한 행). 화면은 같은 용어면 첫 행을 쓰므로 용어·분류 순으로 정렬해 순서를 고정
- 화면 진입 시 1회 불러와 모든 화면이 함께 사용. 로그인 없이 조회 가능 (체험 모드 레슨에도 툴팁 표시)
'''

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Glossary

router = APIRouter(prefix='/api')


class GlossaryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # ORM 객체의 속성을 그대로 읽어 응답으로 변환

    term: str
    category: str
    subcategory: str | None
    english: str | None
    explanation: str


class GlossaryList(BaseModel):
    items: list[GlossaryItem]


@router.get('/glossary', response_model=GlossaryList)
def get_glossary(db: Session = Depends(get_db)):
    rows = db.scalars(select(Glossary).order_by(Glossary.term, Glossary.category)).all()
    return GlossaryList(items=rows)
