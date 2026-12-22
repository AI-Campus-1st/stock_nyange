'''관리자 웹 문항 출제 상태 판정 테스트 (백엔드 출제 조건과 같은 기준)'''
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import db  # noqa: E402


def row(purpose='word', reviewed=False, paused=False, result=None):
    return {'purpose': purpose, 'reviewed': reviewed, 'paused': paused, 'review_result': result}


@pytest.mark.parametrize('q, expected', [
    (row(reviewed=True), 'serving'),
    (row(reviewed=True, paused=True), 'paused'),
    (row(), 'serving'),  # 단어 문항은 미검수여도 출제
    (row(result='revise'), 'waiting'),
    (row(result='discard'), 'waiting'),
    (row('challenge', reviewed=True), 'serving'),
    (row('challenge', reviewed=True, paused=True), 'paused'),
    (row('challenge'), 'waiting'),
])
def test_serving_state(q, expected):
    assert db.serving_state(q) == expected


# ---------- 문제은행 (admin_core/question_bank.py) ----------

from admin_core import question_bank as qb  # noqa: E402


@pytest.mark.parametrize('purpose, set_id, expected', [('word', None, 'word'), ('challenge', 7, 'set'), ('challenge', None, 'data')])
def test_kind_of(purpose, set_id, expected):
    assert qb.kind_of({'purpose': purpose, 'set_id': set_id}) == expected


@pytest.mark.parametrize('generator, expected', [
    ('claude-opus-5-5', 'ai'), ('admin:editor01', 'admin'), ('template:vol_pick', 'template'),
])
def test_generator_kind(generator, expected):
    assert qb.generator_kind(generator) == expected


def test_where_of_without_filters():
    assert qb.where_of() == ('TRUE', [])


def test_where_of_filters_use_params():
    '''값은 매개변수로만 넘기고, 검색어의 LIKE 특수문자(%, _)는 글자 그대로 찾도록 이스케이프'''
    where, params = qb.where_of(kind='data', chapter=3, generator_kind='template', generator='template:risk_type',
                                state='waiting', text='5%_상승')
    assert qb.KIND_SQL['data'] in where and qb.STATE_SQL['waiting'] in where and qb.GENERATOR_SQL['template'] in where
    assert params[:2] == [3, 'template:risk_type']
    assert params[2:] == ['%5\\%\\_상승%'] * 7
    assert where.count('%s') == len(params)


@pytest.mark.parametrize('result, reviewed, expected', [
    ('pass', True, 'pass'), ('revise', False, 'revise'), ('discard', False, 'discard'),
    (None, True, 'source'),   # 원본 파일에서 검수 완료로 적재
    (None, False, 'none'),
])
def test_review_of(result, reviewed, expected):
    assert qb.review_of({'review_result': result, 'reviewed': reviewed}) == expected


def test_review_filter_covers_every_review():
    assert set(qb.REVIEW_SQL) == set(qb.REVIEWS)
    where, params = qb.where_of(review='revise')
    assert "q.review_result = 'revise'" in where and params == []


def test_set_review_rejects_unknown_result():
    with pytest.raises(ValueError):
        qb.set_review(None, {'username': 'x'}, 'question', [1], 'approved')


NOTES = {'intent': '의도', 'discrimination': '변별력', 'solver_view': '소감', 'model': 'claude-opus-5-5'}


@pytest.mark.parametrize('evidence, notes, rest', [
    ({'choice_notes': {'2': {}}, 'review_notes': NOTES}, NOTES, {'choice_notes': {'2': {}}}),
    ({'choice_notes': {'2': {}}}, None, {'choice_notes': {'2': {}}}),
    (None, None, {}),
    ({'review_notes': '문자열'}, None, {'review_notes': '문자열'}),   # 객체가 아니면 evidence에 그대로 둠
])
def test_split_review_notes(evidence, notes, rest):
    original = None if evidence is None else dict(evidence)
    assert qb.split_review_notes(evidence) == (notes, rest)
    assert evidence == original  # 원본은 바꾸지 않음


def test_review_note_labels_match_pipeline():
    '''AI 검수 결과 항목이 원본 검사(word_questions.py REVIEW_NOTE_KEYS)의 키와 같음'''
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pipeline.process import word_questions as wq
    assert set(qb.REVIEW_NOTE_LABELS) == wq.REVIEW_NOTE_KEYS


def test_type_names_match_backend():
    '''문제은행 미리보기 유형 이름이 백엔드 REALDATA_TYPES(회원 화면)와 같음 (백엔드 설정 없이 소스에서 읽음)'''
    import re
    from admin_core import question_bank as qb
    source = (Path(__file__).resolve().parents[1] / 'backend' / 'app' / 'challenge.py').read_text(encoding='utf-8')
    block = source[source.index('REALDATA_TYPES = {'):source.index('}', source.index('REALDATA_TYPES = {'))]
    assert qb.TYPE_NAMES == dict(re.findall(r"\('(\w+)', '([^']+)'\)", block))
