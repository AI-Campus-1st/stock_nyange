'''단어 문항 자동 검사 테스트 (DB 없이 검사 함수만 확인)'''
import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('word_questions', ROOT / 'pipeline' / 'process' / 'word_questions.py')
wq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wq)

GLOSSARY = {('상장', '주식·시장'): {'subcategory': '지수·시장', 'max_level': '중수'},
            ('지수', '주식·시장'): {'subcategory': '지수·시장', 'max_level': '하수'}}

BASE = {
    'question_key': 'W1-상장-1', 'chapter': 1, 'category': '주식·시장', 'subcategory': '지수·시장', 'term': '상장',
    'level': '하수', 'stage': '인식', 'qtype': 'meaning',
    'sentence': '상장 준비를 접는 기업이 늘었다.', 'underline': '상장',
    'source': {'type': 'news', 'example_id': 7, 'key': 'n1', 'url': 'https://example.com/n1', 'title': '기사',
               'publisher': '언론사', 'published_at': '2026-11-27'},
    'choices': ['새 주식을 발행해 파는 것', '공모주를 사겠다고 신청하는 것', '거래소 거래를 일시 중단하는 것', '주식을 거래소에서 사고팔게 등록하는 것'],
    'answer': 4,
    'explanation': '상장은 주식을 거래소에서 거래하게 등록하는 것\n1번은 유상증자\n2번은 청약\n3번은 거래정지',
    'choice_notes': {'1': {'term': '유상증자', 'note': 'n'}, '2': {'term': '청약', 'note': 'n'}, '3': {'term': '거래정지', 'note': 'n'}},
    'generator': 'claude-opus-5-5', 'reviewed': False, 'reviewed_by': None, 'reviewed_at': None,
}


MIDDLE = {'level': '중수', 'stage': '이해', 'qtype': 'result', 'prompt': '상장되면 생기는 변화는?'}


def errors_of(drop=(), **changes):
    '''BASE 문항에서 drop의 필드를 빼고 changes를 덮어쓴 문항의 오류 목록'''
    q = copy.deepcopy(BASE)
    for key in drop:
        q.pop(key, None)
    q.update(changes)
    return wq.check_one(q, GLOSSARY)[0]


def test_valid_question_passes():
    assert wq.check_one(copy.deepcopy(BASE), GLOSSARY) == ([], [])


@pytest.mark.parametrize('changes, message', [
    ({'question_key': '상장-1'}, 'question_key 형식'),
    ({'question_key': 'W2-상장-1'}, '챕터·용어'),
    ({'chapter': 2, 'question_key': 'W2-상장-1'}, '분류는'),
    ({'choices': ['a', 'b', 'c']}, '선택지는'),
    ({'answer': 5}, '정답은 1~4'),
    ({'choices': ['a', 'a', 'b', 'c']}, '중복 선택지'),
    ({'prompt': "다음 문장에서 '상장'은 무엇을 뜻하나?"}, '질문문(prompt) 없이'),
    ({'underline': '준비'}, '밑줄 대상에 연결 용어'),
    ({'underline': '상장사'}, '밑줄 대상이 지문에 없음'),
    ({'sentence': '상장 준비와 상장 심사가 늘었다.'}, 'underline_occurrence'),
    ({'sentence': '상장 준비가 늘었다.', 'underline_occurrence': 2}, '밑줄 대상이 지문에 없음'),
    ({'subcategory': '매매·거래제도'}, '하위 분류'),
    ({'stage': '이해'}, '단계는 인식'),
    ({'qtype': 'result'}, '유형은'),
    ({'level': '고수'}, '하수 / 중수'),
    ({'sentence': '주식을 거래소에서 사고팔게 등록하는 것이 상장이다.'}, '정답 선택지가 지문'),
    ({'sentence': '기업 공개가 늘었다.'}, '용어가 없음'),
    ({'source': {'type': 'example', 'url': 'https://example.com'}}, '예문은 출처 링크'),
    ({'source': {'type': 'news', 'key': 'n1', 'example_id': 7}}, '출처 url'),
    ({'source': {'type': 'press', 'key': 'krx:1', 'url': 'u', 'title': 't', 'published_at': 'd', 'example_id': 7}}, '한국거래소'),
    ({'source': {'type': 'news', 'key': 'n1', 'url': 'u', 'title': 't', 'published_at': 'd'}}, 'example_id'),
    ({'source': {'type': 'news', 'key': 'n1', 'url': 'u', 'title': 't', 'published_at': 'd', 'example_id': '7'}}, 'example_id'),
    ({'choice_notes': {'1': {}, '2': {}}}, 'choice_notes'),
    ({'explanation': '상장의 뜻은 등록이다.\n1번 2번 3번'}, '~다'),
    ({'explanation': '상장은 등록\n4번은 정답 설명\n1번 2번 3번'}, '정답 번호'),
    ({'explanation': '상장은 등록 \U0001F600\n1번 2번 3번'}, '이모지'),
])
def test_errors_detected(changes, message):
    assert any(message in e for e in errors_of(**changes)), errors_of(**changes)


def test_non_quiz_target_term_rejected():
    glossary = copy.deepcopy(GLOSSARY)
    glossary[('상장', '주식·시장')]['quiz_target'] = False
    assert any('출제 대상' in e for e in wq.check_one(copy.deepcopy(BASE), glossary)[0])


def test_blank_rules():
    blank = dict(qtype='blank', choices=['공시', '상장', '배당', '등기'], answer=2,
                 choice_notes={'1': {}, '3': {}, '4': {}}, explanation='상장 설명\n1번 공시\n3번 배당\n4번 등기')
    ok = '주식이 (   )되어 있지 않음.'
    assert errors_of(drop=['underline'], sentence=ok, **blank) == []
    assert any('빈 칸' in e for e in errors_of(drop=['underline'], sentence='주식이 상장되어 있지 않음.', **blank))
    assert any('정답 용어가 남아' in e for e in errors_of(drop=['underline'], sentence='상장 주식이 (   )되어 있지 않음.', **blank))
    wrong_answer = dict(blank, choices=['공시', '배당', '상장', '등기'])
    assert any('연결 용어' in e for e in errors_of(drop=['underline'], sentence=ok, **wrong_answer))
    assert any('밑줄은 뜻 맞추기' in e for e in errors_of(sentence=ok, **blank))


def test_middle_level_rules():
    assert errors_of(drop=['underline'], **MIDDLE) == []
    assert any('최고 수준' in e for e in errors_of(drop=['underline'], term='지수', question_key='W1-지수-1',
                                                   sentence='지수 상승.', **MIDDLE))
    assert any('물음표' in e for e in errors_of(drop=['underline'], **dict(MIDDLE, prompt='상장되면 생기는 변화')))
    no_prompt = {k: v for k, v in MIDDLE.items() if k != 'prompt'}
    assert any('물음표' in e for e in errors_of(drop=['underline'], **no_prompt))


def test_underline_span_and_materials():
    q = copy.deepcopy(BASE)
    q.update(sentence='상장 준비와 상장 심사가 늘었다.', underline_occurrence=2)
    assert wq.underline_span(q) == (7, 9)
    materials = json.loads(wq.row_of(q, {'warnings': []})['materials'])
    assert materials['underline'] == {'text': '상장', 'start': 7, 'end': 9}


def test_prompt_column_by_level():
    '''하수는 질문문이 없어 prompt 칼럼에 지문을 저장, 중수는 질문문 저장'''
    assert wq.row_of(copy.deepcopy(BASE), {'warnings': []})['prompt'] == BASE['sentence']
    mid = copy.deepcopy(BASE)
    mid.pop('underline')
    mid.update(MIDDLE)
    row = wq.row_of(mid, {'warnings': []})
    assert row['prompt'] == MIDDLE['prompt'] and 'underline' not in json.loads(row['materials'])


def test_long_answer_warning():
    q = copy.deepcopy(BASE)
    q['choices'][3] = '주식을 한국거래소 같은 증권시장에서 누구나 사고팔 수 있도록 정식으로 등록하는 절차'
    assert any('김' in w for w in wq.check_one(q, GLOSSARY)[1])


def make(key, level, correct, others, answer=1):
    q = copy.deepcopy(BASE)
    choices = list(others)
    choices.insert(answer - 1, correct)
    if level == '중수':
        q.pop('underline')
        q['prompt'] = MIDDLE['prompt']
    q.update(question_key=key, level=level, choices=choices, answer=answer,
             stage='인식' if level == '하수' else '이해', qtype='meaning' if level == '하수' else 'result',
             choice_notes={str(i): {} for i in range(1, 5) if i != answer},
             explanation='설명\n' + '\n'.join(f'{i}번 오답' for i in range(1, 5) if i != answer))
    return ('t.jsonl', 1, q)


def test_term_counts_and_middle_answers_may_repeat():
    low = [make(f'W1-상장-{i}', '하수', f'정답{i}', [f'오답{i}a', f'오답{i}b', f'오답{i}c']) for i in range(1, 4)]
    mid = [make('W1-상장-4', '중수', '거래 가능', ['a', 'b', 'c']),
           make('W1-상장-5', '중수', '공시 확인', ['거래 가능', 'd', 'e'])]
    results, global_errors = wq.check_all(low + mid, GLOSSARY)
    assert any('중수 문항 2개' in e for e in global_errors)
    # 지문 자료가 다르면 다른 중수 문항의 정답이 오답 선택지에 있어도 됨
    assert results['W1-상장-5']['errors'] == []
    results, global_errors = wq.check_all(low[:2], GLOSSARY)
    assert any('하수 문항 2개' in e for e in global_errors)
    dup = wq.check_all(low + [low[0]], GLOSSARY)[0]
    assert any('중복' in e for e in dup['W1-상장-1']['errors'])


@pytest.mark.parametrize('term, choices, message', [
    ('수익률', ['-40%', '-80%', '+60%', '+10%'], None),
    ('수익률', ['-40%', '-80%', '+60%', '+15%'], '10% 단위'),
    ('수익률', ['-40%', '-50%', '+60%', '+10%'], '±20%'),
    ('수익률', ['-40%', '-80%', '-90%', '+10%'], '+ 값 2개'),
    ('배당수익률', ['4%', '1%', '7%', '9%'], None),
    ('배당수익률', ['4%', '5%', '7%', '9%'], '±1%'),
    ('배당수익률', ['4%', '1%', '12%', '9%'], '1~10%'),
    ('금리', ['3%', '1%', '6%', '8%'], None),
    ('금리', ['3%', '4%', '6%', '8%'], '±1%'),
    ('금리', ['3%', '1%', '11%', '8%'], '1~10%'),
    ('최대낙폭', ['-40%', '-10%', '-70%', '-90%'], None),
    ('최대낙폭', ['-40%', '-60%', '-80%', '-10%'], '±20%'),
    ('최대낙폭', ['-40%', '+10%', '-70%', '-90%'], '-90~-10%'),
])
def test_ratio_choices(term, choices, message):
    errors = [e for e in errors_of(term=term, choices=choices, answer=1) if '비율' in e]
    assert (errors == []) if message is None else any(message in e for e in errors)


def test_row_of_maps_columns():
    row = wq.row_of(copy.deepcopy(BASE), {'warnings': []})
    assert row['answer'] == '4' and row['term_category'] == '주식·시장' and row['source_url'] == 'https://example.com/n1'
    assert json.loads(row['materials'])['sentence'] == BASE['sentence']
    assert set(json.loads(row['evidence'])['choice_notes']) == {'1', '2', '3'}
    assert set(row) == set(wq.COLUMNS)
    assert 'review_notes' not in json.loads(row['evidence'])


def test_review_notes():
    notes = {'intent': 'i', 'discrimination': 'd', 'solver_view': 's', 'model': 'claude-sonnet-5-5'}
    q = dict(copy.deepcopy(BASE), review_notes=notes)
    assert json.loads(wq.row_of(q, {'warnings': []})['evidence'])['review_notes'] == notes
    assert not any('review_notes' in e for e in wq.check_one(q, GLOSSARY)[0])
    q['review_notes'] = dict(notes, intent=' ')
    assert any('review_notes' in e for e in wq.check_one(q, GLOSSARY)[0])


def test_upsert_keeps_review_state_only_when_content_same():
    sql = wq.upsert_sql()
    assert 'ON CONFLICT (question_key)' in sql
    assert 'learn_questions.reviewed_at IS NOT NULL' in sql
    for column in wq.CONTENT:
        if column == 'evidence':  # 검수 참고 메모(review_notes)는 비교에서 제외
            assert "(learn_questions.evidence - 'review_notes') IS NOT DISTINCT FROM (EXCLUDED.evidence - 'review_notes')" in sql
        else:
            assert f'learn_questions.{column} IS NOT DISTINCT FROM EXCLUDED.{column}' in sql


def test_shared_question_files_pass():
    items = wq.read_questions()
    results, global_errors = wq.check_all(items, wq.read_glossary())
    assert items and not global_errors
    assert all(not r['errors'] for r in results.values()), {k: r['errors'] for k, r in results.items() if r['errors']}


def example(**changes):
    e = {'term': '상장', 'category': '주식·시장', 'source_type': 'news', 'source_key': 'n1', 'status': 'candidate', 'question_key': None}
    e.update(changes)
    return e


def test_example_problems():
    items = [('t.jsonl', 1, copy.deepcopy(BASE))]
    assert wq.example_problems(items, {7: example()}) == []
    assert wq.example_problems(items, {7: example(status='used', question_key='W1-상장-1')}) == []  # 이미 이 문항이 사용
    cases = [({}, '없음'), ({7: example(term='지수')}, '용어'), ({7: example(source_key='n2')}, '출처'),
             ({7: example(status='rejected')}, '탈락'), ({7: example(status='used', question_key='W1-상장-9')}, '다른 문항')]
    for examples, message in cases:
        assert any(message in p for p in wq.example_problems(items, examples)), message
    twice = copy.deepcopy(BASE)
    twice['question_key'] = 'W1-상장-2'
    assert any('함께 사용' in p for p in wq.example_problems(items + [('t.jsonl', 2, twice)], {7: example()}))


def test_example_question_has_no_link():
    q = copy.deepcopy(BASE)
    q['source'] = {'type': 'example', 'key': None, 'url': None, 'title': None, 'publisher': None, 'published_at': None}
    assert wq.example_links([('t.jsonl', 1, q)]) == {}
    assert json.loads(wq.row_of(q, {'warnings': []})['materials'])['example_id'] is None


@pytest.mark.parametrize('value, ok', [
    ('claude-opus-5-5', True), ('gpt-4o', True), ('gemini-2.5-pro', True),
    ('admin:kevin', True), ('admin:ops_01', True), ('template:vol_pick', True),
    ('team', False), ('Claude-Opus', False), ('admin:', False), ('admin:A', False),
    ('admin:' + 'a' * 31, False), ('', False), (None, False), ('a-' + 'b' * 50, False),
])
def test_generator_format(value, ok):
    '''작성자 표기: AI 모델 ID / admin:<관리자 아이디> / template:<템플릿 이름>'''
    assert (wq.generator_error(value) is None) == ok


def test_generator_error_in_check():
    assert any('작성자(generator)' in e for e in errors_of(generator='team'))
