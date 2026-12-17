'''냥이 말투 보정(apply_nyang) 테스트'''

from app.chat import prompts
from app.chat.persona import apply_nyang


def test_every_sentence_gets_nyang():
    text = '첫째 문장이다. 둘째 문장이다. 같이 알아보자.'
    assert apply_nyang(text) == '첫째 문장이다냥. 둘째 문장이다냥. 같이 알아보자냥.'


def test_sentence_without_period_and_exclamation():
    assert apply_nyang('설명이다') == '설명이다냥'
    assert apply_nyang('잘했다!') == '잘했다냥!'


def test_question_ending_becomes_nyang():
    assert apply_nyang('궁금한 게 있니?') == '궁금한 게 있냥?'
    assert apply_nyang('이게 뭐야?') == '이게 뭐냥?'
    assert apply_nyang('왜?') == '왜냥?'


def test_citations_are_removed():
    text = '새 주식을 발행하는 방법이다 [1]. 지분이 줄어들 수 있다 [1][2].'
    assert apply_nyang(text) == '새 주식을 발행하는 방법이다냥. 지분이 줄어들 수 있다냥.'


def test_list_and_table_lines_are_unchanged():
    text = '정리하면 이렇다.\n- 학습 탭: 레슨을 한다\n1. 첫째 단계다\n| 용어 | 뜻이다 |'
    assert apply_nyang(text) == '정리하면 이렇다냥.\n- 학습 탭: 레슨을 한다\n1. 첫째 단계다\n| 용어 | 뜻이다 |'


def test_numbers_terms_and_quotes_are_unchanged():
    '''숫자·영문·따옴표로 끝난 문장, 문장 중간의 '다', '~자' 명사는 그대로'''
    text = '상한가 기준은 30%. 지표 이름은 PER. 공시 제목은 "유상증자 결정". 다음 단계는 유상증자. 금리가 3.5%다.'
    assert apply_nyang(text) == '상한가 기준은 30%. 지표 이름은 PER. 공시 제목은 "유상증자 결정". 다음 단계는 유상증자. 금리가 3.5%다냥.'


def test_idempotent():
    for text in [prompts.APP_HELP_MESSAGE, prompts.NO_EVIDENCE_MESSAGE, '궁금한 게 있니?']:
        once = apply_nyang(text)
        assert apply_nyang(once) == once


def test_fixed_messages_end_with_nyang():
    for message in [prompts.OFF_TOPIC_MESSAGE, prompts.NO_EVIDENCE_MESSAGE, prompts.ADVICE_REFUSAL, prompts.APP_HELP_MESSAGE,
                    prompts.WEB_NOTICE]:
        assert apply_nyang(message).rstrip('.?').endswith('냥')
    assert apply_nyang(prompts.NO_EVIDENCE_MESSAGE) == '이 앱에서는 정확한 정보를 찾아볼 수 없다냥. 대신 일반적인 정보를 찾아볼까냥?'


def test_leading_self_intro_is_removed():
    assert apply_nyang('냥이야. 공시불이행 때문이다.') == '공시불이행 때문이다냥.'
    assert apply_nyang('냥이가 쉽게 정리하면, 사채를 사들일 권리를 정했다.') == '사채를 사들일 권리를 정했다냥.'
    assert apply_nyang('냥이는 주식 질문만 답할 수 있다.') == '냥이는 주식 질문만 답할 수 있다냥.'  # 고정 문구는 유지
