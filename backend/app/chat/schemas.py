'''챗봇 API 요청·응답 형식'''

from pydantic import BaseModel, Field

from app.chat.guard import MAX_QUESTION_CHARS


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    web_search: bool = False  # 근거 없음 답변의 [일반 정보 찾아보기] 버튼 요청 (#257)


class SourceCard(BaseModel):
    n: int                    # LLM에 넘긴 근거 번호
    source_type: str          # lesson / disclosure / press / web
    label: str                # 학습 자료 / 공시 / 보도자료 / 웹 검색
    title: str
    publisher: str | None
    published_at: str         # 웹 검색 출처는 날짜가 없어 빈 문자열
    url: str


class TermNote(BaseModel):
    '''사전 직접 답변의 보조 정보 (답변 아래 회색 글씨)'''
    term: str
    english: str | None
    category: str
    subcategory: str | None


class ChatOut(BaseModel):
    answer: str
    answer_type: str          # answer / general / no_evidence / web / advice / off_topic / app_help
    sources: list[SourceCard]
    term_notes: list[TermNote] = []  # 사전으로 바로 답한 경우에만 값이 있음
    remaining_today: int


class ChatTurn(BaseModel):
    question: str
    answer: str
    answer_type: str
    sources: list[SourceCard]
    term_notes: list[TermNote] = []  # 이 항목이 생기기 전 대화는 빈 배열
    at: str
