'''챗봇 질문 처리 흐름 (tech_spec 6-3)

1. 문제 풀이 중이면 409 QUIZ_IN_PROGRESS, 하루 요청 수 초과면 429 RATE_LIMITED
2. 용어 사전 1단계: 뜻만 묻는 질문이고 단어가 사전에 있으면 LLM 없이 사전 뜻풀이로 답함 (glossary.py)
3. 질문 분류(LLM): 잡담은 차단, 앱 사용법은 고정 안내, 금융 질문은 검색으로 진행. 매매 권유는 정규식으로도 확인
4. 다시 쓴 검색 질문과 원래 질문을 임베딩 → public_docs 검색 후 합침 → 유사도 기준 이상만 남기고 재정렬. 질문에 든 사전 단어의 문서를 앞에 추가 (2단계)
   - 사실 질문이면 사전 문서를 넣지 않고 검색 결과의 사전 문서도 뺌
5. 근거로 답변 생성(LLM). 실제로 있는 근거 번호만 인정
   - 사실 질문: 공시·보도자료(또는 그 원문을 지문으로 담은 심화 문제) 근거를 인용하지 않으면 "확인 가능한 근거가 없다냥" (F-15, F-16)
   - 개념 질문: 근거가 없으면 일반 설명으로 답하고 [일반 설명] 표시
   - 매매 권유: 판단 거절 문구 + 관련 근거 정리 (F-18)
6. 냥이 말투 보정: 근거 번호를 지우고 설명 문장 끝마다 '냥' (persona.apply_nyang, 고정 문구 포함)
7. 질문·답변·출처 카드·용어 보조 정보를 세션 대화에 저장 (근거 자료로 다시 저장하지 않음)
'''

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.chat import glossary, prompts, state
from app.chat.persona import apply_nyang
from app.chat.guard import MAX_QUESTION_CHARS, parse_route
from app.chat.llm import LLMClient, LLMUnavailable
from app.chat.retrieval import (SEARCH_LIMIT, SOURCE_LABELS, Retriever, context_block, is_official, merge_glossary,
                                merge_results, rerank, source_cards, valid_citations)
from app.config import get_settings
from app.errors import AppError

ROUTER_TOKENS = 300
LEARNING_PUBLISHER = '스톡냥이 학습 자료'  # 파이프라인 rag_docs와 같은 값
ANSWER_TOKENS = 1200


@dataclass
class ChatResult:
    answer: str
    answer_type: str      # answer / general / no_evidence / advice / off_topic / app_help
    sources: list[dict] = field(default_factory=list)
    remaining_today: int = 0
    term_notes: list[dict] = field(default_factory=list)  # 사전 직접 답변의 영어 이름·분류 (화면에서 회색 글씨)


def ask(db: Session, user_id: int, question: str, llm: LLMClient, retriever: Retriever) -> ChatResult:
    question = question.strip()
    if not question:
        raise AppError(422, 'EMPTY_QUESTION', '질문을 입력해 주세요')
    if len(question) > MAX_QUESTION_CHARS:
        raise AppError(422, 'QUESTION_TOO_LONG', f'질문은 {MAX_QUESTION_CHARS}자 이내로 입력해 주세요')
    settings = get_settings()
    session_row = state.load_session(db, user_id)
    if state.quiz_locked(session_row):
        db.commit()
        raise AppError(409, 'QUIZ_IN_PROGRESS', '문제를 푸는 동안에는 챗봇을 쓸 수 없어요. 다 풀고 나서 물어봐 주세요')
    remaining = state.take_daily_quota(db, user_id, settings.llm_daily_limit)
    if remaining is None:
        db.commit()
        raise AppError(429, 'RATE_LIMITED', f'오늘은 질문을 {settings.llm_daily_limit}번 모두 했어요. 내일 다시 물어봐 주세요')
    db.commit()  # 요청 수는 LLM 실패와 관계없이 차감 (반복 실패 요청으로 비용이 나가는 것 방지)

    context = state.context_messages(session_row)
    try:
        result = _answer(question, context, user_id, llm, retriever, settings.rag_min_score)
    except LLMUnavailable as exc:
        raise AppError(503, 'LLM_UNAVAILABLE', '지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요') from exc
    result.answer = apply_nyang(result.answer)
    result.remaining_today = remaining
    state.append_turn(session_row, {'question': question, 'answer': result.answer, 'answer_type': result.answer_type,
                                    'sources': result.sources, 'term_notes': result.term_notes, 'at': state.now_utc().isoformat()})
    db.commit()
    return result


def _answer(question: str, context: list[dict], user_id: int, llm: LLMClient, retriever: Retriever,
            min_score: float) -> ChatResult:
    candidates = glossary.definition_candidates(question)
    rows = retriever.find_term(candidates) if candidates else []
    if rows:
        return _glossary_result(rows)

    route = parse_route(llm.complete_json(prompts.ROUTER_SYSTEM, [*context, {'role': 'user', 'content': question}],
                                          ROUTER_TOKENS), question)
    if route.topic == 'off_topic':
        return ChatResult(prompts.OFF_TOPIC_MESSAGE, 'off_topic')
    if route.topic == 'app_help' and not route.advice:
        return ChatResult(prompts.APP_HELP_MESSAGE, 'app_help')

    corp_code = retriever.find_corp(route.stock) if route.stock else None
    # 다시 쓴 검색 질문과 원래 질문 둘 다 검색 (분류 LLM이 '코너스톤투자자' 같은 핵심 단어를 빼는 경우 대비)
    vectors = llm.embed(list(dict.fromkeys([route.search_query, question])))
    found = merge_results([retriever.search(v, corp_code, SEARCH_LIMIT) for v in vectors])
    chunks = rerank(found, retriever.completed_chapters(user_id), min_score, fact=route.kind == 'fact')
    if route.kind == 'fact':
        # 공시·제도·심화 문제 질문은 DB 자료로만 답함. 용어 사전 뜻풀이는 근거에서 뺌
        chunks = [c for c in chunks if not c.source_key.startswith('glossary:')]
    else:
        chunks = merge_glossary(retriever.glossary_chunks(f'{question} {route.search_query}'), chunks)

    if route.advice:
        return _advice(question, route.search_query, chunks, llm)

    if chunks:
        raw = llm.complete_json(prompts.ANSWER_SYSTEM, [{'role': 'user', 'content': _user_prompt(question, route.search_query, chunks)}],
                                ANSWER_TOKENS)
        citations = valid_citations(raw.get('citations'), len(chunks))
        answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
        grounded = bool(answer.strip()) and bool(citations)
        if route.kind == 'fact':
            grounded = grounded and any(is_official(chunks[n - 1]) for n in citations)
        if grounded:
            return ChatResult(answer.strip(), 'answer', source_cards(chunks, citations))

    if route.kind == 'fact':
        return ChatResult(prompts.NO_EVIDENCE_MESSAGE, 'no_evidence')
    raw = llm.complete_json(prompts.GENERAL_SYSTEM, [{'role': 'user', 'content': route.search_query}], ANSWER_TOKENS)
    answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
    if not answer.strip():
        return ChatResult(prompts.NO_EVIDENCE_MESSAGE, 'no_evidence')
    return ChatResult(f'{prompts.GENERAL_NOTICE}\n{answer.strip()}', 'general')


def _glossary_result(rows: list[dict]) -> ChatResult:
    '''사전 직접 답변: 출처 카드는 그 단어의 사전 문서 1장'''
    term = rows[0]['term']
    updated = max((r['updated_at'] for r in rows if r['updated_at']), default=None)
    card = {'n': 1, 'source_type': 'lesson', 'label': SOURCE_LABELS['lesson'], 'title': f'용어 사전: {term}',
            'publisher': LEARNING_PUBLISHER, 'published_at': (updated or state.now_utc()).date().isoformat(),
            'url': f'/glossary/{term}'}
    return ChatResult(glossary.glossary_answer(rows), 'answer', [card], term_notes=glossary.term_notes(rows))


def _advice(question: str, search_query: str, chunks, llm: LLMClient) -> ChatResult:
    '''매매 권유 질문: 거절 문구는 항상 맨 앞에 고정, 근거가 있으면 관련 내용만 덧붙임'''
    if not chunks:
        return ChatResult(prompts.ADVICE_REFUSAL, 'advice')
    raw = llm.complete_json(prompts.ADVICE_SYSTEM, [{'role': 'user', 'content': _user_prompt(question, search_query, chunks)}],
                            ANSWER_TOKENS)
    citations = valid_citations(raw.get('citations'), len(chunks))
    answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
    if not answer.strip() or not citations:
        return ChatResult(prompts.ADVICE_REFUSAL, 'advice')
    return ChatResult(f'{prompts.ADVICE_NOTICE}\n{answer.strip()}', 'advice', source_cards(chunks, citations))


def _user_prompt(question: str, search_query: str, chunks) -> str:
    return f'[근거]\n{context_block(chunks)}\n\n[질문]\n{question}\n\n[질문 뜻]\n{search_query}'
