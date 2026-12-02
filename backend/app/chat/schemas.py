'''챗봇 API 요청·응답 형식'''

from pydantic import BaseModel, Field

from app.chat.guard import MAX_QUESTION_CHARS


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)


class SourceCard(BaseModel):
    n: int                    # 답변 본문의 근거 번호 [n]
    source_type: str          # lesson / disclosure / press
    label: str                # 학습 자료 / 공시 / 보도자료
    title: str
    publisher: str | None
    published_at: str
    url: str


class ChatOut(BaseModel):
    answer: str
    answer_type: str          # answer / general / no_evidence / advice / off_topic / app_help
    sources: list[SourceCard]
    remaining_today: int


class ChatTurn(BaseModel):
    question: str
    answer: str
    answer_type: str
    sources: list[SourceCard]
    at: str
