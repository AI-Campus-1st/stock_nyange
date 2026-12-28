'''챗봇 질문 처리 흐름 (tech_spec 6-3)

1. 문제 풀이 중이면 409 QUIZ_IN_PROGRESS, 하루 요청 수 초과면 429 RATE_LIMITED
2. 용어 사전 1단계: 뜻만 묻는 질문이고 단어가 사전에 있으면 LLM 없이 사전 뜻풀이로 답함 (glossary.py)
   - 오늘 배운 내용을 묻는 질문이면 분류·검색 없이 오늘 완료한 레슨의 단어와 뜻풀이를 LLM이 요약 (_today_answer, #567)
     - LLM 요약에 실패하면 단어와 뜻풀이 목록, 완료한 레슨이 없으면 고정 안내
3. 질문 분류(LLM): 잡담은 차단, 앱 사용법은 고정 안내, 금융 질문은 검색으로 진행. 매매 권유는 정규식으로도 확인
4. 다시 쓴 검색 질문과 원래 질문을 임베딩 → public_docs 검색 후 합침 → 유사도 기준 이상만 남기고 재정렬. 근거로 뽑힌 공시는 그 공시의 머리 청크(결정 요약)를 앞에 함께 넣음. 질문에 든 사전 단어의 문서를 앞에 추가 (2단계)
   - 사실 질문이면 사전 문서를 넣지 않고 검색 결과의 사전 문서도 뺌
   - 회사명이 있는 질문은 그 이름을 제목이나 본문에 담은 보도자료를 근거 뒤에 3청크까지 더함 (press_search)
   - 회사 없이 날짜가 있는 질문은 그날 발표한 보도자료를 후보에 넣어 날짜 가중치를 주고, 순위에서 밀린 청크도 3청크까지 더함
   - 회사 없는 질문은 공시를 근거에서 빼고, 핵심 단어 2개 이상을 제목에 담은 보도자료를 근거 뒤에 2건까지 더함 (같은 주제의 시작·변경·종료 보도)
   - 키워드 검색 최상위 청크가 근거보다 핵심 단어를 많이 담으면 그 1건을 더함 (keyword_anchor)
   - 근거에 '예정' 보도자료가 있으면 그 뒤에 발표한 실제 시행·출범 보도자료를 1건 더함 (scheduled_followup)
5. 근거로 답변 생성(LLM). 실제로 있는 근거 번호만 인정
   - 사실 질문: 공시·보도자료(또는 그 원문을 지문으로 담은 심화 문제) 근거를 인용하지 않으면 근거 없음 안내 (F-15, F-16)
     - 화면의 [일반 정보 찾아보기] 버튼 → web_search 요청 → 웹 검색 답변 (#257). 직전 답변이 같은 질문의 근거 없음일 때만 허용
   - 개념 질문: 근거가 없으면 일반 설명으로 답하고 [일반 설명] 표시
   - 매매 권유: 판단 거절 문구 + 관련 근거 정리 (F-18)
   - 설명 깊이는 사용자 점수 구간(기초 / 보통 / 심화)의 템플릿을 답변 프롬프트에 붙여 조정 (prompts.with_depth). 분류·검색·거절 기준은 점수와 무관
6. 큰 수 읽기 보조: 100만 이상 금액·주식 수 앞에 만·억·조 단위 표기를 붙임 (예: 1,500,000,000원 → 15억 원(1,500,000,000원))
   냥이 말투 보정: 근거 번호를 지우고 설명 문장 끝마다 '냥' (persona.apply_nyang, 고정 문구 포함)
7. 질문·답변·출처 카드·용어 보조 정보를 세션 대화에 저장 (근거 자료로 다시 저장하지 않음)
8. 업종 관심 신호 (F-58): 답변이 인용한 근거 문서(public_docs)의 회사(corp_code) → 종목코드 → 업종을 user_sector_signals에 적립 (app/sectors.py)
   - 참조 키는 답변 시각(chat:<ISO 시각>). 회사가 없는 출처(학습 자료, 종목을 언급하지 않은 보도자료)는 적립하지 않음
   - 신호 적립이 실패해도 답변은 그대로 응답
'''

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.chat import glossary, prompts, state
from app.chat.persona import apply_nyang
from app.chat.guard import MAX_QUESTION_CHARS, alias_code, is_stock_code, is_today_summary, parse_route
from app.chat.llm import LLMClient, LLMUnavailable
from app.chat.retrieval import (MAX_CORP_KEYWORD, MAX_DISCLOSURES_NO_CORP, MAX_FOLLOWUPS, MAX_MATCHED_PRESS, RECENT_PATTERN, SEARCH_LIMIT, SOURCE_LABELS, Retriever,
                                append_new, asks_any_kind, context_block, is_official, merge_glossary,
                                keyword_anchor, merge_results, question_dates, recent_filings, rerank, scheduled_followup, source_cards, title_words, topic_extras,
                                valid_citations, with_heads)
from app.config import get_settings
from app.errors import AppError
from app.learn import today_kst
from app.lessons import lessons_done_on
from app.sectors import add_signals, sectors_of_stocks
from app.skill import DEFAULT_RATING, user_rating

ROUTER_TOKENS = 3000  # 추론 토큰 포함. 모자라면 추론만 하고 분류 결과가 비어 503이 됨
LEARNING_PUBLISHER = '스톡냥이 학습 자료'  # 파이프라인 rag_docs와 같은 값
ANSWER_TOKENS = 3000  # 추론 토큰 포함. 모자라면 추론만 하고 답변이 비어 503이 됨


@dataclass
class ChatResult:
    answer: str
    answer_type: str      # answer / general / no_evidence / web / advice / off_topic / app_help
    sources: list[dict] = field(default_factory=list)
    remaining_today: int = 0
    term_notes: list[dict] = field(default_factory=list)  # 사전 직접 답변의 영어 이름·분류 (화면에서 회색 글씨)
    cited_keys: list[str] = field(default_factory=list)  # 인용한 근거의 source_key (업종 신호용, 응답에는 넣지 않음)


def ask(db: Session, request: Request, user_id: int, question: str, llm: LLMClient, retriever: Retriever,
        web_search: bool = False) -> ChatResult:
    question = question.strip()
    if not question:
        raise AppError(422, 'EMPTY_QUESTION', '질문을 입력해 주세요')
    if len(question) > MAX_QUESTION_CHARS:
        raise AppError(422, 'QUESTION_TOO_LONG', f'질문은 {MAX_QUESTION_CHARS}자 이내로 입력해 주세요')
    settings = get_settings()
    session_row = state.load_session(db, request, user_id)
    if state.quiz_locked(session_row):
        db.commit()
        raise AppError(409, 'QUIZ_IN_PROGRESS', '문제를 푸는 동안에는 챗봇을 쓸 수 없어요. 다 풀고 나서 물어봐 주세요')
    if web_search and not _web_offered(session_row, question):
        # 범위 밖 질문·임의 요청으로 웹 검색 비용이 나가지 않게, 직전 근거 없음 답변이 있을 때만 허용
        db.commit()
        raise AppError(409, 'WEB_SEARCH_NOT_OFFERED', '이 질문은 일반 정보 찾아보기를 쓸 수 없어요')
    remaining = state.take_daily_quota(db, user_id, settings.llm_daily_limit)
    if remaining is None:
        db.commit()
        raise AppError(429, 'RATE_LIMITED', f'오늘은 질문을 {settings.llm_daily_limit}번 모두 했어요. 내일 다시 물어봐 주세요')
    db.commit()  # 요청 수는 LLM 실패와 관계없이 차감 (반복 실패 요청으로 비용이 나가는 것 방지)

    context = state.context_messages(session_row)
    rating = user_rating(db, user_id)
    try:
        if web_search:
            result = _web_answer(question, llm, rating)
        elif is_today_summary(question):
            result = _today_answer(db, user_id, llm, rating)
        else:
            result = _answer(question, context, user_id, llm, retriever, settings.rag_min_score, rating)
    except LLMUnavailable as exc:
        raise AppError(503, 'LLM_UNAVAILABLE', '지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요') from exc
    result.answer = apply_nyang(korean_amounts(result.answer))
    result.remaining_today = remaining
    answered_at = state.now_utc().isoformat()
    state.append_turn(session_row, {'question': question, 'answer': result.answer, 'answer_type': result.answer_type,
                                    'sources': result.sources, 'term_notes': result.term_notes, 'at': answered_at})
    db.commit()
    if result.cited_keys:
        record_chat_signals(db, user_id, f'chat:{answered_at}', result.cited_keys)
    return result


def record_chat_signals(db: Session, user_id: int, ref_key: str, source_keys: list[str]) -> None:
    '''인용한 근거 문서의 회사 → 종목코드 → 업종 신호 적립. 실패해도 답변에 영향 없음'''
    try:
        stocks = set(db.execute(text(
            'SELECT DISTINCT c.stock_code FROM public_docs d JOIN raw_corp_codes c ON c.corp_code = d.corp_code '
            'WHERE d.source_key IN :keys AND c.stock_code IS NOT NULL'
        ).bindparams(bindparam('keys', expanding=True)), {'keys': list(source_keys)}).scalars())
        add_signals(db, user_id, 'chat', ref_key, sectors_of_stocks(db, stocks))
    except Exception:  # noqa: BLE001 - 신호는 부가 기능이라 어떤 오류도 답변을 막지 않게 함
        db.rollback()


def _answer(question: str, context: list[dict], user_id: int, llm: LLMClient, retriever: Retriever,
            min_score: float, rating: float = DEFAULT_RATING) -> ChatResult:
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

    # 질문에 적힌 회사명, 별칭 표, LLM이 아는 종목코드 순으로 찾음 (LLM이 적은 코드는 빠지거나 다른 회사 것일 수 있음)
    corp_code = next(filter(None, map(retriever.find_corp, filter(None, [route.stock, alias_code(route.stock), route.stock_code]))), None)
    # 보도자료 검색용 이름: 질문에 적힌 이름과 정식 회사명 (보도자료마다 '네이버', 'LG화학'처럼 쓰는 이름이 다름)
    official = retriever.corp_name(corp_code) if corp_code else None
    names = tuple(dict.fromkeys(n for n in (route.stock, official) if n and not is_stock_code(n)))
    # 다시 쓴 검색 질문과 원래 질문 둘 다 검색 (분류 LLM이 '코너스톤투자자' 같은 핵심 단어를 빼는 경우 대비)
    vectors = llm.embed(list(dict.fromkeys([route.search_query, question])))
    # 질문에 날짜가 있으면 그 회사의 그날 문서를 따로 검색해 합침 (같은 종류 공시가 많으면 일반 검색 후보에서 밀려남)
    dates = question_dates(question)
    found = merge_results([retriever.search(v, corp_code, SEARCH_LIMIT) for v in vectors]
                          + [retriever.search(v, corp_code, SEARCH_LIMIT, dates) for v in vectors if corp_code and dates]
                          # 회사 없는 질문은 공시를 뺀 검색을 더함 (공시 청크가 후보를 독점해 제도 보도자료가 못 들어오는 것 방지)
                          + [retriever.search(v, None, SEARCH_LIMIT, no_disclosures=True) for v in vectors if not corp_code])
    # 회사 없는 질문은 핵심 단어를 2개 이상 담은 문서도 후보에 넣음 (긴 보도자료 중간의 '담보비율' 같은 단어는 의미 검색이 놓침)
    by_keyword = retriever.keyword_search(vectors[0], route.keywords, SEARCH_LIMIT) if not corp_code else []
    # 보도자료는 회사 코드가 없어 회사로 좁힌 검색에서 빠지므로 회사명으로 따로 찾음
    press = retriever.press_search(vectors[0], names, dates, SEARCH_LIMIT) if names or dates else []
    found = merge_results([found, by_keyword, [] if names else press])
    if route.kind == 'fact':
        # 사실 질문(공시·제도·심화 문제)은 DB 자료로만 답함. 용어 사전 뜻풀이는 순위를 매기기 전에 뺌 (근거 자리를 차지하지 않게)
        found = [c for c in found if not c.source_key.startswith('glossary:')]
    chunks = rerank(found, retriever.completed_chapters(user_id), min_score, fact=route.kind == 'fact', dates=dates,
                    max_disclosures=None if corp_code else MAX_DISCLOSURES_NO_CORP,
                    keyword_ids=frozenset(c.doc_id for c in by_keyword))
    chunks = with_heads(chunks, retriever.head_chunks([c.source_key for c in chunks if c.source_type == 'disclosure']))
    if route.kind != 'fact':
        chunks = merge_glossary(retriever.glossary_chunks(f'{question} {route.search_query}'), chunks)
    # 회사 공시나 제목이 같은 다른 날짜 보도자료가 순위를 채워 밀려나지 않게, 순위와 따로 골라 사전 근거까지 합친 뒤에 붙임
    chunks = append_new(chunks, rerank(press, set(), min_score, top_k=MAX_MATCHED_PRESS, dates=dates))
    if corp_code and not dates:
        # 회사 공시끼리는 유사도 차이가 작아 답이 든 공시가 밀려남. 핵심 단어를 담은 그 회사 공시를 더함 (날짜가 있으면 그날 문서를 이미 따로 검색)
        by_corp = retriever.corp_keyword_search(vectors[0], corp_code, title_words(route.keywords), SEARCH_LIMIT)
        chunks = append_new(chunks, [c for c in by_corp if c.score >= min_score], limit=MAX_CORP_KEYWORD)
        if RECENT_PATTERN.search(question):
            keys = recent_filings(retriever.filings(corp_code), found, asks_any_kind(question, title_words(route.keywords), names))
            chunks = append_new(chunks, retriever.recent_chunks(vectors[0], corp_code, keys))
    if not corp_code:
        # 의미 검색 상위가 관계없는 자료로 차면 핵심 단어를 담은 자료를 1건 보장 (뒤의 '예정' 후속 검색 기준도 이 자료로 잡힘)
        chunks = keyword_anchor(chunks, [c for c in by_keyword if c.score >= min_score], tuple(route.keywords))
        # 기간·경과 질문은 시작·연장·종료 보도가 따로 나와 유사도 상위에 한 건만 들어오기 쉬움. 제목이 같은 주제인 보도자료를 더함
        # 분류 LLM이 사실·개념을 오가도 같게 적용하고, 사전 근거를 합쳐 TOP_K로 자른 뒤에 붙임
        related = retriever.title_search(vectors[0], title_words(route.keywords), SEARCH_LIMIT)
        chunks = topic_extras(chunks, [c for c in related if c.score >= min_score])
        # '예정' 보도자료만 있으면 실제 시행 여부를 모름. 시행·출범 사실은 다른 주제 보도자료 본문 중간에 있어 유사도가 낮음
        followup = scheduled_followup(chunks)
        if followup:
            after, due_dates = followup
            later = retriever.followup_search(vectors[0], title_words(route.keywords), after, due_dates, SEARCH_LIMIT)
            # 예정일 표기까지 맞으면 유사도 기준 없이 인정 (본문 한 문장이라 유사도가 기준 아래로 나옴)
            chunks = topic_extras(chunks, [c for c in later if due_dates or c.score >= min_score], limit=MAX_FOLLOWUPS)

    company = _company_note(route.stock, official)
    if route.advice:
        return _advice(question, route.search_query, chunks, llm, rating, company)

    if chunks:
        raw = llm.complete_json(prompts.with_depth(prompts.ANSWER_SYSTEM, rating),
                                [{'role': 'user', 'content': _user_prompt(question, route.search_query, chunks, company)}],
                                ANSWER_TOKENS)
        citations = valid_citations(raw.get('citations'), len(chunks))
        answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
        grounded = bool(answer.strip()) and bool(citations)
        if route.kind == 'fact':
            grounded = grounded and any(is_official(chunks[n - 1]) for n in citations)
        if grounded:
            return ChatResult(answer.strip(), 'answer', source_cards(chunks, citations), cited_keys=cited_keys(chunks, citations))

    if route.kind == 'fact':
        return ChatResult(prompts.NO_EVIDENCE_MESSAGE, 'no_evidence')
    raw = llm.complete_json(prompts.with_depth(prompts.GENERAL_SYSTEM, rating),
                            [{'role': 'user', 'content': route.search_query}], ANSWER_TOKENS)
    answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
    if not answer.strip():
        return ChatResult(prompts.NO_EVIDENCE_MESSAGE, 'no_evidence')
    return ChatResult(f'{prompts.GENERAL_NOTICE}\n{answer.strip()}', 'general')


def _web_offered(row, question: str) -> bool:
    turns = state.history(row)
    return bool(turns) and turns[-1]['answer_type'] == 'no_evidence' and turns[-1]['question'] == question


_MD_SOURCE = re.compile(r'\s*\(\[[^\]]*\]\([^)]*\)\)')  # ([사이트](주소)) 출처 표기
_MD_LINK = re.compile(r'\[([^\]]*)\]\([^)]*\)')          # [글](주소) → 글
_MD_BOLD = re.compile(r'\*\*(.+?)\*\*')
_BARE_URL = re.compile(r'\s*\(?https?://[^\s)]+\)?')


# 100만 이상 금액·주식 수: 쉼표 숫자 또는 7자리 이상 숫자 + 원·주. 이미 괄호 안에 병기된 숫자는 제외
_BIG_NUMBER = re.compile(r'(?<![\d,(])(\d{1,3}(?:,\d{3}){2,}|\d{7,})\s?(원|주)')


def korean_amounts(text: str) -> str:
    '''100만 이상 금액·주식 수 앞에 조·억·만 단위 표기를 붙임. 원래 숫자는 괄호에 그대로 남겨 값을 바꾸지 않음'''
    def repl(match: re.Match) -> str:
        digits, unit_word = match.groups()
        n = int(digits.replace(',', ''))
        if n < 10 ** 6:
            return match.group(0)
        parts = []
        for unit, size in (('조', 10 ** 12), ('억', 10 ** 8), ('만', 10 ** 4)):
            if n >= size:
                parts.append(f'{n // size:,}{unit}')
                n %= size
        if n:
            parts.append(f'{n:,}')
        return f'{" ".join(parts)} {unit_word}({digits}{unit_word})'
    return _BIG_NUMBER.sub(repl, text)


def clean_web_text(text: str) -> str:
    '''웹 검색 답변 본문의 출처 링크·주소·굵은 글씨 표시를 지움 (출처는 출처 카드로 표시)'''
    for pattern, repl in ((_MD_SOURCE, ''), (_MD_LINK, r'\1'), (_MD_BOLD, r'\1'), (_BARE_URL, '')):
        text = pattern.sub(repl, text)
    return text.strip()


def _strip_tracking(url: str) -> str:
    '''주소의 utm_* 추적 값 제거 (예: ?utm_source=openai)'''
    parts = urlsplit(url)
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.startswith('utm_')])
    return urlunsplit(parts._replace(query=query))


def web_source_cards(pages: list[dict]) -> list[dict]:
    '''웹 검색 출처 카드. 같은 주소는 한 번, 날짜가 없어 published_at은 빈 문자열'''
    cards, seen = [], set()
    for page in pages:
        url = _strip_tracking(page['url'])
        if url in seen:
            continue
        seen.add(url)
        site = urlsplit(url).netloc
        cards.append({'n': len(cards) + 1, 'source_type': 'web', 'label': SOURCE_LABELS['web'],
                      'title': page.get('title') or site, 'publisher': site, 'published_at': '', 'url': url})
    return cards


def _web_answer(question: str, llm: LLMClient, rating: float) -> ChatResult:
    '''근거 없음 뒤 웹 검색 답변: 안내 문구 + 정리한 본문 + 웹 출처 카드'''
    text, pages = llm.web_answer(prompts.with_depth(prompts.WEB_SYSTEM, rating), question, ANSWER_TOKENS)
    text = clean_web_text(text)
    if not text:
        raise LLMUnavailable('빈 웹 검색 답변')
    return ChatResult(f'{prompts.WEB_NOTICE}\n{text}', 'web', web_source_cards(pages))


def _glossary_result(rows: list[dict]) -> ChatResult:
    '''사전 직접 답변: 출처 카드는 그 단어의 사전 문서 1장'''
    term = rows[0]['term']
    updated = max((r['updated_at'] for r in rows if r['updated_at']), default=None)
    card = {'n': 1, 'source_type': 'lesson', 'label': SOURCE_LABELS['lesson'], 'title': f'용어 사전: {term}',
            'publisher': LEARNING_PUBLISHER, 'published_at': (updated or state.now_utc()).date().isoformat(),
            'url': f'/glossary/{term}'}
    return ChatResult(glossary.glossary_answer(rows), 'answer', [card], term_notes=glossary.term_notes(rows))


def _today_answer(db: Session, user_id: int, llm: LLMClient, rating: float) -> ChatResult:
    '''오늘 완료한 레슨의 단어를 LLM이 요약. 출처 카드는 레슨마다 1장 (다시 보기 링크)'''
    today = today_kst()
    lessons = lessons_done_on(db, user_id, today)
    words = list(dict.fromkeys((w.term, w.explanation) for _, lesson in lessons for w in lesson.words))
    if not words:
        return ChatResult(prompts.TODAY_EMPTY_MESSAGE, 'app_help')
    listing = '\n'.join(f'- {term}: {explanation}' for term, explanation in words)
    try:
        raw = llm.complete_json(prompts.with_depth(prompts.TODAY_SYSTEM, rating),
                                [{'role': 'user', 'content': f'[오늘 배운 단어]\n{listing}'}], ANSWER_TOKENS)
    except LLMUnavailable:
        raw = {}  # 뜻풀이는 이미 있으므로 503 대신 목록으로 답함
    answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
    cards = [{'n': n, 'source_type': 'lesson', 'label': SOURCE_LABELS['lesson'],
              'title': f'{lesson.chapter_title}: {lesson.title}', 'publisher': LEARNING_PUBLISHER,
              'published_at': today.isoformat(), 'url': f'/lesson/{lesson.lesson_id}?mode=review&round={round_no}'}
             for n, (round_no, lesson) in enumerate(lessons, 1)]
    return ChatResult(answer.strip() or f'오늘은 단어 {len(words)}개를 배웠다.\n{listing}', 'answer', cards)


def _advice(question: str, search_query: str, chunks, llm: LLMClient, rating: float, company: str = '') -> ChatResult:
    '''매매 권유 질문: 거절 문구는 항상 맨 앞에 고정, 근거가 있으면 관련 내용만 덧붙임'''
    if not chunks:
        return ChatResult(prompts.ADVICE_REFUSAL, 'advice')
    raw = llm.complete_json(prompts.with_depth(prompts.ADVICE_SYSTEM, rating),
                            [{'role': 'user', 'content': _user_prompt(question, search_query, chunks, company)}], ANSWER_TOKENS)
    citations = valid_citations(raw.get('citations'), len(chunks))
    answer = raw.get('answer') if isinstance(raw.get('answer'), str) else ''
    if not answer.strip() or not citations:
        return ChatResult(prompts.ADVICE_REFUSAL, 'advice')
    return ChatResult(f'{prompts.ADVICE_NOTICE}\n{answer.strip()}', 'advice', source_cards(chunks, citations),
                      cited_keys=cited_keys(chunks, citations))


def cited_keys(chunks, citations: list[int]) -> list[str]:
    '''인용한 근거의 source_key (학습 자료 제외. 회사가 없는 문서는 신호 적립 때 걸러짐)'''
    return list(dict.fromkeys(chunks[n - 1].source_key for n in citations if chunks[n - 1].source_type != 'lesson'))


def _company_note(asked: str | None, official: str | None) -> str:
    '''별칭 표에 있는 이름으로 물었을 때 어느 회사인지 알리는 문구. 표에 없는 이름은 LLM이 준 코드가 틀렸을 수 있어 적지 않음
    - '포스코'로 물으면 이름이 같은 비상장 자회사의 공시를 POSCO홀딩스의 것으로 답하는 경우 방지'''
    if not official or not alias_code(asked) or asked == official:
        return ''
    return (f"\n\n[질문의 회사]\n{official} (질문의 '{asked}'는 이 회사를 가리킴. 제목에 '자회사의 주요경영사항'이 있는 공시는 "
            f'자회사의 내용이므로 질문이 자회사를 물을 때만 씀)')


def _user_prompt(question: str, search_query: str, chunks, company: str = '') -> str:
    # 오늘 날짜: 예정일이 지난 근거를 '예정이다'로 옮기지 않게 함 (ANSWER_SYSTEM 규칙)
    return (f'[오늘]\n{today_kst().isoformat()}\n\n[근거]\n{context_block(chunks)}\n\n[질문]\n{question}'
            f'\n\n[질문 뜻]\n{search_query}{company}')
