'''LLM 호출 (OpenAI): JSON 응답 생성, 임베딩, 웹 검색 답변

- 챗봇 서비스는 LLMClient 형식에만 의존하고, 테스트에서는 가짜 구현으로 교체 (get_llm 의존성)
- 전송 데이터는 tech_spec 8-2 계약을 따름: 질문·대화 내용·근거 청크만 보내고 닉네임·user_id·세션 ID는 보내지 않음
- 실패(키 없음, 시간 초과, API 오류, JSON 아님)는 모두 LLMUnavailable로 바꿔 503 LLM_UNAVAILABLE로 응답
'''

import json
from typing import Protocol

from app.config import get_settings
from app.errors import AppError


class LLMUnavailable(Exception):
    '''LLM을 쓸 수 없거나 응답을 해석하지 못함'''


class LLMClient(Protocol):
    def complete_json(self, system: str, messages: list[dict], max_tokens: int) -> dict: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def web_answer(self, system: str, question: str, max_tokens: int) -> tuple[str, list[dict]]: ...


class OpenAIClient:
    '''OpenAI SDK(openai 3.x) chat.completions·embeddings 사용'''

    def __init__(self, api_key: str, chat_model: str, embed_model: str, timeout: float, max_retries: int = 1):
        if not api_key or not chat_model:
            raise LLMUnavailable('OPENAI_API_KEY 또는 LLM_CHAT_MODEL이 설정되지 않음')
        from openai import OpenAI  # 테스트 환경에서 SDK 없이도 모듈을 불러올 수 있게 지연 import

        self._client = OpenAI(api_key=api_key, timeout=timeout, max_retries=max_retries)
        self._chat_model = chat_model
        self._embed_model = embed_model

    def complete_json(self, system: str, messages: list[dict], max_tokens: int) -> dict:
        from openai import OpenAIError

        try:
            response = self._client.chat.completions.create(
                model=self._chat_model,
                messages=[{'role': 'system', 'content': system}, *messages],
                response_format={'type': 'json_object'},
                max_completion_tokens=max_tokens,
            )
        except OpenAIError as exc:
            raise LLMUnavailable(type(exc).__name__) from exc
        text = response.choices[0].message.content or ''
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMUnavailable('JSON이 아닌 응답') from exc
        if not isinstance(data, dict):
            raise LLMUnavailable('JSON 객체가 아닌 응답')
        return data

    def embed(self, texts: list[str]) -> list[list[float]]:
        from openai import OpenAIError

        try:
            response = self._client.embeddings.create(model=self._embed_model, input=texts)
        except OpenAIError as exc:
            raise LLMUnavailable(type(exc).__name__) from exc
        return [item.embedding for item in response.data]

    def web_answer(self, system: str, question: str, max_tokens: int) -> tuple[str, list[dict]]:
        '''Responses API + web_search 도구. 답변 글과 참고한 웹 페이지 목록([{title, url}]) 반환 (질문만 전송)'''
        from openai import OpenAIError

        try:
            response = self._client.responses.create(
                model=self._chat_model, instructions=system, input=question,
                tools=[{'type': 'web_search'}], max_output_tokens=max_tokens,
            )
        except OpenAIError as exc:
            raise LLMUnavailable(type(exc).__name__) from exc
        pages = [{'title': getattr(a, 'title', '') or '', 'url': a.url}
                 for item in response.output if item.type == 'message'
                 for part in item.content for a in (getattr(part, 'annotations', None) or [])
                 if a.type == 'url_citation']
        return response.output_text or '', pages


def get_llm() -> LLMClient:
    '''의존성: 설정이 비어 있으면 503 (테스트에서는 가짜 LLM으로 교체)'''
    s = get_settings()
    try:
        return OpenAIClient(s.openai_api_key, s.llm_chat_model, s.embed_model, s.llm_timeout_seconds)
    except LLMUnavailable as exc:
        raise AppError(503, 'LLM_UNAVAILABLE', '지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요') from exc
