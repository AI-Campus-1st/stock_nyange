'''RAG 챗봇 API 테스트: 실제 OpenAI·pgvector 대신 가짜 LLM과 가짜 검색 사용

- 가짜 LLM은 시스템 프롬프트 종류(분류 / 답변 / 매매 권유 / 일반 설명)별로 정해 둔 응답을 돌려주고 받은 메시지를 기록
'''

from dataclasses import replace
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.chat import prompts, state
from app.chat.guard import is_stock_code, is_today_summary, parse_route
from app.chat.llm import LLMUnavailable, get_llm
from app.chat.persona import apply_nyang
from app.chat.service import clean_web_text, korean_amounts, web_source_cards
from app.chat.retrieval import KEYWORD_BOOST, Filing, asks_any_kind, cap_per_date, recent_filings, MAX_PRESS_CHUNKS_PER_DOC, RECENCY_BOOST, Chunk, press_key, keyword_anchor, scheduled_followup, title_words, topic_extras, PgVectorRetriever, english_in, get_retriever_factory, merge_glossary, merge_results, pick_glossary, question_dates, recency, rerank, source_cards, valid_citations, with_heads
from app.config import get_settings
from app.models import ServerSession, User, UserSkill
from tests.conftest import user_id_of
from tests.test_accounts import login, signup, web  # noqa: F401 (web은 픽스처)
from tests.test_lessons import finish, start, user  # noqa: F401 (user는 레슨 자료 픽스처)


def chunk(n, source_type='lesson', score=0.8, chapter=1, key=None, official=False):
    return Chunk(doc_id=n, source_type=source_type, source_key=key or f'{source_type}:{n}', content=f'근거 내용 {n}',
                 title=f'문서 {n}', url=f'https://example.org/{n}', published_at=date(2026, 11, 1),
                 publisher='기관', chapter_no=chapter if source_type == 'lesson' else None, score=score, official=official)


class FakeLLM:
    def __init__(self, route, answer=None, general=None, fail=False, web=None):
        self.route, self.answer, self.general, self.fail, self.web = route, answer, general, fail, web
        self.calls = []

    def complete_json(self, system, messages, max_tokens):
        if self.fail:
            raise LLMUnavailable('test')
        self.calls.append((system, messages))
        if system == prompts.ROUTER_SYSTEM:
            return self.route
        if system.startswith(prompts.GENERAL_SYSTEM):
            return self.general or {'answer': ''}
        return self.answer or {'answer': '', 'citations': []}

    def embed(self, texts):
        return [[0.1] * 3 for _ in texts]

    def web_answer(self, system, question, max_tokens):
        self.calls.append((system, [{'role': 'user', 'content': question}]))
        return self.web or ('', [])

    def kinds(self):
        # 설명 깊이가 뒤에 붙으므로 앞부분으로 구분. ADVICE_SYSTEM은 ANSWER_SYSTEM으로 시작해 먼저 확인
        names = {prompts.ROUTER_SYSTEM: 'router', prompts.ADVICE_SYSTEM: 'advice', prompts.ANSWER_SYSTEM: 'answer',
                 prompts.GENERAL_SYSTEM: 'general', prompts.WEB_SYSTEM: 'web', prompts.TODAY_SYSTEM: 'today'}
        return [next(name for prompt, name in names.items() if s.startswith(prompt)) for s, _ in self.calls]


class FakeRetriever:
    def __init__(self, chunks, corp=None, terms=None, glossary=None, heads=None, by_keyword=None, by_title=None, by_followup=None,
                 by_press=None, by_corp=None, official='가나전자',
                 filed=(), recent=()):
        self.filed, self.recent, self.recent_keys = list(filed), list(recent), None
        self.official = official  # corp가 dict이면 회사명·종목코드 → corp_code, 아니면 항상 그 값
        self.by_corp, self.corp_words = by_corp or [], None
        self.by_press, self.press_args = by_press or [], None
        self.by_keyword, self.keywords = by_keyword or [], None
        self.by_title, self.title_words = by_title or [], None
        self.by_followup, self.followup_args = by_followup or [], None
        self.chunks, self.corp, self.searched, self.heads = chunks, corp, [], heads or []
        self.terms, self.glossary = terms or {}, glossary or []  # terms: 공백 없는 단어 → 사전 행 목록

    def find_corp(self, stock):
        return self.corp.get(stock) if isinstance(self.corp, dict) else self.corp

    def corp_name(self, corp_code):
        return self.official

    def completed_chapters(self, user_id):
        return set()

    def search(self, vector, corp_code, limit, dates=frozenset(), no_disclosures=False):
        self.searched.append((corp_code, dates) if dates else ('no_disclosures' if no_disclosures else corp_code))
        return [c for c in self.chunks if c.source_type != 'disclosure'] if no_disclosures else self.chunks

    def keyword_search(self, vector, keywords, limit):
        self.keywords = keywords
        return self.by_keyword

    def title_search(self, vector, words, limit):
        self.title_words = words
        return self.by_title

    def followup_search(self, vector, words, after, dates, limit):
        self.followup_args = (after, dates)
        return self.by_followup

    def press_search(self, vector, names, dates, limit):
        self.press_args = (names, dates)
        return self.by_press

    def corp_keyword_search(self, vector, corp_code, words, limit):
        self.corp_words = words
        return self.by_corp

    def filings(self, corp_code):
        return self.filed

    def recent_chunks(self, vector, corp_code, keys):
        self.recent_keys = keys
        return self.recent

    def find_term(self, candidates):
        return next((self.terms[c] for c in candidates if c in self.terms), [])

    def glossary_chunks(self, text):
        return self.glossary

    def head_chunks(self, source_keys):
        return [h for h in self.heads if h.source_key in source_keys]


def term_row(term, category, explanation, english='Exchange Rate', subcategory=None):
    return {'term': term, 'category': category, 'subcategory': subcategory, 'english': english,
            'explanation': explanation, 'updated_at': datetime(2026, 12, 2)}


ROUTE_CONCEPT = {'topic': 'finance', 'advice': False, 'kind': 'concept', 'stock': None, 'search_query': '유상증자 뜻'}
ROUTE_FACT = {'topic': 'finance', 'advice': False, 'kind': 'fact', 'stock': '가나전자', 'search_query': '가나전자 최근 공시'}


@pytest.fixture
def use(client):
    '''가짜 LLM·검색을 앱에 연결하는 함수를 돌려줌'''
    def _use(llm, retriever):
        client.app.dependency_overrides[get_llm] = lambda: llm
        client.app.dependency_overrides[get_retriever_factory] = lambda: (lambda db: retriever)
        return llm, retriever
    yield _use


def ask(client, question):
    return client.post('/api/chat', json={'question': question})


def test_requires_login(client):
    response = client.post('/api/chat', json={'question': '유상증자가 뭐야'}, headers={'X-Dev-User': ''})
    assert response.status_code == 401


def test_off_topic_is_blocked_without_search(client, use):
    llm, retriever = use(FakeLLM({'topic': 'off_topic', 'advice': False, 'kind': 'concept', 'search_query': '점심'}),
                         FakeRetriever([chunk(1)]))
    body = ask(client, '오늘 점심 뭐 먹지').json()
    assert body['answer_type'] == 'off_topic' and body['answer'] == apply_nyang(prompts.OFF_TOPIC_MESSAGE)
    assert retriever.searched == [] and llm.kinds() == ['router']


def test_app_help_returns_fixed_guide(client, use):
    use(FakeLLM({'topic': 'app_help', 'advice': False, 'kind': 'concept', 'search_query': '단어장 위치'}), FakeRetriever([]))
    body = ask(client, '단어장은 어디서 봐요?').json()
    assert body['answer_type'] == 'app_help' and body['answer'] == apply_nyang(prompts.APP_HELP_MESSAGE)


def test_grounded_answer_with_source_cards(client, use):
    chunks = [chunk(1), chunk(2, 'press'), chunk(3, 'press')]
    use(FakeLLM(ROUTE_CONCEPT, answer={'answer': '유상증자는 ... [1][2]', 'citations': [1, 2, 2, 9]}), FakeRetriever(chunks))
    body = ask(client, '유상증자가 뭐야?').json()
    assert body['answer_type'] == 'answer'
    assert [(s['n'], s['label']) for s in body['sources']] == [(1, '학습 자료'), (2, '보도자료')]  # 없는 번호 9, 중복 2 제거


def test_fact_question_needs_official_source(client, use):
    '''사실 질문은 학습 자료만 인용하면 근거 부족으로 거절 (F-15)'''
    use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}), FakeRetriever([chunk(1, 'lesson')], corp='00000001'))
    body = ask(client, '가나전자가 최근 낸 공시 알려줘').json()
    assert body['answer_type'] == 'no_evidence' and body['answer'] == apply_nyang(prompts.NO_EVIDENCE_MESSAGE)


def test_fact_question_filters_by_company(client, use):
    _, retriever = use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}),
                       FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    body = ask(client, '가나전자가 최근 낸 공시 알려줘').json()
    assert body['answer_type'] == 'answer' and retriever.searched == ['00000001', '00000001']  # 검색 질문, 원래 질문


def test_concept_without_evidence_gets_general_explanation(client, use):
    llm, _ = use(FakeLLM(ROUTE_CONCEPT, general={'answer': '일반적인 설명이에요'}), FakeRetriever([chunk(1, score=0.1)]))
    body = ask(client, '유상증자가 뭐야?').json()
    assert body['answer_type'] == 'general' and body['answer'].startswith(apply_nyang(prompts.GENERAL_NOTICE))
    assert body['sources'] == [] and llm.kinds() == ['router', 'general']  # 유사도 미달 근거로는 답변 생성 안 함


def test_fact_without_evidence_is_refused(client, use):
    llm, _ = use(FakeLLM(ROUTE_FACT), FakeRetriever([]))
    body = ask(client, '가나전자 유상증자 했어?').json()
    assert body['answer_type'] == 'no_evidence' and llm.kinds() == ['router']


def test_advice_detected_by_rule_even_if_llm_misses(client, use):
    '''LLM이 advice=false라고 해도 "사도 돼"는 매매 권유로 처리 (F-18)'''
    route = {**ROUTE_FACT, 'advice': False}
    llm, _ = use(FakeLLM(route, answer={'answer': '참고 내용 [1]', 'citations': [1]}), FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    body = ask(client, '가나전자 지금 사도 돼?').json()
    assert body['answer_type'] == 'advice' and body['answer'].startswith(apply_nyang(prompts.ADVICE_NOTICE))
    assert llm.kinds() == ['router', 'advice']


def test_advice_without_evidence_only_refuses(client, use):
    use(FakeLLM({**ROUTE_FACT, 'advice': True}), FakeRetriever([]))
    body = ask(client, '가나전자 팔까?').json()
    assert body['answer_type'] == 'advice' and body['answer'] == apply_nyang(prompts.ADVICE_REFUSAL) and body['sources'] == []


def test_chat_kept_in_login_session(web, use, db_session):
    '''쿠키 로그인이면 대화가 로그인 세션(기기)별로 저장되고, 로그아웃하면 사라짐'''
    use(FakeLLM(ROUTE_CONCEPT, general={'answer': '설명'}), FakeRetriever([]))
    signup(web)
    assert ask(web, '상한가가 뭐야?').status_code == 200
    assert len(web.get('/api/chat/history').json()) == 1
    other = TestClient(web.app)  # 같은 계정, 다른 기기
    login(other)
    assert other.get('/api/chat/history').json() == []
    with db_session() as db:  # 개발용 고정 세션은 만들지 않음
        uid = db.scalar(select(User.user_id).where(User.nickname == '냥이1'))
        assert db.get(ServerSession, state.session_key_for(uid)) is None
    web.post('/api/auth/logout')
    login(web)
    assert web.get('/api/chat/history').json() == []


def test_quiz_lock_blocks_chat_and_unlocks(client, use, db_session):
    llm, _ = use(FakeLLM(ROUTE_CONCEPT, general={'answer': '설명'}), FakeRetriever([]))
    uid = user_id_of(client, db_session)
    with db_session() as db:
        state.lock_for_quiz(db, None, uid)
    response = ask(client, '상한가가 뭐야?')
    assert response.status_code == 409 and response.json()['error']['code'] == 'QUIZ_IN_PROGRESS'
    assert llm.calls == []  # 잠금 중에는 LLM 호출·요청 수 차감 없음
    with db_session() as db:
        state.unlock_quiz(db, None, uid)
    assert ask(client, '상한가가 뭐야?').status_code == 200


def test_daily_limit(client, use, monkeypatch):
    monkeypatch.setenv('LLM_DAILY_REQUEST_LIMIT', '2')
    get_settings.cache_clear()
    try:
        use(FakeLLM({'topic': 'off_topic', 'search_query': 'x'}), FakeRetriever([]))
        assert [ask(client, f'질문 {i}').status_code for i in range(3)] == [200, 200, 429]
    finally:
        get_settings.cache_clear()


def test_llm_failure_returns_503(client, use):
    use(FakeLLM(ROUTE_CONCEPT, fail=True), FakeRetriever([]))
    response = ask(client, '유상증자가 뭐야?')
    assert response.status_code == 503 and response.json()['error']['code'] == 'LLM_UNAVAILABLE'


def test_history_is_kept_and_sent_as_context(client, use):
    llm, _ = use(FakeLLM(ROUTE_CONCEPT, answer={'answer': '답변 [1]', 'citations': [1]}), FakeRetriever([chunk(1)]))
    ask(client, '유상증자가 뭐야?')
    ask(client, '그럼 무상증자는?')
    history = client.get('/api/chat/history').json()
    assert [t['question'] for t in history] == ['유상증자가 뭐야?', '그럼 무상증자는?']
    second_router_messages = [m for s, m in llm.calls if s == prompts.ROUTER_SYSTEM][1]
    assert second_router_messages[0] == {'role': 'user', 'content': '유상증자가 뭐야?'}  # 이전 질문이 맥락으로 전달
    assert all('tester' not in str(m) for _, m in llm.calls)  # 닉네임은 LLM에 보내지 않음 (8-2)


@pytest.mark.parametrize('question, code', [
    ('', 'EMPTY_QUESTION'),
    ('   ', 'EMPTY_QUESTION'),
    ('가' * 501, 'QUESTION_TOO_LONG'),
])
def test_question_length_limit(client, use, question, code):
    use(FakeLLM(ROUTE_CONCEPT), FakeRetriever([]))
    res = ask(client, question)
    assert res.status_code == 422 and res.json()['error']['code'] == code


def test_question_length_counts_after_strip(client, use):
    '''앞뒤 공백을 지운 뒤 500자 이하면 통과'''
    use(FakeLLM(ROUTE_CONCEPT), FakeRetriever([]))
    assert ask(client, '  ' + '가' * 500 + '  ').status_code == 200


def test_rerank_threshold_and_completed_chapter_boost():
    chunks = [chunk(1, score=0.50, chapter=2), chunk(2, score=0.49, chapter=1), chunk(3, score=0.2)]
    assert [c.doc_id for c in rerank(chunks, completed={1}, min_score=0.3)] == [2, 1]


def test_citation_and_card_helpers():
    assert valid_citations([1, '2', True, 3, 1, 0], 3) == [1, 3]


def test_source_cards_merge_by_original_link():
    '''같은 공시의 본문 청크와 항목 표는 카드 1장(먼저 인용한 번호), 다른 공시는 따로'''
    body = replace(chunk(1, 'disclosure', key='20261201000340'), url='https://example.org/A')
    table = replace(chunk(2, 'disclosure', key='20261201000340:table'), url='https://example.org/A')
    chunks = [body, replace(body, doc_id=3), table, chunk(4, 'disclosure', key='20261201000341')]
    assert [c['n'] for c in source_cards(chunks, [3, 1, 2, 4])] == [3, 4]


class ReasoningLLM(FakeLLM):
    '''추론 토큰이 한도에 포함되는 모델 흉내: 분류에 필요한 토큰보다 한도가 작으면 빈 응답이라 실패'''
    ROUTER_USAGE = 399  # 실제 분류 호출에서 측정한 최대 사용량 (추론 토큰 포함)

    def complete_json(self, system, messages, max_tokens):
        if system == prompts.ROUTER_SYSTEM and max_tokens < self.ROUTER_USAGE:
            raise LLMUnavailable('JSON이 아닌 응답')
        return super().complete_json(system, messages, max_tokens)


def test_router_token_limit_leaves_room_for_reasoning(client, use):
    '''분류 한도가 추론 토큰까지 감당해 503 없이 답변까지 진행'''
    llm = ReasoningLLM(ROUTE_CONCEPT, answer={'answer': '설명 [1]', 'citations': [1]})
    use(llm, FakeRetriever([chunk(1)]))
    response = ask(client, '유상증자가 뭐야?')
    assert response.status_code == 200 and llm.kinds()[0] == 'router'


def test_missing_openai_settings_returns_503(client, monkeypatch):
    '''가짜 LLM 없이 키·모델이 비어 있으면 OpenAI를 부르지 않고 503'''
    monkeypatch.setenv('OPENAI_API_KEY', '')
    get_settings.cache_clear()
    try:
        response = ask(client, '유상증자가 뭐야?')
        assert response.status_code == 503 and response.json()['error']['code'] == 'LLM_UNAVAILABLE'
    finally:
        get_settings.cache_clear()


def test_definition_question_is_answered_from_glossary(client, use):
    '''뜻만 묻는 질문은 LLM 없이 사전 뜻풀이로 답하고 하루 한도는 차감 (#219)'''
    rows = [term_row('환율', '금융·경제', '다른 나라 돈과 바꿀 때의 교환 비율', subcategory='환율·국제수지')]
    llm, _ = use(FakeLLM(ROUTE_CONCEPT), FakeRetriever([], terms={'환율': rows}))
    body = ask(client, '환율이 뭐야?').json()
    assert body['answer'] == apply_nyang("환율은 '다른 나라 돈과 바꿀 때의 교환 비율'이라는 뜻이다.")
    assert body['answer_type'] == 'answer' and llm.calls == []
    assert body['term_notes'] == [{'term': '환율', 'english': 'Exchange Rate', 'category': '금융·경제', 'subcategory': '환율·국제수지'}]
    assert [(s['title'], s['url']) for s in body['sources']] == [('용어 사전: 환율', '/glossary/환율')]
    assert body['remaining_today'] == get_settings().llm_daily_limit - 1
    assert client.get('/api/chat/history').json()[-1]['term_notes'] == body['term_notes']


def test_duplicate_term_shows_each_meaning_only_when_different(client, use):
    same = [term_row('상한가', '주식·시장', '하루 최대 상승 가격'), term_row('상한가', '기업·공시', '하루 최대 상승 가격')]
    diff = [term_row('거래정지', '주식·시장', '매매를 멈추는 것'), term_row('거래정지', '기업·공시', '매매를 멈추는 것. 공시 사유')]
    use(FakeLLM(ROUTE_CONCEPT), FakeRetriever([], terms={'상한가': same, '거래정지': diff}))
    body = ask(client, '상한가 뜻').json()
    assert body['answer'].count('하루 최대 상승 가격') == 1 and len(body['term_notes']) == 2
    body = ask(client, '거래정지란 무슨 뜻이야?').json()
    assert '- 주식·시장: 매매를 멈추는 것\n- 기업·공시: 매매를 멈추는 것. 공시 사유' in body['answer']


def test_other_questions_get_glossary_evidence(client, use):
    '''뜻만 묻는 질문이 아니면 LLM으로 답하되, 질문에 든 사전 단어의 문서를 근거 맨 앞에 넣음 (2단계)'''
    term_doc = chunk(9, key='glossary:환율:금융·경제', score=1.0)
    llm, _ = use(FakeLLM(ROUTE_CONCEPT, answer={'answer': '설명이다', 'citations': [1]}),
                 FakeRetriever([chunk(1, score=0.1)], terms={'환율': [term_row('환율', '금융·경제', '교환 비율')]}, glossary=[term_doc]))
    body = ask(client, '환율이 오르면 주식은 어떻게 돼?').json()
    assert body['answer_type'] == 'answer' and body['term_notes'] == []
    assert body['sources'][0]['title'] == '문서 9' and llm.kinds() == ['router', 'answer']


def test_definition_candidates():
    from app.chat.glossary import definition_candidates
    assert '환율' in definition_candidates('환율이 뭐야?')
    assert '주가수익비율' in definition_candidates('주가 수익 비율의 의미')
    assert definition_candidates('환율이 오르면 주식은 어떻게 돼?') == []
    assert definition_candidates('뭐야?') == []


def test_glossary_answer_josa():
    from app.chat.glossary import glossary_answer
    assert glossary_answer([term_row('PER', 'a', '주가를 주당순이익으로 나눈 값')]) == "PER은(는) '주가를 주당순이익으로 나눈 값'이라는 뜻이다."
    assert glossary_answer([term_row('사이드카', 'a', '주문을 멈추는 제도')]) == "사이드카는 '주문을 멈추는 제도'라는 뜻이다."


def test_pick_and_merge_glossary():
    docs = [chunk(1, key='glossary:상장:a'), chunk(2, key='glossary:상장예비심사:a'), chunk(3, key='glossary:공시:a'),
            chunk(4, key='glossary:공시:b'), chunk(5, key='glossary:주식:a')]
    picked = pick_glossary(docs, max_terms=2)
    assert [c.doc_id for c in picked] == [2, 3, 4]  # 긴 단어 우선, 더 긴 단어에 포함된 '상장' 제외
    merged = merge_glossary(picked[:1], [chunk(2, key='glossary:상장예비심사:a'), chunk(7)], top_k=6)
    assert [c.doc_id for c in merged] == [2, 7]


def test_english_in_is_case_sensitive_whole_word():
    assert english_in('PER', 'PER 높은 회사는 비싸?') and english_in('PER', 'PER이 높으면')
    assert not english_in('PER', 'per 높은 회사') and not english_in('IR', 'IRP 계좌') and not english_in('PER', 'SUPER')


def test_fact_question_accepts_challenge_question_doc(client, use):
    '''심화 문제 문서는 공시·보도자료 원문을 지문으로 담고 있어 사실 질문 근거로 인정 (#238)'''
    use(FakeLLM(ROUTE_FACT, answer={'answer': '정답은 3번이다', 'citations': [1]}),
        FakeRetriever([chunk(1, 'lesson', key='question:155', official=True)], corp='00000001'))
    assert ask(client, '가나전자 불성실공시 문제 정답이 몇 번이야?').json()['answer_type'] == 'answer'


def test_merge_results_keeps_best_score():
    merged = merge_results([[chunk(1, score=0.4), chunk(2, score=0.6)], [chunk(1, score=0.7)]])
    assert sorted((c.doc_id, c.score) for c in merged) == [(1, 0.7), (2, 0.6)]


def test_rerank_boosts_official_docs_only_for_fact():
    '''사실 질문은 공시·심화 문제가 유사도가 조금 낮아도 학습 자료보다 앞'''
    chunks = [chunk(1, 'lesson', score=0.62), chunk(2, 'disclosure', score=0.60),
              chunk(3, 'lesson', score=0.59, key='question:9', official=True)]
    assert [c.doc_id for c in rerank(chunks, set(), 0.3, fact=True)] == [2, 3, 1]
    assert [c.doc_id for c in rerank(chunks, set(), 0.3)] == [1, 2, 3]


def test_fact_question_with_official_docs_drops_glossary(client, use):
    '''공시·심화 문제 질문은 그 자료로만 답함. 사전 문서는 근거·출처 카드에 넣지 않음'''
    term_doc = chunk(9, key='glossary:불성실공시:a', score=1.0)
    llm, _ = use(FakeLLM(ROUTE_FACT, answer={'answer': '정답은 3번이다', 'citations': [1]}),
                 FakeRetriever([chunk(8, key='glossary:공시:a'), chunk(1, 'disclosure')], corp='00000001', glossary=[term_doc]))
    body = ask(client, '가나전자 불성실공시 문제 정답이 몇 번이야?').json()
    assert [s['title'] for s in body['sources']] == ['문서 1'] and body['term_notes'] == []
    assert '용어 사전' not in llm.calls[-1][1][-1]['content'] and 'glossary' not in str(llm.calls[-1])


WEB_REPLY = ('일반 주식의 **상한가는 +30%**다. 코넥스는 15%다. ([regulation.krx.co.kr](https://regulation.krx.co.kr/a.jsp?utm_source=openai))',
             [{'title': 'Regulation', 'url': 'https://regulation.krx.co.kr/a.jsp?utm_source=openai'},
              {'title': 'Regulation', 'url': 'https://regulation.krx.co.kr/a.jsp?utm_source=openai'}])


def test_web_search_after_no_evidence(client, use):
    '''근거 없음 답변 뒤 버튼 요청: 웹 검색 답변, 안내 문구, 웹 출처 카드, 하루 한도 1회 차감 (#257)'''
    llm, _ = use(FakeLLM(ROUTE_FACT, web=WEB_REPLY), FakeRetriever([], corp='00000001'))
    first = ask(client, '상한가 기준이 몇 퍼센트야?').json()
    assert first['answer_type'] == 'no_evidence' and first['answer'].endswith('찾아볼까냥?')
    body = client.post('/api/chat', json={'question': '상한가 기준이 몇 퍼센트야?', 'web_search': True}).json()
    assert body['answer_type'] == 'web' and body['answer'].startswith(apply_nyang(prompts.WEB_NOTICE))
    assert '**' not in body['answer'] and 'http' not in body['answer'] and '상한가는 +30%다냥.' in body['answer']
    assert [(s['label'], s['url'], s['published_at']) for s in body['sources']] == [('웹 검색', 'https://regulation.krx.co.kr/a.jsp', '')]
    assert body['remaining_today'] == first['remaining_today'] - 1 and llm.kinds() == ['router', 'web']
    assert llm.calls[-1][1] == [{'role': 'user', 'content': '상한가 기준이 몇 퍼센트야?'}]  # 질문만 전송
    # 화면은 이 값으로 새로 고침 뒤에도 웹 검색 질문을 구분
    assert [t['answer_type'] for t in client.get('/api/chat/history').json()] == ['no_evidence', 'web']


def test_web_search_requires_no_evidence_offer(client, use):
    '''직전 답변이 같은 질문의 근거 없음이 아니면 웹 검색 거절, 한도 차감·LLM 호출 없음 (범위 밖 질문 포함)'''
    llm, _ = use(FakeLLM({**ROUTE_CONCEPT, 'topic': 'off_topic'}, web=WEB_REPLY), FakeRetriever([]))
    first = ask(client, '오늘 점심 뭐 먹지?').json()
    assert first['answer_type'] == 'off_topic'
    response = client.post('/api/chat', json={'question': '오늘 점심 뭐 먹지?', 'web_search': True})
    assert response.status_code == 409 and response.json()['error']['code'] == 'WEB_SEARCH_NOT_OFFERED'
    assert llm.kinds() == ['router']
    second = ask(client, '유상증자가 뭐야 설명해줘').json()
    assert second['remaining_today'] == first['remaining_today'] - 1  # 거절된 요청은 차감 안 함


def test_clean_web_text_and_cards():
    assert clean_web_text('**30%**다. [KRX](https://a.kr/x) 참고 (https://b.kr/y)') == '30%다. KRX 참고'
    cards = web_source_cards([{'title': '', 'url': 'https://a.kr/x?id=1&utm_source=openai'}])
    assert cards == [{'n': 1, 'source_type': 'web', 'label': '웹 검색', 'title': 'a.kr', 'publisher': 'a.kr',
                      'published_at': '', 'url': 'https://a.kr/x?id=1'}]


def test_find_corp_falls_back_to_latest_disclosure(db_session):
    '''corp_master가 비어 있으면 공시 원문에서 같은 이름 중 가장 최근 공시한 회사'''
    from sqlalchemy import text
    db = db_session()
    db.execute(text('CREATE TABLE corp_master (corp_code TEXT, corp_name TEXT, stock_code TEXT, listed_on DATE, delisted_on DATE)'))
    db.execute(text('CREATE TABLE raw_disclosures (rcept_no TEXT, corp_code TEXT, corp_name TEXT, stock_code TEXT, rcept_dt DATE)'))
    db.execute(text("INSERT INTO raw_disclosures VALUES ('1', '00144155', 'SK', '003600', '2015-01-02'), "
                    "('2', '00181712', 'SK', '034730', '2026-03-11'), ('3', '00139889', 'SKC', '011790', '2026-03-11')"))
    retriever = PgVectorRetriever(db)
    assert retriever.find_corp('SK') == '00181712'
    assert retriever.find_corp('011790') == '00139889'
    assert retriever.find_corp('없는회사') is None
    assert retriever.corp_name('00139889') == 'SKC' and retriever.corp_name('없음') is None
    db.execute(text("INSERT INTO corp_master VALUES ('99999999', 'SK', '034730', '2009-11-11', NULL)"))
    assert retriever.find_corp('SK') == '99999999'  # corp_master가 있으면 먼저 사용


def test_route_separates_company_name_and_code():
    '''회사명에 붙은 종목코드와 법인 표시를 뗌. 코드만 있으면 그대로 두고, 형식이 다른 stock_code는 버림'''
    def parsed(stock, code=None):
        route = parse_route({'stock': stock, 'stock_code': code}, '질문')
        return route.stock, route.stock_code
    assert parsed('드래곤플라이(030350)') == ('드래곤플라이', '030350')
    assert parsed('㈜세나테크놀로지') == parsed('세나테크놀로지(주)') == ('세나테크놀로지', None)
    assert parsed('네이버', '035420') == ('네이버', '035420')
    assert parsed('005930') == ('005930', None) and is_stock_code('0001A0')
    assert parsed('신한제10호기업인수목적', 'NASDAQ') == ('신한제10호기업인수목적', None) and parsed('㈜') == (None, None)


def test_company_name_is_looked_up_before_llm_code(client, use):
    '''LLM이 적은 종목코드가 다른 회사 것이어도 질문의 회사명으로 찾고, 이름으로 못 찾는 별칭만 코드로 찾음'''
    corps = {'가나전자': '00000001', '999999': '00000002'}
    for stock, searched, names in (('가나전자', '00000001', ('가나전자',)), ('가나', '00000002', ('가나', '가나전자'))):
        _, retriever = use(FakeLLM({**ROUTE_FACT, 'stock': stock, 'stock_code': '999999'}, answer={'answer': '...', 'citations': [1]}),
                           FakeRetriever([chunk(1, 'disclosure')], corp=corps))
        ask(client, f'{stock} 최근 공시 알려 줘')
        assert set(retriever.searched) == {searched} and retriever.press_args[0] == names


def test_company_alias_is_looked_up_before_llm_code(client, use):
    '''별칭 표의 종목코드를 LLM이 준 코드보다 먼저 씀. 같은 이름의 회사가 있으면 그 회사가 먼저'''
    for corps, stock, expected in (({'005490': '00000001', '999999': '00000002'}, '포스코', '00000001'),
                                   ({'005490': '00000001'}, 'posco', '00000001'),
                                   ({'247540': '00000001'}, '에코프로bm', '00000001'),
                                   ({'YG PLUS': '00000003', '122870': '00000001'}, 'YG PLUS', '00000003'),
                                   ({'포스코': '00000003', '005490': '00000001'}, '포스코', '00000003')):
        _, retriever = use(FakeLLM({**ROUTE_FACT, 'stock': stock, 'stock_code': '999999'}, answer={'answer': '...', 'citations': [1]}),
                           FakeRetriever([chunk(1, 'disclosure')], corp=corps))
        ask(client, f'{stock} 공시 알려 줘')
        assert set(retriever.searched) == {expected}


def test_prompt_names_company_when_question_uses_alias(client, use):
    '''별칭 표에 있는 이름으로 물을 때만 정식 회사명을 프롬프트에 적음'''
    for stock, noted in (('포스코', True), ('가나', False), ('가나전자', False)):
        llm, _ = use(FakeLLM({**ROUTE_FACT, 'stock': stock}, answer={'answer': '...', 'citations': [1]}),
                     FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
        ask(client, f'{stock} 공시 알려 줘')
        assert ('[질문의 회사]' in answer_prompt(llm)) == noted
        assert ('가나전자 (질문의' in answer_prompt(llm)) == noted


def test_with_heads_puts_disclosure_head_first_once():
    head = chunk(10, 'disclosure', score=0.0, key='disclosure:A')
    body1, body2 = chunk(11, 'disclosure', score=0.7, key='disclosure:A'), chunk(12, 'disclosure', score=0.6, key='disclosure:A')
    lesson = chunk(1, 'lesson', score=0.65)
    out = with_heads([body1, lesson, body2], [head])
    assert [c.doc_id for c in out] == [10, 11, 1, 12] and out[0].score == 0.7  # 같은 공시 머리 청크는 한 번만
    assert with_heads([head, body1], [head]) == [head, body1]  # 머리 청크가 이미 뽑혔으면 그대로


def test_fact_answer_context_includes_disclosure_head(client, use):
    head = Chunk(doc_id=20, source_type='disclosure', source_key='disclosure:B', content='매도금액 19억 원 결정 요약',
                 title='문서 20', url='', published_at=date(2026, 11, 30), publisher=None, chapter_no=None, score=0.0)
    llm, _ = use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}),
                 FakeRetriever([chunk(21, 'disclosure', key='disclosure:B')], corp='00000001', heads=[head]))
    body = ask(client, '가나전자 사채 매도 내용 알려줘').json()
    answer_messages = next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM))
    assert body['answer_type'] == 'answer' and '매도금액 19억 원 결정 요약' in str(answer_messages)
    assert len(body['sources']) == 1  # 같은 공시라 출처 카드는 하나


def test_question_dates_reads_full_dates_only():
    assert question_dates('2024년 4월 3일 공시와 2025.1.8 정정') == {date(2024, 4, 3), date(2025, 1, 8)}
    assert question_dates('2024-04-03') == {date(2024, 4, 3)}
    assert question_dates('2024년 4월 유상증자, 2024년 2월 30일') == frozenset()


def test_rerank_puts_same_date_disclosure_first():
    '''같은 회사의 비슷한 공시 중 질문에 적힌 날짜의 공시가 유사도가 조금 낮아도 앞'''
    newer = chunk(1, 'disclosure', score=0.69)
    asked = replace(chunk(2, 'disclosure', score=0.62), published_at=date(2024, 4, 3))
    assert [c.doc_id for c in rerank([newer, asked], set(), 0.3, fact=True, dates=frozenset({date(2024, 4, 3)}))] == [2, 1]
    assert [c.doc_id for c in rerank([newer, asked], set(), 0.3, fact=True)] == [1, 2]


def test_dated_question_adds_date_search_for_company(client, use):
    _, retriever = use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}),
                       FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    ask(client, '가나전자 2024년 4월 3일 유상증자 발행가액 알려줘')
    assert ('00000001', frozenset({date(2024, 4, 3)})) in retriever.searched
    _, retriever = use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}),
                       FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    ask(client, '가나전자 유상증자 발행가액 알려줘')
    assert all(not isinstance(s, tuple) for s in retriever.searched)  # 날짜 없으면 추가 검색 없음


def test_rerank_prefers_recent_official_docs_for_fact():
    '''사실 질문은 내용이 비슷하면 최근 보도자료가 앞. 2년 지난 자료는 가중치 없음, 개념 질문은 유사도 순'''
    today = date(2026, 12, 10)
    old = replace(chunk(1, 'press', score=0.62), published_at=date(2024, 1, 30))
    new = replace(chunk(2, 'press', score=0.61), published_at=date(2026, 5, 21))
    assert [c.doc_id for c in rerank([old, new], set(), 0.3, fact=True, today=today)] == [2, 1]
    assert [c.doc_id for c in rerank([old, new], set(), 0.3, today=today)] == [1, 2]
    assert recency(date(2024, 1, 30), today) == 0 and recency(today, today) == RECENCY_BOOST


def test_question_without_company_adds_search_without_disclosures(client, use):
    '''회사 없는 질문은 공시를 뺀 검색을 더하고 공시는 근거에서 제외 (보도자료가 최근 공시에 밀려 빠지지 않음)'''
    disclosures = [chunk(n, 'disclosure', score=0.70) for n in range(1, 6)]
    llm, retriever = use(FakeLLM({**ROUTE_FACT, 'stock': None}, answer={'answer': '...[1]', 'citations': [1]}),
                         FakeRetriever(disclosures + [chunk(9, 'press', score=0.60)]))
    body = ask(client, '공매도 금지 기간 알려줘').json()
    assert 'no_disclosures' in retriever.searched and body['answer_type'] == 'answer'
    prompt = str(next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM)))
    assert '문서 9' in prompt and '문서 1' not in prompt
    _, retriever = use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}),
                       FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    ask(client, '가나전자 최근 공시 알려줘')
    assert 'no_disclosures' not in retriever.searched  # 회사가 정해지면 그 회사 문서만 검색


def test_keyword_hit_ranks_above_similar_doc():
    '''키워드 검색으로 찾은 문서는 KEYWORD_BOOST만큼 앞섬 (유사도 기준 미만은 그대로 제외)'''
    hit, other, low = chunk(1, 'press', score=0.50), chunk(2, 'press', score=0.50 + KEYWORD_BOOST / 2), chunk(3, 'press', score=0.2)
    ranked = rerank([hit, other, low], set(), 0.3, fact=True, keyword_ids=frozenset({1, 3}))
    assert [c.doc_id for c in ranked] == [1, 2]


def test_question_without_company_adds_keyword_search(client, use):
    '''회사 없는 질문은 분류 LLM이 준 핵심 단어로 찾은 문서를 근거 후보에 넣음. 회사가 정해지면 키워드 검색 안 함'''
    route = {**ROUTE_FACT, 'stock': None, 'keywords': ['공매도', '담보비율', 7, 'x', '담보비율', '대주', '상환']}
    llm, retriever = use(FakeLLM(route, answer={'answer': '...', 'citations': [1]}),
                         FakeRetriever([chunk(1, 'press', score=0.60)], by_keyword=[chunk(9, 'press', score=0.40)]))
    ask(client, '공매도 담보비율은 어떻게 바뀌었어?')
    assert retriever.keywords == ('공매도', '담보비율', '대주')  # 2글자 미만·문자 아닌 값·중복 제외, 최대 3개
    assert '문서 9' in str(next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM)))
    _, retriever = use(FakeLLM({**ROUTE_FACT, 'keywords': ['공시']}, answer={'answer': '...', 'citations': [1]}),
                       FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    ask(client, '가나전자 최근 공시 알려줘')
    assert retriever.keywords is None


def test_rerank_caps_disclosures_when_no_company():
    '''회사를 못 찾은 질문은 공시를 max_disclosures개까지만 넣고 다음 순위 보도자료로 채움'''
    chunks = [chunk(1, 'disclosure', score=0.60), chunk(2, 'disclosure', score=0.59), chunk(3, 'disclosure', score=0.58),
              chunk(4, 'press', score=0.55)]
    assert [c.doc_id for c in rerank(chunks, set(), 0.3, fact=True, max_disclosures=2)] == [1, 2, 4]
    assert [c.doc_id for c in rerank(chunks, set(), 0.3, fact=True)] == [1, 2, 3, 4]


def test_korean_amounts():
    '''100만 이상 금액·주식 수만 단위 표기를 앞에 붙이고 원래 숫자는 괄호에 남김'''
    assert korean_amounts('혐의 발생 금액은 1,500,000,000원이다.') == '혐의 발생 금액은 15억 원(1,500,000,000원)이다.'
    assert korean_amounts('15,495,000,000원') == '154억 9,500만 원(15,495,000,000원)'
    assert korean_amounts('1234567890123원') == '1조 2,345억 6,789만 123 원(1234567890123원)'
    assert korean_amounts('1,500,000원') == '150만 원(1,500,000원)'
    assert korean_amounts('신주 15,000,000주를 발행') == '신주 1,500만 주(15,000,000주)를 발행'
    # 100만 미만, 이미 병기된 값, 원·주가 아닌 수치는 그대로
    for text in ('2,190원', '999,999주', '15억 원(1,500,000,000원)', '1,500,000명'):
        assert korean_amounts(text) == text


def press(n, title, day, score=0.5):
    return replace(chunk(n, 'press', score=score), title=title, published_at=day)


def test_rerank_caps_chunks_of_same_press_release():
    '''같은 날짜·같은 제목의 보도자료(기관별 중복 게시 포함)는 MAX_PRESS_CHUNKS_PER_DOC청크까지만 근거에 넣음'''
    day = date(2024, 6, 13)
    same = [press(1, "공매도 금지 조치를 '25.3.30일(일)까지 연장합니다", day, 0.60),
            press(2, '[보도참고] 공매도 금지 조치를 ’25.3.30일(일)까지 연장합니다.', day, 0.59),
            press(3, "공매도 금지 조치를 '25.3.30일(일)까지 연장합니다", day, 0.58)]
    assert press_key(same[0]) == press_key(same[1])
    other = press(4, '3월 31일부터 공매도를 전면 재개합니다', date(2025, 3, 21), 0.50)
    assert MAX_PRESS_CHUNKS_PER_DOC == 2 and [c.doc_id for c in rerank(same + [other], set(), 0.3)] == [1, 2, 4]


def test_topic_extras_adds_related_press_once_per_release():
    '''근거에 없는 같은 주제 보도자료만 문서당 1청크씩, 정해진 수까지 붙임'''
    base = [press(1, '공매도 금지 조치 연장', date(2024, 6, 13))]
    related = [press(2, '공매도 금지 조치 연장', date(2024, 6, 13)), press(3, '공매도 전면 금지', date(2023, 11, 6)),
               press(4, '공매도 전면 금지', date(2023, 11, 6)), press(5, '공매도 금지 종료', date(2025, 3, 21)),
               press(6, '공매도 금지 기타', date(2025, 4, 1))]
    assert [c.doc_id for c in topic_extras(base, related, limit=2)] == [1, 3, 5]
    assert title_words(('공매도 금지', '공매도', '기간', 'x')) == ('공매도', '금지', '기간')
    assert title_words(('공매도 재개일', '시행기간', '휴일')) == ('공매도', '재개', '시행', '휴일')  # 날짜·기간 접미어 제거, 남는 말이 1글자면 그대로


def test_question_without_company_adds_topic_press(client, use):
    '''회사 없는 질문은 사실·개념과 관계없이 제목이 같은 주제인 보도자료를 근거 뒤에 더함. 유사도 기준 미만은 제외'''
    route = {**ROUTE_CONCEPT, 'keywords': ['공매도 금지', '기간']}
    llm, retriever = use(FakeLLM(route, answer={'answer': '...', 'citations': [1]}),
                         FakeRetriever([chunk(1, 'press', score=0.60)],
                                       by_title=[press(8, '공매도 전면 금지', date(2023, 11, 6), 0.45), press(9, '공매도 금지 무관', date(2023, 1, 1), 0.1)]))
    ask(client, '공매도 금지 기간 알려줘')
    assert retriever.title_words == ('공매도', '금지', '기간')
    prompt = str(next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM)))
    assert '공매도 전면 금지' in prompt and '공매도 금지 무관' not in prompt
    assert retriever.followup_args is None  # '예정' 근거가 없으면 뒤 자료를 찾지 않음


def test_scheduled_followup_finds_due_date():
    '''제목에 예정일이 있으면 예정일과 본문 표기, 없으면 본문에 '예정'이 있는 보도자료의 발표일'''
    ats = press(1, '3월 4일 대체거래소(ATS) 출범 예정', date(2025, 2, 5))
    assert scheduled_followup([chunk(9), ats]) == (date(2025, 3, 4), ('3.4일', '3월 4일'))
    assert scheduled_followup([press(2, '1월 5일 시행 예정', date(2025, 12, 20))])[0] == date(2026, 1, 5)
    plan = replace(press(3, '공매도 제도개선', date(2024, 9, 27)), content='105%로 인하될 예정')
    later = replace(press(6, '소비자경보', date(2026, 5, 1)), content='출시 예정')
    assert scheduled_followup([later, plan]) == (date(2024, 9, 27), ())  # 가장 이른 '예정' 보도자료 기준
    assert scheduled_followup([press(4, '공매도 재개', date(2025, 3, 21)), chunk(5)]) is None


def test_scheduled_press_adds_later_confirmation(client, use):
    '''예정 보도자료가 근거면 그 뒤 실제 출범 보도자료 1건을 더함. 예정일 표기가 맞으면 유사도 기준 미만도 인정'''
    route = {**ROUTE_FACT, 'stock': None, 'keywords': ['대체거래소', '출범']}
    llm, retriever = use(FakeLLM(route, answer={'answer': '...', 'citations': [1]}),
                         FakeRetriever([press(1, '3월 4일 대체거래소 출범 예정', date(2025, 2, 5), 0.6)],
                                       by_followup=[press(8, '거래한도 규제 유예', date(2025, 9, 3), 0.2),
                                                    press(9, '다른 후속 자료', date(2025, 9, 4), 0.2)]))
    ask(client, '대체거래소는 언제 출범했어?')
    assert retriever.followup_args == (date(2025, 3, 4), ('3.4일', '3월 4일'))
    prompt = str(next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM)))
    assert '거래한도 규제 유예' in prompt and '다른 후속 자료' not in prompt


def test_keyword_anchor_adds_top_keyword_chunk_only_when_missing():
    '''키워드 검색 최상위 청크가 근거보다 핵심 단어를 많이 담을 때만 1건 추가 (이미 있는 문서 제외)'''
    noise = [replace(chunk(1, 'press'), content='개인투자자 유의 소비자경보'), replace(chunk(2, 'press'), content='레버리지 상품')]
    hit = replace(chunk(3, 'press'), content='개인투자자의 공매도 담보비율 105%')
    words = ('개인투자자', '공매도 담보비율')
    assert [c.doc_id for c in keyword_anchor(noise, [noise[0], hit, chunk(4)], words)] == [1, 2, 3]
    assert keyword_anchor([hit], [chunk(4)], words) == [hit]
    assert keyword_anchor(noise, [hit], ()) == noise
    # 단어 3개: 근거가 2개(개인투자자·공매도)를 담아도 3개를 담은 자료가 있으면 추가
    guide = replace(chunk(5, 'press'), content='개인투자자 공매도 가이드라인')
    three = ('개인투자자', '공매도', '담보비율')
    assert [c.doc_id for c in keyword_anchor([guide], [hit], three)] == [5, 3]
    assert keyword_anchor([hit], [guide], three) == [hit]


def answer_prompt(llm):
    return str(next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM)))


def test_company_question_adds_press_with_company_name(client, use):
    '''회사 공시가 근거 자리를 모두 채워도 회사명이 든 보도자료를 3청크까지 뒤에 더함 (유사도 기준 미만 제외)'''
    disclosures = [chunk(n, 'disclosure', score=0.80) for n in range(1, 8)]
    press = [replace(chunk(n, 'press', score=0.50 - n / 1000), title=f'보도 {n}', published_at=date(2026, 9, n - 10))
             for n in range(11, 15)]
    llm, retriever = use(FakeLLM(ROUTE_FACT, answer={'answer': '...', 'citations': [7]}),
                         FakeRetriever(disclosures, corp='00000001', by_press=press + [chunk(20, 'press', score=0.2)]))
    body = ask(client, '가나전자는 코스닥에서 언제부터 거래가 시작됐어?').json()
    assert retriever.press_args == (('가나전자',), frozenset())
    assert body['answer_type'] == 'answer' and [s['label'] for s in body['sources']] == ['보도자료']
    prompt = answer_prompt(llm)
    assert all(f'보도 {n}' in prompt for n in (11, 12, 13)) and '보도 14' not in prompt and '문서 20' not in prompt


def test_company_question_adds_disclosures_with_keywords(client, use):
    '''지정 전 예고 공시가 상위를 채워도 핵심 단어를 담은 그 회사 공시를 3청크까지 뒤에 더함 (이미 있는 청크와 유사도 기준 미만 제외)'''
    ranked = [chunk(n, 'disclosure', score=0.80) for n in range(1, 8)]
    by_corp = [ranked[0], chunk(20, 'disclosure', score=0.2)] + [chunk(n, 'disclosure', score=0.37) for n in range(11, 15)]
    llm, retriever = use(FakeLLM({**ROUTE_FACT, 'keywords': ['관리종목 지정일']}, answer={'answer': '...', 'citations': [7]}),
                         FakeRetriever(ranked, corp='00000001', by_corp=by_corp))
    assert ask(client, '가나전자는 왜 관리종목으로 지정됐어?').json()['answer_type'] == 'answer'
    assert retriever.corp_words == ('관리종목', '지정')
    prompt = answer_prompt(llm)
    assert all(f'문서 {n}' in prompt for n in (11, 12, 13)) and '문서 14' not in prompt and '문서 20' not in prompt


def test_company_keyword_search_skipped_with_date_or_without_company(client, use):
    '''날짜가 있으면 그날 문서를 따로 검색하고, 회사가 없으면 좁힐 회사가 없어 생략'''
    for corp, question in (('00000001', '가나전자가 2026년 8월 14일에 낸 공시 알려 줘'), (None, '가나전자는 왜 관리종목으로 지정됐어?')):
        _, retriever = use(FakeLLM({**ROUTE_FACT, 'keywords': ['관리종목']}, answer={'answer': '...', 'citations': [1]}),
                           FakeRetriever([chunk(1, 'press')], corp=corp))
        ask(client, question)
        assert retriever.corp_words is None


def filing(key, kind, day, corrected=False):
    return Filing(key, kind, date.fromisoformat(day), corrected)


def test_recent_filings_picks_latest_of_the_most_similar_kinds():
    '''유사도가 높은 공시와 같은 종류 중 최신 공시. 최신이 옛 결정의 정정이면 정정이 아닌 최신 공시도 넣음'''
    filings = [filing('1', '처분', '2025-01-02'), filing('2', '처분', '2025-04-30'), filing('3', '처분', '2026-03-23', True),
               filing('4', '취득', '2024-05-01'), filing('5', '취득', '2026-02-01'), filing('6', '감사', '2026-12-01')]
    found = [chunk(1, 'disclosure', score=0.6, key='1:table'), chunk(2, 'disclosure', score=0.5, key='4'),
             chunk(3, 'disclosure', score=0.4, key='6'), chunk(4, 'press', score=0.9)]
    assert recent_filings(filings, found, any_kind=False) == ['3', '2', '5']
    assert recent_filings(filings, found, any_kind=True) == ['6', '3', '5']
    assert recent_filings(filings, [], any_kind=False) == [] == recent_filings([], found, any_kind=True)


def test_asks_any_kind():
    '''종류를 정하지 않은 질문 판별. 핵심 단어에 질문에 없는 종류가 붙어도 질문 문장으로 판별'''
    names = ('가나전자',)
    assert asks_any_kind('가나전자가 최근 발표한 것 알려 줘', ('최근공시', '공시', '가나전자'), names)
    for question in ('가나전자 최근 공시 알려줘', '가나전자 최신 공시 내용이 뭐야?', '가나전자에서 요즘 낸 공시 있어?', '가나전자의 마지막 공시는 뭐였어?'):
        assert asks_any_kind(question, ('공시', '주요사항보고서'), names)
    for question in ('가나전자 최근 유상증자 공시 알려줘', '가나전자 최근 불성실공시 이유가 뭐야?', '가나전자가 최근 자사주 샀어?'):
        assert not asks_any_kind(question, ('공시', '자기주식'), names)


def test_cap_per_date():
    '''같은 날 공시가 많아도 접수일마다 정해진 수까지'''
    other = replace(chunk(9, 'disclosure'), published_at=date(2026, 1, 1))
    assert [c.doc_id for c in cap_per_date([chunk(n, 'disclosure') for n in range(1, 4)] + [other], limit=2)] == [1, 2, 9]


def test_recent_question_adds_latest_filing(client, use):
    '''최근 공시를 물으면 최신 공시를 근거에 더함. 최근을 묻지 않거나 날짜가 있으면 생략'''
    filed = [filing('1', '처분', '2025-01-02'), filing('2', '처분', '2026-04-30')]
    for question, keys in (('가나전자 최근 자기주식 처분 이유가 뭐야?', ['2']), ('가나전자 자기주식 처분 이유가 뭐야?', None),
                           ('가나전자가 2025년 1월 2일에 낸 최근 공시 알려 줘', None)):
        llm, retriever = use(FakeLLM({**ROUTE_FACT, 'keywords': ['자기주식 처분']}, answer={'answer': '...', 'citations': [1]}),
                             FakeRetriever([chunk(1, 'disclosure', key='1')], corp='00000001', filed=filed,
                                           recent=[chunk(40, 'disclosure', score=0.2)]))
        ask(client, question)
        assert retriever.recent_keys == keys and ('문서 40' in answer_prompt(llm)) == bool(keys)


def test_company_press_is_kept_after_glossary_merge(client, use):
    '''개념 질문은 사전 근거를 합치며 자르므로 회사 보도자료를 그 뒤에 붙임'''
    llm, _ = use(FakeLLM({**ROUTE_CONCEPT, 'stock': '가나전자'}, answer={'answer': '...', 'citations': [1]}),
                 FakeRetriever([chunk(n, 'disclosure', score=0.80) for n in range(1, 8)], corp='00000001',
                               glossary=[chunk(30, key='glossary:상장:a')], by_press=[chunk(9, 'press', score=0.50)]))
    ask(client, '가나전자 상장이 무슨 의미야?')
    assert '문서 9' in answer_prompt(llm)


def test_dated_question_without_company_prefers_press_of_that_day(client, use):
    '''회사 없는 질문은 그날 발표한 보도자료를 후보에 넣고, 제목이 같은 다른 날짜 자료보다 앞에 둠'''
    asked = replace(chunk(9, 'press', score=0.60), published_at=date(2025, 11, 5))
    second = replace(asked, doc_id=10, content='같은 자료의 다음 청크', score=0.45)  # 날짜 가중치를 더해도 순위에서 밀림
    others = [replace(chunk(n, 'press', score=0.65), published_at=date(2026, 1, n)) for n in range(1, 8)]
    llm, retriever = use(FakeLLM({**ROUTE_FACT, 'stock': None}, answer={'answer': '...', 'citations': [1]}),
                         FakeRetriever(others, by_press=[asked, second]))
    body = ask(client, '2025년 11월 5일 매도사이드카는 몇 시에 발동됐어?').json()
    assert retriever.press_args == ((), frozenset({date(2025, 11, 5)}))
    assert body['sources'][0]['published_at'] == '2025-11-05'
    assert '근거 내용 9' in answer_prompt(llm) and '같은 자료의 다음 청크' in answer_prompt(llm)


def test_press_search_skipped_without_name_and_date(client, use):
    '''종목코드로 물었거나 회사명·날짜가 없으면 보도자료를 따로 찾지 않음'''
    for route in ({**ROUTE_FACT, 'stock': '005930'}, {**ROUTE_FACT, 'stock': None}):
        _, retriever = use(FakeLLM(route, answer={'answer': '...', 'citations': [1]}), FakeRetriever([chunk(1, 'press')]))
        ask(client, '최근 공시 알려줘')
        assert retriever.press_args is None


def test_answer_prompt_includes_today(client, use, monkeypatch):
    '''답변 프롬프트에 오늘 날짜(KST)를 넣음. 예정일이 지난 근거를 '예정이다'로 옮기지 않게 하는 규칙의 기준'''
    from app.chat import service
    monkeypatch.setattr(service, 'today_kst', lambda: date(2026, 12, 14))
    llm, _ = use(FakeLLM({**ROUTE_FACT, 'stock': None}, answer={'answer': '...', 'citations': [1]}),
                 FakeRetriever([chunk(1, 'press', score=0.60)]))
    ask(client, 'KOSPI 200 정기변경은 언제 반영돼?')
    assert next(m for s, m in llm.calls if s.startswith(prompts.ANSWER_SYSTEM))[-1]['content'].startswith('[오늘]\n2026-12-14')
    assert '[오늘]' in prompts.ANSWER_SYSTEM


@pytest.mark.parametrize('rating, depth', [(None, '기초'), (1099.99, '기초'), (1100, '보통'), (1299.99, '보통'), (1300, '심화')])
def test_answer_depth_follows_user_rating(client, use, db_session, rating, depth):
    '''답변을 만드는 프롬프트에만 점수 구간의 설명 깊이 1개를 붙임 (점수가 없으면 1000점)'''
    user = user_id_of(client, db_session)
    if rating is not None:
        with db_session() as db:
            db.add(UserSkill(user_id=user, rating=rating))
            db.commit()

    def systems(route, chunks, question):
        llm, _ = use(FakeLLM(route, answer={'answer': '설명이다.', 'citations': [1]}, general={'answer': '설명이다.'},
                             web=('설명이다.', [])), FakeRetriever(chunks))
        ask(client, question)
        return llm

    general = systems(ROUTE_CONCEPT, [], '유상증자는 왜 해?')
    answer = systems(ROUTE_CONCEPT, [chunk(1)], '유상증자는 왜 해?')
    advice = systems(ROUTE_CONCEPT, [chunk(1)], '지금 사도 돼?')
    web = systems(ROUTE_FACT, [], '가나전자 최근 공시')
    client.post('/api/chat', json={'question': '가나전자 최근 공시', 'web_search': True})
    assert [x.kinds() for x in (general, answer, advice, web)] == [
        ['router', 'general'], ['router', 'answer'], ['router', 'advice'], ['router', 'web']]
    for llm in (general, answer, advice, web):
        router, prompt = (system for system, _ in llm.calls)
        assert '설명 깊이' not in router
        assert [d for d in ('기초', '보통', '심화') if f'설명 깊이: {d}' in prompt] == [depth]


def test_today_summary_question():
    for q in ('오늘 배운 내용 요약해 줘', '오늘 뭐 배웠어?', '오늘 배운 단어들 정리해줘', '내가 오늘 공부한 거 알려줘', '오늘 레슨 복습하자',
              '오늘 레슨에서 배운 내용 요약해 줘', '오늘 배운 거 뭐야?'):
        assert is_today_summary(q), q
    # 특정 단어, 앱 사용법, 다른 날, 매매 권유, 뉴스 질문은 원래 흐름으로 처리
    for q in ('오늘 배운 PER이 뭐야?', '오늘 레슨 어디서 해?', '어제 배운 내용 요약해 줘', '오늘 배운 내용 정리하고 가나전자 사도 돼?',
              '오늘 뉴스 요약해 줘', '오늘 나온 공시 알려줘'):
        assert not is_today_summary(q), q


def test_today_summary_uses_only_finished_lessons_of_today(client, db_session, use, user, monkeypatch):  # noqa: F811
    today, question = date(2026, 12, 9), '오늘 배운 내용 요약해 줘'
    monkeypatch.setattr('app.chat.service.today_kst', lambda: today)
    llm, retriever = use(FakeLLM(ROUTE_CONCEPT, answer={'answer': '주식과 지수를 배웠다.'}), FakeRetriever([chunk(1)]))
    body = ask(client, question).json()
    assert body['answer'] == apply_nyang(prompts.TODAY_EMPTY_MESSAGE) and body['sources'] == [] and llm.calls == []

    with db_session() as db:
        first = start(db, user, day=date(2026, 12, 8))
        finish(db, user, first, date(2026, 12, 8))  # 어제 마친 레슨은 넣지 않음
        second = start(db, user, day=today)
        finish(db, user, second, today)
    body = ask(client, question).json()
    assert body['answer_type'] == 'answer' and body['answer'] == '주식과 지수를 배웠다냥.'
    assert [s['url'] for s in body['sources']] == [f'/lesson/{second.lesson_id}?mode=review&round=1']
    assert llm.kinds() == ['today'] and retriever.searched == []
    sent = llm.calls[0][1][0]['content']
    assert all(f'- {w.term}: {w.explanation}' in sent for w in second.words) and '코스피' not in sent

    for broken in (FakeLLM(ROUTE_CONCEPT, fail=True), FakeLLM(ROUTE_CONCEPT)):  # 호출 실패, 빈 답변
        use(broken, retriever)
        response = ask(client, question)
        assert response.status_code == 200 and f'- {second.words[0].term}: {second.words[0].explanation}' in response.json()['answer']
