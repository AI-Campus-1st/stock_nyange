'''냥이 말투 보정(apply_nyang) 테스트'''

from app.chat import prompts
from app.chat.persona import apply_nyang


def test_every_second_and_last_sentence():
    text = '첫째 문장이에요. 둘째 문장이에요. 셋째 문장이에요. 넷째 문장이에요. 다섯째 문장이에요.'
    assert apply_nyang(text) == '첫째 문장이에요. 둘째 문장이에요냥. 셋째 문장이에요. 넷째 문장이에요냥. 다섯째 문장이에요냥.'


def test_single_sentence_gets_nyang():
    assert apply_nyang('설명이에요') == '설명이에요냥'


def test_nyang_goes_before_citation():
    text = '새 주식을 발행하는 방법이에요 [1]. 지분이 줄어들 수 있어요 [1][2].'
    assert apply_nyang(text) == '새 주식을 발행하는 방법이에요 [1]. 지분이 줄어들 수 있어요냥 [1][2].'


def test_question_mark_and_newline_are_sentence_ends():
    text = '궁금한 게 있나요?\n- 학습 탭: 레슨을 해요\n- 단어장 탭: 단어를 봐요'
    assert apply_nyang(text) == '궁금한 게 있나요?\n- 학습 탭: 레슨을 해요냥\n- 단어장 탭: 단어를 봐요냥'


def test_decimal_and_mid_sentence_yo_are_not_sentence_ends():
    '''숫자 속 마침표, 문장 중간의 '요'는 문장 끝이 아님'''
    text = '요즘 금리는 3.5%예요. 요약하면 이자가 늘어요.'
    assert apply_nyang(text) == '요즘 금리는 3.5%예요. 요약하면 이자가 늘어요냥.'


def test_nouns_ending_in_yo_are_finished():
    '''~요 명사로 끝난 문장은 어미를 붙여 끝맺은 뒤 문장으로 셈'''
    text = '분산 투자가 중요. 공시 확인이 필요. 시간이 소요. 매수 강요. 오늘의 개요.'
    assert apply_nyang(text) == '분산 투자가 중요해요. 공시 확인이 필요해요냥. 시간이 소요돼요. 매수 강요예요냥. 오늘의 개요예요냥.'


def test_noun_inside_sentence_is_unchanged():
    assert apply_nyang('필요한 자료와 주요 공시를 봐요.') == '필요한 자료와 주요 공시를 봐요냥.'


def test_formal_endings_count_as_sentences():
    '''~습니다, ~다로 끝난 문장도 문장으로 세고 차례가 되면 냥'''
    text = '확인된 내용입니다. 공시에 나와 있다. 끝이에요.'
    assert apply_nyang(text) == '확인된 내용입니다. 공시에 나와 있다냥. 끝이에요냥.'
    assert apply_nyang('확인된 내용입니다.') == '확인된 내용입니다냥.'


def test_model_nyang_is_normalized():
    '''모델이 직접 붙인 '냥'은 지우고 위치 규칙대로 다시 붙임. '냥이' 같은 단어는 유지'''
    text = '냥이가 알려 드릴게요냥. 첫 문장입니다냥. 끝이에요냥.'
    assert apply_nyang(text) == '냥이가 알려 드릴게요. 첫 문장입니다냥. 끝이에요냥.'


def test_idempotent():
    for text in [prompts.APP_HELP_MESSAGE, '공시 확인이 필요. 확인된 내용입니다.']:
        once = apply_nyang(text)
        assert apply_nyang(once) == once


def test_fixed_messages_all_end_with_nyang():
    for message in [prompts.OFF_TOPIC_MESSAGE, prompts.NO_EVIDENCE_MESSAGE, prompts.ADVICE_REFUSAL, prompts.APP_HELP_MESSAGE]:
        assert apply_nyang(message).rstrip('.').endswith('요냥')
