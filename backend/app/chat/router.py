'''RAG 챗봇 API (로그인 사용자 전용, F-13~F-19, F-25)'''

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.chat import service, state
from app.chat.llm import LLMClient, get_llm
from app.chat.retrieval import get_retriever_factory
from app.chat.schemas import ChatIn, ChatOut, ChatTurn
from app.db import get_db

router = APIRouter(prefix='/api/chat')


@router.post('', response_model=ChatOut)
def post_chat(body: ChatIn, request: Request, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db),
              llm: LLMClient = Depends(get_llm), retriever_factory=Depends(get_retriever_factory)):
    result = service.ask(db, request, user_id, body.question, llm, retriever_factory(db), body.web_search)
    return ChatOut(answer=result.answer, answer_type=result.answer_type, sources=result.sources,
                   term_notes=result.term_notes, remaining_today=result.remaining_today)


@router.get('/history', response_model=list[ChatTurn])
def get_history(request: Request, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    row = state.load_session(db, request, user_id)
    db.commit()
    return state.history(row)
