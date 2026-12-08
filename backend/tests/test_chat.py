'''RAG 챗봇 API 테스트: 실제 OpenAI·pgvector 대신 가짜 LLM과 가짜 검색 사용

- 가짜 LLM은 시스템 프롬프트 종류(분류 / 답변 / 매매 권유 / 일반 설명)별로 정해 둔 응답을 돌려주고 받은 메시지를 기록
'''

from datetime import date

import pytest

from app.chat import prompts, state
from app.chat.llm import LLMUnavailable, get_llm
from app.chat.persona import apply_nyang
from app.chat.retrieval import Chunk, get_retriever_factory, rerank, source_cards, valid_citations
from app.config import get_settings
from tests.conftest import user_id_of


def chunk(n, source_type='lesson', score=0.8, chapter=1, key=None):
    return Chunk(doc_id=n, source_type=source_type, source_key=key or f'{source_type}:{n}', content=f'근거 내용 {n}',
                 title=f'문서 {n}', url=f'https://example.org/{n}', published_at=date(2026, 11, 1),
                 publisher='기관', chapter_no=chapter if source_type == 'lesson' else None, score=score)


class FakeLLM:
    def __init__(self, route, answer=None, general=None, fail=False):
        self.route, self.answer, self.general, self.fail = route, answer, general, fail
        self.calls = []

    def complete_json(self, system, messages, max_tokens):
        if self.fail:
            raise LLMUnavailable('test')
        self.calls.append((system, messages))
        if system == prompts.ROUTER_SYSTEM:
            return self.route
        if system == prompts.GENERAL_SYSTEM:
            return self.general or {'answer': ''}
        return self.answer or {'answer': '', 'citations': []}

    def embed(self, texts):
        return [[0.1] * 3 for _ in texts]

    def kinds(self):
        names = {prompts.ROUTER_SYSTEM: 'router', prompts.ANSWER_SYSTEM: 'answer', prompts.ADVICE_SYSTEM: 'advice',
                 prompts.GENERAL_SYSTEM: 'general'}
        return [names[s] for s, _ in self.calls]


class FakeRetriever:
    def __init__(self, chunks, corp=None):
        self.chunks, self.corp, self.searched = chunks, corp, []

    def find_corp(self, stock):
        return self.corp

    def completed_chapters(self, user_id):
        return set()

    def search(self, vector, corp_code, limit):
        self.searched.append(corp_code)
        return self.chunks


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
    chunks = [chunk(1), chunk(2, 'disclosure'), chunk(3, 'press')]
    use(FakeLLM(ROUTE_CONCEPT, answer={'answer': '유상증자는 ... [1][2]', 'citations': [1, 2, 2, 9]}), FakeRetriever(chunks))
    body = ask(client, '유상증자가 뭐야?').json()
    assert body['answer_type'] == 'answer'
    assert [(s['n'], s['label']) for s in body['sources']] == [(1, '학습 자료'), (2, '공시')]  # 없는 번호 9, 중복 2 제거


def test_fact_question_needs_official_source(client, use):
    '''사실 질문은 학습 자료만 인용하면 근거 부족으로 거절 (F-15)'''
    use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}), FakeRetriever([chunk(1, 'lesson')], corp='00000001'))
    body = ask(client, '가나전자가 최근 낸 공시 알려줘').json()
    assert body['answer_type'] == 'no_evidence' and body['answer'] == apply_nyang(prompts.NO_EVIDENCE_MESSAGE)


def test_fact_question_filters_by_company(client, use):
    _, retriever = use(FakeLLM(ROUTE_FACT, answer={'answer': '...[1]', 'citations': [1]}),
                       FakeRetriever([chunk(1, 'disclosure')], corp='00000001'))
    body = ask(client, '가나전자가 최근 낸 공시 알려줘').json()
    assert body['answer_type'] == 'answer' and retriever.searched == ['00000001']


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
    llm, _ = use(FakeLLM(route, answer={'answer': '참고 내용 [1]', 'citations': [1]}), FakeRetriever([chunk(1, 'disclosure')]))
    body = ask(client, '가나전자 지금 사도 돼?').json()
    assert body['answer_type'] == 'advice' and body['answer'].startswith(apply_nyang(prompts.ADVICE_NOTICE))
    assert llm.kinds() == ['router', 'advice']


def test_advice_without_evidence_only_refuses(client, use):
    use(FakeLLM({**ROUTE_FACT, 'advice': True}), FakeRetriever([]))
    body = ask(client, '가나전자 팔까?').json()
    assert body['answer_type'] == 'advice' and body['answer'] == apply_nyang(prompts.ADVICE_REFUSAL) and body['sources'] == []


def test_quiz_lock_blocks_chat_and_unlocks(client, use, db_session):
    llm, _ = use(FakeLLM(ROUTE_CONCEPT, general={'answer': '설명'}), FakeRetriever([]))
    uid = user_id_of(client, db_session)
    with db_session() as db:
        state.lock_for_quiz(db, uid)
    response = ask(client, '상한가가 뭐야?')
    assert response.status_code == 409 and response.json()['error']['code'] == 'QUIZ_IN_PROGRESS'
    assert llm.calls == []  # 잠금 중에는 LLM 호출·요청 수 차감 없음
    with db_session() as db:
        state.unlock_quiz(db, uid)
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


def test_question_length_limit(client, use):
    use(FakeLLM(ROUTE_CONCEPT), FakeRetriever([]))
    assert ask(client, '가' * 501).status_code == 422


def test_rerank_threshold_and_completed_chapter_boost():
    chunks = [chunk(1, score=0.50, chapter=2), chunk(2, score=0.49, chapter=1), chunk(3, score=0.2)]
    assert [c.doc_id for c in rerank(chunks, completed={1}, min_score=0.3)] == [2, 1]


def test_citation_and_card_helpers():
    assert valid_citations([1, '2', True, 3, 1, 0], 3) == [1, 3]
    chunks = [chunk(1, 'disclosure', key='A'), chunk(2, 'disclosure', key='A')]
    assert len(source_cards(chunks, [1, 2])) == 1  # 같은 공시의 청크 2개는 카드 1장


def test_missing_openai_settings_returns_503(client, monkeypatch):
    '''가짜 LLM 없이 키·모델이 비어 있으면 OpenAI를 부르지 않고 503'''
    monkeypatch.setenv('OPENAI_API_KEY', '')
    get_settings.cache_clear()
    try:
        response = ask(client, '유상증자가 뭐야?')
        assert response.status_code == 503 and response.json()['error']['code'] == 'LLM_UNAVAILABLE'
    finally:
        get_settings.cache_clear()
