'''도전 자료 세트 자동 검사 테스트 (DB 없이 검사 함수만 확인)'''
import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('challenge_sets', ROOT / 'pipeline' / 'process' / 'challenge_sets.py')
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


def word(subcategory, chapter):
    return {'subcategory': subcategory, 'chapter': chapter}


GLOSSARY = {('유상증자', '기업·공시'): word('자본 변동', 3), ('지분 희석', '기업·공시'): word('자본 변동', 3),
            ('지분율', '기업·공시'): word('주주·지배구조', 3), ('주주배정', '기업·공시'): word('자본 변동', 3),
            ('차입금', '기업·공시'): word('재무·실적', 3), ('상한가', '주식·시장'): word('매매·거래제도', 1)}

PASSAGE = ('2차전지 소재 기업 한빛소재가 2,000억 원 규모의 주주배정 유상증자를 결정했다고 27일 공시했다. '
           '새로 발행하는 주식은 1,000만 주로, 현재 발행 주식 4,000만 주의 4분의 1에 해당한다. '
           '예정 발행가는 주당 2만 원으로, 기준주가 2만 5,000원보다 20% 낮게 정해졌다.\n'
           '조달 자금 가운데 1,200억 원은 내년에 만기가 돌아오는 차입금 상환에, 800억 원은 신규 공장 설비 투자에 쓰인다. '
           '공시 다음 날 한빛소재 주가는 12.5% 내린 2만 1,875원에 마감했다.\n'
           '증권가에서는 조달 자금의 상당 부분이 빚을 갚는 데 쓰인다는 점이 투자 심리를 위축시켰다는 평가가 나왔다. '
           '회사 측은 부채비율을 낮춰 재무 안정성을 높이는 것이 우선이라고 밝혔다.')

RCEPT_NO = '20261127000123'


def question(seq, stage, pattern, prereq, prompt, choices, answer, quote, subcategory='자본 변동'):
    wrong = [i for i in range(1, 5) if i != answer]
    return {
        'question_key': f'C3-001-{seq}', 'seq': seq, 'category': '기업·공시', 'subcategory': subcategory,
        'stage': stage, 'pattern': pattern, 'prereq': [{'term': t, 'category': '기업·공시'} for t in prereq],
        'prompt': prompt, 'choices': choices, 'answer': answer, 'evidence': {'passage_quote': quote},
        'explanation': '정답 이유 설명\n' + '\n'.join(f'{i}번은 오답 설명' for i in wrong),
        'choice_notes': {str(i): {'term': None, 'note': '오개념 설명'} for i in wrong},
        'generator': 'claude-opus-5-5', 'reviewed': False, 'reviewed_by': None, 'reviewed_at': None,
    }


BASE = {
    'set_key': 'C3-001', 'chapter': 3, 'category': '기업·공시', 'subcategory': '자본 변동',
    'title': '한빛소재 유상증자 결정', 'passage': PASSAGE, 'passage_format': 'text',
    'source': {'type': 'disclosure', 'key': RCEPT_NO, 'url': cs.DART_URL + RCEPT_NO,
               'title': '주요사항보고서(유상증자결정)', 'publisher': '한빛소재', 'published_at': '2026-11-27'},
    'generator': 'claude-opus-5-5', 'reviewed': False, 'reviewed_by': None, 'reviewed_at': None,
    'questions': [
        question(1, '해석', 'cause', ['유상증자', '지분 희석'], '지문에서 공시 다음 날 주가가 하락한 원인으로 볼 수 있는 것은?',
                 ['신주 발행으로 주식 가치가 희석될 우려', '상한가에 도달해 거래가 정지됨',
                  '유상증자로 회사 자본금이 줄어듦', '한국은행이 기준금리를 인상함'], 1,
                 '새로 발행하는 주식은 1,000만 주로, 현재 발행 주식 4,000만 주의 4분의 1에 해당한다.'),
        question(2, '적용', 'direction', ['지분율', '주주배정'],
                 '주식을 가진 주주가 이번 유상증자에 참여하지 않으면, 증자 전과 비교해 이 주주의 지분율은 어떻게 되나?',
                 ['높아짐', '낮아짐', '변하지 않음', '신주 발행가에 따라 달라짐'], 2,
                 '새로 발행하는 주식은 1,000만 주로', subcategory='주주·지배구조'),
        question(3, '해석', 'basis', ['차입금'], "증권가가 '투자 심리를 위축시켰다'고 평가한 근거로 가장 적절한 것은?",
                 ['발행가가 기준주가보다 높게 정해짐', '신규 공장 투자에 자금 전부가 쓰임',
                  '유상증자로 회사의 부채가 늘어남', '조달 자금의 절반 이상이 차입금 상환에 쓰임'], 4,
                 '조달 자금 가운데 1,200억 원은 내년에 만기가 돌아오는 차입금 상환에', subcategory='재무·실적'),
    ],
}


def make_set(changes=None, q_index=None, **q_changes):
    '''BASE 세트에 세트 필드 changes와 q_index번째 문항 필드 q_changes를 덮어쓴 세트'''
    s = copy.deepcopy(BASE)
    s.update(changes or {})
    if q_index is not None:
        s['questions'][q_index].update(q_changes)
    return s


def all_errors(s):
    '''세트 오류 + 문항 오류'''
    result = cs.check_one(s, GLOSSARY)
    return result['errors'] + [e for q in result['questions'].values() for e in q['errors']]


def all_warnings(s):
    result = cs.check_one(s, GLOSSARY)
    return result['warnings'] + [w for q in result['questions'].values() for w in q['warnings']]


def test_passage_length_in_range():
    assert cs.PASSAGE_MIN <= cs.passage_length(PASSAGE) <= cs.PASSAGE_MAX


def test_valid_set_passes():
    assert all_errors(make_set()) == []
    assert all_warnings(make_set()) == []


@pytest.mark.parametrize('changes, message', [
    ({'set_key': 'C3-1'}, 'set_key 형식'),
    ({'set_key': 'C1-001'}, 'set_key의 챕터'),
    ({'passage_format': 'table'}, 'passage_format'),
    ({'source': dict(BASE['source'], type='news')}, '출처 종류'),
    ({'source': dict(BASE['source'], url='https://dart.fss.or.kr/x')}, '공시 출처 url'),
    ({'source': dict(BASE['source'], publisher=None)}, '출처 publisher'),
    ({'source': {'type': 'press', 'key': 'krx:123', 'url': 'u', 'title': 't', 'publisher': 'p',
                 'published_at': '2026-11-27'}}, '한국거래소'),
    ({'source': {'type': 'press', 'key': '123', 'url': 'u', 'title': 't', 'publisher': 'p',
                 'published_at': '2026-11-27'}}, '<source>:<source_key>'),
    ({'category': '주식·시장'}, '세트 분류(category)는 챕터의 분류(기업·공시)'),
    ({'subcategory': '금리·통화정책'}, '세트 하위 분류가 용어 사전'),
    ({'category': None}, '문자열이어야 하는 필드'),
    ({'questions': BASE['questions'][:2]}, '세트 문항 2개'),
    ({'questions': [BASE['questions'][0], BASE['questions'][2], BASE['questions'][1]]}, 'seq는 1부터 연속'),
])
def test_set_errors_detected(changes, message):
    errors = all_errors(make_set(changes))
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize('index, changes, message', [
    (0, {'question_key': 'C3-002-1'}, '세트 키·순번'),
    (0, {'choices': ['a', 'b', 'c']}, '선택지는'),
    (0, {'answer': 5}, '정답은 1~4'),
    (0, {'answer': True}, '정답은 1~4'),
    (1, {'choices': ['높아짐', '높아짐', '변하지 않음', '달라짐']}, '중복 선택지'),
    (0, {'choices': ['발행 주식이 늘어나면서 기존 주주가 가진 주식의 가치가 희석될 수 있다는 우려가 시장 전반에 커짐',
                     '공시 직후 주가가 상한가에 도달해 거래소가 해당 종목의 거래를 일시적으로 정지함',
                     '유상증자로 회사 자본금이 오히려 줄어들어 부채비율이 높아지고 재무 구조가 나빠짐',
                     '한국은행이 같은 날 기준금리를 인상해 유가증권시장 전체가 함께 하락함']}, '선택지 4개 글자 수 합계'),
    (0, {'prompt': '주가가 하락한 원인으로 볼 수 있는 것'}, '물음표'),
    (0, {'category': '부동산'}, '분류는'),
    (0, {'subcategory': '매매·거래제도'}, '하위 분류'),
    (0, {'pattern': 'direction'}, '패턴의 단계는 적용'),
    (1, {'stage': '해석'}, '패턴의 단계는 적용'),
    (0, {'pattern': 'guess'}, '패턴은'),
    (0, {'evidence': {'passage_quote': '공시 다음 날 주가가 상한가에 도달했다.'}}, '자료에 그대로 없음'),
    (0, {'prereq': []}, '선수 용어(prereq)'),
    (0, {'prereq': [{'term': t, 'category': '기업·공시'} for t in ('유상증자', '지분 희석', '지분율', '차입금')]},
     '선수 용어(prereq)'),
    (0, {'prereq': [{'term': '시설자금', 'category': '기업·공시'}]}, '용어 사전에 없는 선수 용어'),
    (0, {'prereq_new': ['지분율']}, 'prereq로 옮길 것'),
    (0, {'choice_notes': {'2': {'note': 'n'}, '3': {'note': 'n'}}}, 'choice_notes는 오답 번호'),
    (0, {'choice_notes': {'2': {'term': None}, '3': {'note': 'n'}, '4': {'note': 'n'}}}, 'note 필수'),
    (0, {'explanation': '신주 발행으로 주식 가치가 희석된다.\n2번 3번 4번'}, 'explanation의 문장이 "~다"'),
    (0, {'choice_notes': {'2': {'note': '자료와 반대이다'}, '3': {'note': 'n'}, '4': {'note': 'n'}}}, 'choice_notes의 문장'),
    (0, {'explanation': '정답 설명\n1번은 정답\n2번 3번 4번'}, '정답 번호'),
    (0, {'explanation': '정답 설명 \U0001F600\n2번 3번 4번'}, '이모지'),
])
def test_question_errors_detected(index, changes, message):
    errors = all_errors(make_set(None, index, **changes))
    assert any(message in e for e in errors), errors


def test_prereq_chapter_must_not_exceed_set_chapter():
    glossary = GLOSSARY
    s = make_set({'set_key': 'C1-001', 'chapter': 1})
    for i, q in enumerate(s['questions'], start=1):
        q['question_key'] = f'C1-001-{i}'
    result = cs.check_one(s, glossary)
    errors = [e for q in result['questions'].values() for e in q['errors']]
    assert any('세트 챕터보다 뒤' in e for e in errors), errors
    s['questions'][0]['prereq'] = [{'term': '상한가', 'category': '주식·시장'}]
    assert not any('상한가' in e for e in [e for q in cs.check_one(s, glossary)['questions'].values() for e in q['errors']])


def test_composition_rules():
    only_interpret = make_set(None, 1, stage='해석', pattern='meaning')
    assert any('적용 단계 문항이 없음' in e for e in all_errors(only_interpret))
    s = make_set()
    s['questions'].append(copy.deepcopy(s['questions'][0]))
    s['questions'][3].update(question_key='C3-001-4', seq=4, answer=3,
                             choice_notes={str(i): {'note': 'n'} for i in (1, 2, 4)}, explanation='설명\n1번 2번 4번')
    s['questions'][3]['choices'] = ['상한가에 도달해 거래가 정지됨', '유상증자로 회사 자본금이 줄어듦',
                                    '발행 주식이 늘어 기존 주식 가치가 희석될 우려', '한국은행이 기준금리를 인상함']
    s['questions'][2].update(pattern='cause')
    assert any('cause 패턴 3개' in e for e in all_errors(s))
    same_answer = make_set()
    for q in same_answer['questions']:
        idx = q['answer'] - 1
        q['choices'][0], q['choices'][idx] = q['choices'][idx], q['choices'][0]
        q['answer'] = 1
        q['choice_notes'] = {str(i): {'note': 'n'} for i in (2, 3, 4)}
        q['explanation'] = '설명\n2번 3번 4번'
    assert any('모두 같음' in e for e in all_errors(same_answer))
    same_answer['questions'][2]['choices'][0], same_answer['questions'][2]['choices'][3] = \
        same_answer['questions'][2]['choices'][3], same_answer['questions'][2]['choices'][0]
    same_answer['questions'][2].update(answer=4, choice_notes={str(i): {'note': 'n'} for i in (1, 2, 3)},
                                       explanation='설명\n1번 2번 3번')
    assert not any('모두 같음' in e for e in all_errors(same_answer))
    assert any('연속한 문항' in w for w in all_warnings(same_answer))


def test_warnings():
    assert any('자료 분량' in w for w in all_warnings(make_set({'passage': PASSAGE[:200]})))
    numbers = make_set(None, 1, choices=['10%로 높아짐', '낮아짐', '변하지 않음', '달라짐'])
    assert any('숫자' in w for w in all_warnings(numbers))
    long_answer = make_set(None, 1, choices=['높아짐', '증자 전보다 지분율이 낮아짐', '같음', '모름'])
    assert any('김' in w for w in all_warnings(long_answer))


def test_duplicate_keys_and_candidates():
    s = make_set(None, 0, prereq_new=['시설자금'])
    items = [('3.jsonl', 1, s), ('3.jsonl', 2, copy.deepcopy(s))]
    results, global_errors = cs.check_all(items, GLOSSARY)
    assert any('set_key 중복' in e for e in results['C3-001']['errors'])
    assert any('C3-001-1' in e for e in global_errors)
    assert cs.prereq_candidates(items) == {'시설자금': ['C3-001-1', 'C3-001-1']}
    assert all_errors(s) == []  # 사전 추가 후보는 오류가 아님


def test_excerpt_problems():
    s = make_set()
    ref = ('disclosure', RCEPT_NO)
    body = '공시 원문 머리말\n' + PASSAGE.replace('. ', '.\n  ') + '\n끝'
    assert cs.excerpt_problems([s], {ref: body}) == []
    cut = make_set({'passage': PASSAGE.replace('\n', '\n(중략)\n')})
    assert cs.excerpt_problems([cut], {ref: body}) == []
    assert any('DB에 없음' in p for p in cs.excerpt_problems([s], {}))
    assert any('비어 있음' in p for p in cs.excerpt_problems([s], {ref: None}))
    edited = make_set({'passage': PASSAGE.replace('20% 낮게', '30% 낮게')})
    assert any('원문에 없는 자료 줄' in p for p in cs.excerpt_problems([edited], {ref: body}))


def test_excerpt_problems_list_format():
    s = make_set({'passage_format': 'list', 'passage': '신주의 종류와 수: 보통주식 10,000,000\n1주당 예정발행가액: 20,000'})
    ref = ('disclosure', RCEPT_NO)
    table = '1. 신주의 종류와 수 | 보통주식 (주) | 10,000,000\n6. 신주 발행가액 | 1주당 예정발행가액: 20,000 원'
    assert any('신주의 종류와 수' in p for p in cs.excerpt_problems([s], {ref: table}))
    table = '1. 신주의 종류와 수 | 보통주식 10,000,000 | |\n1주당 예정발행가액: 20,000 원'
    assert cs.excerpt_problems([s], {ref: table}) == []
    press = make_set({'source': {'type': 'press', 'key': 'fsc:42', 'url': 'u', 'title': 't', 'publisher': 'p',
                                 'published_at': '2026-11-27'}})
    assert cs.excerpt_problems([press], {('press', 'fsc:42'): PASSAGE}) == []


def test_list_format_line_rule():
    s = make_set({'passage_format': 'list', 'passage': PASSAGE})
    assert any('항목: 값' in e for e in all_errors(s))


def test_row_of_maps_columns():
    s = make_set(None, 1, prereq_new=['시설자금'])
    row = cs.row_of(s['questions'][1], s, {'warnings': []})
    assert set(row) == (set(cs.COLUMNS) - {'set_id'}) | {'set_key'}
    assert row['purpose'] == 'challenge' and row['level'] == '고수' and row['qtype'] == 'passage'
    assert row['term'] is None and row['term_category'] == '기업·공시' and row['subcategory'] == '주주·지배구조'
    assert row['set_key'] == 'C3-001' and row['set_seq'] == 2 and row['chapter_no'] == 3
    assert row['answer'] == '2' and row['prereq_terms'] == ['지분율', '주주배정']
    assert row['case_key'] == 'set:C3-001' and row['source_url'] is None
    materials = json.loads(row['materials'])
    assert materials['pattern'] == 'direction' and materials['prereq_new'] == ['시설자금']
    assert materials['prereq'][0] == {'term': '지분율', 'category': '기업·공시'}
    evidence = json.loads(row['evidence'])
    assert evidence['passage_quote'] == '새로 발행하는 주식은 1,000만 주로' and set(evidence['choice_notes']) == {'1', '3', '4'}


def test_set_row_of_maps_columns():
    row = cs.set_row_of(make_set(), {'warnings': []})
    assert set(row) == set(cs.SET_COLUMNS)
    assert row['source_key'] == RCEPT_NO and row['chapter_no'] == 3 and row['passage_format'] == 'text'
    assert row['publisher'] == '한빛소재' and row['source_url'] == cs.DART_URL + RCEPT_NO


def test_upsert_keeps_review_state_only_when_content_same():
    sql = cs.upsert_sql()
    assert 'ON CONFLICT (question_key)' in sql and 'learn_questions.reviewed_at IS NOT NULL' in sql
    assert 'SELECT set_id FROM learn_challenge_sets WHERE set_key = %(set_key)s' in sql
    for column in cs.CONTENT:
        assert f'learn_questions.{column} IS NOT DISTINCT FROM EXCLUDED.{column}' in sql
    set_sql = cs.set_upsert_sql()
    assert 'ON CONFLICT (set_key)' in set_sql and 'learn_challenge_sets.reviewed_at IS NOT NULL' in set_sql
    for column in cs.SET_CONTENT:
        assert f'learn_challenge_sets.{column} IS NOT DISTINCT FROM EXCLUDED.{column}' in set_sql


def test_set_subcategory_without_matching_question_warns():
    s = make_set({'subcategory': '재무·실적'})
    for q in s['questions']:
        q['subcategory'] = '자본 변동'
    assert '세트 하위 분류를 다루는 문항이 없음' in all_warnings(s)
    assert '세트 하위 분류를 다루는 문항이 없음' not in all_warnings(make_set())


def test_set_row_of_keeps_set_category():
    row = cs.set_row_of(make_set(), {'warnings': []})
    assert row['category'] == '기업·공시' and row['subcategory'] == '자본 변동'


def test_coverage_lists_every_subcategory_by_source_type():
    '''용어 사전의 하위 분류는 세트가 없어도 0으로 표시하고, 세트는 자료 종류별로 셈'''
    press = make_set({'set_key': 'C3-002', 'subcategory': '재무·실적',
                      'source': {'type': 'press', 'key': 'fsc:1', 'url': 'u', 'title': 't', 'publisher': 'p',
                                 'published_at': '2026-11-27'}})
    table = cs.coverage([('f', 1, make_set()), ('f', 2, make_set()), ('f', 3, press)], GLOSSARY)
    assert table[(3, '기업·공시', '자본 변동')] == {'disclosure': 2, 'press': 0}
    assert table[(3, '기업·공시', '재무·실적')] == {'disclosure': 0, 'press': 1}
    assert table[(3, '기업·공시', '주주·지배구조')] == {'disclosure': 0, 'press': 0}
    assert table[(1, '주식·시장', '매매·거래제도')] == {'disclosure': 0, 'press': 0}


def test_report_coverage_counts_short_subcategories(capsys):
    table = {(3, '기업·공시', '자본 변동'): {'disclosure': 5, 'press': 0},
             (1, '주식·시장', '매매·거래제도'): {'disclosure': 0, 'press': 2}}
    assert cs.report_coverage(table) == 1
    out = capsys.readouterr().out
    assert '1장 주식·시장 > 매매·거래제도: 2세트 (공시 0, 보도자료 2) - 목표 5세트까지 3세트 부족' in out


class FakeConn:
    '''연결과 커서를 겸함. 실행한 SQL을 기록하고, 용어 사전 갱신은 지정 2개와 해제 1개가 바뀐 것으로 응답'''
    rowcount = 0

    def __init__(self):
        self.sqls, self.rows = [], []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def execute(self, sql, params=()):
        self.sqls.append(sql)
        self.rows = [(True,), (False,), (True,)] if 'UPDATE glossary' in sql else []
        return self

    def executemany(self, sql, rows):
        self.sqls.append(sql)

    def fetchall(self):
        return self.rows

    def commit(self):
        pass


def test_load_marks_prereq_terms_without_changing_max_level():
    '''선수 용어는 has_challenge로만 표시하고, 사람이 정한 최고 수준(max_level)은 덮어쓰지 않음'''
    conn, items = FakeConn(), [('f', 1, make_set())]
    done = cs.load(conn, items, cs.check_all(items, GLOSSARY)[0])
    updates = [s for s in conn.sqls if 'UPDATE glossary' in s]
    assert len(updates) == 1 and 'SET has_challenge = NOT has_challenge' in updates[0]
    assert f'WHERE has_challenge <> ((term, category) IN ({cs.ELIGIBLE_PREREQ_SQL}))' in updates[0]
    assert not any('max_level' in s for s in conn.sqls)
    assert (done['promoted'], done['reverted']) == (2, 1)


def test_shared_challenge_files_pass():
    items = cs.read_sets()
    if not items:
        pytest.skip('shared/challenge_sets 원본 세트 없음')
    results, global_errors = cs.check_all(items, cs.read_glossary())
    assert not global_errors
    errors = {k: r['errors'] + [e for q in r['questions'].values() for e in q['errors']] for k, r in results.items()}
    assert not any(errors.values()), errors


def test_generator_rule_same_as_word_questions():
    '''세트·문항 작성자 표기 규칙은 단어 문항(word_questions.py)과 같아야 함'''
    spec_w = importlib.util.spec_from_file_location('word_questions', ROOT / 'pipeline' / 'process' / 'word_questions.py')
    wq = importlib.util.module_from_spec(spec_w)
    spec_w.loader.exec_module(wq)
    assert cs.GENERATOR_PATTERN.pattern == wq.GENERATOR_PATTERN.pattern and cs.GENERATOR_MAX == wq.GENERATOR_MAX


def test_generator_checked_on_set_and_question():
    assert any('작성자(generator)' in e for e in all_errors(make_set({'generator': 'team'})))
    assert any('작성자(generator)' in e for e in all_errors(make_set(None, 0, generator='팀')))
    assert not any('작성자' in e for e in all_errors(make_set({'generator': 'admin:kevin'}, 0, generator='admin:kevin')))
