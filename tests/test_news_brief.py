'''오늘의 뉴스 카드·오늘의 문제 생성 테스트 (네트워크·DB 없음, LLM은 가짜 클라이언트)'''
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
sys.path.insert(0, str(ROOT / 'pipeline' / 'process'))
spec = importlib.util.spec_from_file_location('news_brief', ROOT / 'pipeline' / 'llm' / 'news_brief.py')
news = importlib.util.module_from_spec(spec)
spec.loader.exec_module(news)

CARD = {'headline': '코스피가 반도체 강세로 2% 올랐어요',
        'summary': ['외국인이 반도체 대형주를 순매수했어요.', '기준금리 동결 소식도 있었어요.'],
        'body': '전 거래일 코스피는 반도체 대형주 강세로 2% 올랐어요. 한국은행은 기준금리를 동결했어요.',
        'sources': [{'title': '증시 마감', 'url': 'https://news.example.com/1', 'publisher': '예시일보',
                     'published_at': '2026-12-21'}]}
TERMS = [
    {'term': '코스피', 'category': '주식·시장', 'subcategory': '지수·시장', 'max_level': '하수', 'difficulty': '하',
     'explanation': '유가증권시장 전체 주가 흐름을 나타내는 지수'},
    {'term': '금리', 'category': '금융·경제', 'subcategory': '금리·물가', 'max_level': '하수', 'difficulty': '하',
     'explanation': '빌린 돈에 붙는 이자의 비율'},
    {'term': '기준금리', 'category': '금융·경제', 'subcategory': '금리·물가', 'max_level': '중수', 'difficulty': '중',
     'explanation': '중앙은행이 정하는 정책 금리'},
    {'term': '순매수', 'category': '주식·시장', 'subcategory': '매매·거래제도', 'max_level': '하수', 'difficulty': None,
     'explanation': '산 양이 판 양보다 많은 것'},
    {'term': '배당', 'category': '기업·공시', 'subcategory': '주주환원', 'max_level': '중수', 'difficulty': '하',
     'explanation': '회사가 이익을 주주에게 나눠 주는 것'},
]
GLOSSARY = {(t['term'], t['category']): {'subcategory': t['subcategory'], 'max_level': t['max_level'], 'quiz_target': True}
            for t in TERMS}


def checked_card():
    return news.check_card(json.loads(json.dumps(CARD)))


def test_check_card_joins_summary_lines():
    card = checked_card()
    assert card['summary'].splitlines() == CARD['summary']
    assert card['sources'][0]['url'] == 'https://news.example.com/1'


@pytest.mark.parametrize('change', [
    {'headline': '가' * 61},  # 60자 초과
    {'headline': '첫 줄\n둘째 줄'},  # 2줄
    {'summary': ['1', '2', '3', '4']},  # 요약 4줄
    {'summary': []},  # 요약 없음
    {'body': ' '},  # 심화 내용 없음
    {'sources': [{'title': '링크 없음', 'url': 'news.example.com'}]},  # http(s) 아님
    {'body': '반도체주를 지금 담으세요.'},  # 권유
    {'body': '코스피는 내일도 상승할 것으로 보여요.'},  # 미래 단정
])
def test_check_card_rejects_rule_violations(change):
    with pytest.raises(ValueError):
        news.check_card({**CARD, **change})


def test_check_card_allows_fact_words_like_net_buying():
    assert news.check_card({**CARD, 'body': '외국인 순매수와 기관 매도세가 이어졌어요.'})


def test_check_card_strips_inline_citations():
    body = ('코스피는 소폭 내렸어요. ([news2day.co.kr](https://www.news2day.co.kr/article/1)) '
            '나스닥은 올랐어요. [yna.co.kr](https://www.yna.co.kr/view/2)')
    card = news.check_card({**CARD, 'body': body, 'summary': ['요약이에요. ([a.kr](https://a.kr/1))']})
    assert card['body'] == '코스피는 소폭 내렸어요. 나스닥은 올랐어요.'
    assert card['summary'] == '요약이에요.'


def test_parse_json_ignores_wrapping_text():
    assert news.parse_json('결과예요\n```json\n{"a": 1}\n```') == {'a': 1}
    with pytest.raises(ValueError):
        news.parse_json('JSON 없음')


def test_pick_terms_two_low_one_middle_by_difficulty():
    plans = news.pick_terms(checked_card(), TERMS)
    assert [(p['term'], p['level'], p['qtype']) for p in plans] == [
        ('코스피', '하수', 'meaning'), ('금리', '하수', 'blank'), ('기준금리', '중수', 'result')]


def test_pick_terms_three_low_without_middle_term():
    card = {**checked_card(), 'body': '코스피가 올랐어요. 외국인 순매수가 이어졌어요. 금리도 봤어요.'}
    card['summary'] = '요약'
    plans = news.pick_terms(card, [t for t in TERMS if t['term'] != '기준금리'])
    assert [(p['term'], p['level']) for p in plans] == [('코스피', '하수'), ('금리', '하수'), ('순매수', '하수')]
    assert [p['qtype'] for p in plans] == ['meaning', 'blank', 'meaning']


def test_pick_terms_none_found():
    card = {'headline': '조용한 하루', 'summary': '소식이 적었어요', 'body': '특별한 소식이 없었어요.'}
    assert news.pick_terms(card, TERMS) == []


GOOD_DRAFTS = {
    1: {'sentence': '반도체 대형주가 오르면서 코스피가 2% 넘게 상승했다.', 'underline': '코스피',
        'choices': ['유가증권시장 전체 주가 흐름을 나타내는 지수', '코스닥시장 주가 흐름을 나타내는 지수',
                    '미국 기술주 중심 지수', '두 나라 돈의 교환 비율'], 'answer': 1,
        'explanation': '코스피는 유가증권시장 전체 주가 흐름을 나타내는 지수\n2번은 코스닥에 대한 설명\n3번은 나스닥에 대한 설명\n4번은 환율에 대한 설명',
        'choice_notes': {'2': {'term': '코스닥', 'note': '코스닥시장 지수'}, '3': {'term': '나스닥', 'note': '미국 지수'},
                         '4': {'term': '환율', 'note': '교환 비율'}}},
    2: {'sentence': '한국은행 결정으로 시중 (   )가 함께 움직였다.',
        'choices': ['환율', '금리', '주가', '물가'], 'answer': 2,
        'explanation': '빌린 돈에 붙는 이자의 비율인 금리가 정답\n1번 환율은 돈의 교환 비율\n3번 주가는 주식 가격\n4번 물가는 상품 가격 수준',
        'choice_notes': {'1': {'term': '환율', 'note': '교환 비율'}, '3': {'term': '주가', 'note': '주식 가격'},
                         '4': {'term': '물가', 'note': '가격 수준'}}},
    3: {'sentence': '한국은행이 기준금리를 연 3.0%로 동결했다.', 'prompt': '이 결정이 뜻하는 것은?',
        'choices': ['정책 금리가 이전과 같게 유지됨', '정책 금리가 0.25%p 내려감', '예금 이자가 두 배가 됨', '주식 거래가 멈춤'],
        'answer': 1,
        'explanation': '동결은 정책 금리를 그대로 둔다는 뜻\n2번은 인하에 대한 설명\n3번은 오개념\n4번은 거래 정지에 대한 설명',
        'choice_notes': {'2': {'term': '금리 인하', 'note': '금리를 내림'}, '3': {'term': '예금 이자', 'note': '예금에 붙는 이자'},
                         '4': {'term': '거래정지', 'note': '거래를 멈춤'}}},
}


class FakeChat:
    '''chat.completions.create 응답을 차례로 돌려주는 가짜 클라이언트'''

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(json.loads(kwargs['messages'][1]['content']))
        questions = [{'plan': n, **d} for n, d in self.replies.pop(0).items()]
        message = SimpleNamespace(content=json.dumps({'questions': questions}, ensure_ascii=False))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_write_questions_passes_word_rules():
    card = checked_card()
    plans = news.pick_terms(card, TERMS)
    done = news.write_questions(FakeChat([GOOD_DRAFTS]), 'gpt-test-model', card, plans, GLOSSARY)
    assert [(q['term'], q['level'], q['qtype']) for q, _ in done] == [
        ('코스피', '하수', 'meaning'), ('금리', '하수', 'blank'), ('기준금리', '중수', 'result')]
    assert done[0][0]['chapter'] == 1 and done[2][0]['chapter'] == 2
    assert 'prompt' not in done[0][0] and done[2][0]['prompt'] == '이 결정이 뜻하는 것은?'


def test_write_questions_retries_only_failed_question_once():
    card = checked_card()
    plans = news.pick_terms(card, TERMS)
    bad = {**GOOD_DRAFTS, 2: {**GOOD_DRAFTS[2], 'sentence': '시중 금리가 움직였다.'}}  # 빈 칸 없음
    client = FakeChat([bad, {1: GOOD_DRAFTS[2]}])
    done = news.write_questions(client, 'gpt-test-model', card, plans, GLOSSARY)
    assert [q['term'] for q, _ in done] == ['코스피', '금리', '기준금리']  # 다시 쓴 문항도 원래 순서
    assert [p['term'] for p in client.calls[1]['plans']] == ['금리']
    assert client.calls[1]['previous_errors']


def test_write_questions_drops_question_failing_twice():
    card = checked_card()
    plans = news.pick_terms(card, TERMS)
    bad = {**GOOD_DRAFTS, 3: {**GOOD_DRAFTS[3], 'prompt': '이 결정이 뜻하는 것'}}  # 물음표 없음
    done = news.write_questions(FakeChat([bad, {1: bad[3]}]), 'gpt-test-model', card, plans, GLOSSARY)
    assert [q['term'] for q, _ in done] == ['코스피', '금리']


def test_news_key_and_source_checked():
    card = checked_card()
    plan = news.pick_terms(card, TERMS)[0]
    q = news.build_question(GOOD_DRAFTS[1], plan, 'gpt-test-model', 'brief:7')
    assert news.word_questions.check_one({**q, 'question_key': 'N20261221-7-1'}, GLOSSARY, purpose='news')[0] == []
    errors = news.word_questions.check_one({**q, 'question_key': 'W1-코스피-1'}, GLOSSARY, purpose='news')[0]
    assert any('question_key' in e for e in errors)
    errors = news.word_questions.check_one({**q, 'source': {'type': 'example'}}, GLOSSARY, purpose='news')[0]
    assert any('news_brief' in e for e in errors)


class FakeResponses:
    def __init__(self, texts):
        self.texts = list(texts)
        self.responses = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        assert kwargs['tools'] == [{'type': 'web_search'}]
        annotation = SimpleNamespace(type='url_citation', url='https://news.example.com/2', title='인용 기사')
        output = [SimpleNamespace(content=[SimpleNamespace(annotations=[annotation])])]
        return SimpleNamespace(output_text=self.texts.pop(0), output=output)


def test_write_card_retries_once_then_fills_sources_from_citations():
    bad = json.dumps({**CARD, 'headline': '가' * 70}, ensure_ascii=False)
    good = json.dumps({**CARD, 'sources': []}, ensure_ascii=False)
    card = news.write_card(FakeResponses([bad, good]), 'gpt-test-model', date(2026, 12, 21), '반도체')
    assert card['sources'] == [{'title': '인용 기사', 'url': 'https://news.example.com/2', 'publisher': None,
                                'published_at': None}]


def test_write_card_fails_after_two_bad_answers():
    bad = json.dumps({**CARD, 'body': '지금 사세요'}, ensure_ascii=False)
    with pytest.raises(ValueError):
        news.write_card(FakeResponses([bad, bad]), 'gpt-test-model', date(2026, 12, 21))


def test_card_prompt_lists_quiz_terms_without_forcing():
    terms = [{'term': '코스피'}, {'term': '금리'}, {'term': '코스피'}, {'term': '가'}]
    prompt = news.card_prompt(date(2026, 12, 21), '반도체', terms)
    assert prompt.endswith('금리, 코스피')  # 중복 제거·이름 순, 한 글자 용어 제외
    assert f'최대 {news.VOCAB_MAX_USE}개' in prompt and '하나도 안 써도' in prompt
    assert '용어 목록' not in news.card_prompt(date(2026, 12, 21), '반도체')  # 용어가 없으면 안내도 없음


def test_write_card_sends_term_list():
    sent = []
    client = FakeResponses([json.dumps(CARD, ensure_ascii=False)])
    original = client.create
    client.responses = SimpleNamespace(create=lambda **kw: (sent.append(kw['input']), original(**kw))[1])
    news.write_card(client, 'gpt-test-model', date(2026, 12, 21), None, [{'term': '기준금리'}])
    assert sent[0].endswith('기준금리')


def test_card_prompt_mentions_sector_and_date():
    assert '반도체' in news.card_prompt(date(2026, 12, 21), '반도체')
    assert '2026-12-21' in news.card_prompt(date(2026, 12, 21))
