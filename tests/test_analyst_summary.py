'''애널리스트 업계 분석 LLM 요약본 생성 테스트 (네트워크·DB 없음)'''
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
spec = importlib.util.spec_from_file_location('analyst_summary', ROOT / 'pipeline' / 'llm' / 'analyst_summary.py')
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)

INPUTS = [{'sector': '반도체', 'opinions': [{'broker': '미래에셋증권', 'opinion': '비중확대', 'published_at': '2026-12-02',
                                             'title': '[2027년 전망] 반도체 (비중확대/유지)'}]},
          {'sector': '통신장비', 'opinions': [{'broker': '미래에셋증권', 'opinion': '비중확대', 'published_at': '2026-11-28',
                                              'title': '통신장비(비중확대/유지)'}]}]
INPUTS.append({'sector': '은행', 'opinions': [{'broker': '미래에셋증권', 'opinion': '중립', 'published_at': '2026-11-20',
                                         'title': '은행 (중립/유지)'}]})
GOOD = {'overview': '이번 달에는 비중확대 의견이 많았어요.',
        'groups': [{'group': 2, 'text': '미래에셋증권은 은행을 중립으로 봤어요.'},
                   {'group': 1, 'text': '미래에셋증권은 반도체, 통신장비를 비중확대로 봤어요.'}],
        'headline': '미래에셋증권은 반도체·통신장비 등을 비중확대로 봤어요'}


def test_group_inputs_merges_same_opinion_overweight_first():
    groups = summary.group_inputs(list(reversed(INPUTS)))  # 입력 순서와 관계없이 비중확대 묶음 먼저
    assert [(g['group'], g['opinions'], [s['sector'] for s in g['sectors']]) for g in groups] == [
        (1, [{'broker': '미래에셋증권', 'opinion': '비중확대'}], ['통신장비', '반도체']),
        (2, [{'broker': '미래에셋증권', 'opinion': '중립'}], ['은행'])]
    assert groups[0]['sectors'][1] == {'sector': '반도체', 'published_at': '2026-12-02',
                                       'title': '[2027년 전망] 반도체 (비중확대/유지)'}


def test_check_builds_one_sentence_per_group_in_order():
    text = summary.check(GOOD, summary.group_inputs(INPUTS))
    assert text.splitlines() == ['이번 달에는 비중확대 의견이 많았어요.',
                                 '미래에셋증권은 반도체, 통신장비를 비중확대로 봤어요.',
                                 '미래에셋증권은 은행을 중립으로 봤어요.']


@pytest.mark.parametrize('result', [
    {'overview': '요약', 'groups': GOOD['groups'][:1]},  # 묶음 빠짐
    {'overview': '요약', 'groups': GOOD['groups'] + [{'group': 3, 'text': '방산은 비중확대예요.'}]},  # 없는 묶음
    {'overview': '요약', 'groups': [GOOD['groups'][0], {'group': 1, 'text': '미래에셋증권은 반도체를 비중확대로 봤어요.'}]},  # 통신장비 빠짐
    {'overview': '반도체를 매수하세요.', 'groups': GOOD['groups']},  # 권유
    {'overview': '입력된 업종은 모두 비중확대예요.', 'groups': GOOD['groups']},  # 지시 문구 노출
    {'overview': '', 'groups': GOOD['groups']},  # 빈 문장
    {'groups': GOOD['groups']},  # 형식 오류
])
def test_check_rejects_rule_violations(result):
    with pytest.raises(ValueError):
        summary.check(result, summary.group_inputs(INPUTS))


def test_check_headline_keeps_valid_sentence():
    assert summary.check_headline(GOOD) == GOOD['headline']
    assert summary.check_headline({**GOOD, 'headline': '  ' + GOOD['headline'] + ' '}) == GOOD['headline']


@pytest.mark.parametrize('headline', [
    None,  # 빠짐
    '',  # 빈 문장
    '가' * 61,  # 60자 초과
    '반도체를 매수하세요',  # 권유
    '첫 문장이에요\n둘째 문장이에요',  # 여러 줄
])
def test_check_headline_returns_none_on_violation(headline):
    assert summary.check_headline({**GOOD, 'headline': headline}) is None


def test_months_before_matches_backend_rule():
    assert summary.months_before(date(2026, 12, 7), 1) == date(2026, 11, 7)
    assert summary.months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)


class FakeConn:
    '''load_inputs 쿼리 결과를 돌려주고 save 쿼리를 기록'''

    def __init__(self, rows):
        self.rows, self.saved = rows, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        if sql.lstrip().startswith('INSERT'):
            self.saved.append(params)
        return self

    def fetchall(self):
        return self.rows


class FakeClient:
    '''OpenAI chat.completions.create 대체. 받은 요청을 기록'''

    def __init__(self, content):
        self.content, self.requests = content, []
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        message = type('M', (), {'content': json.dumps(self.content, ensure_ascii=False)})
        return type('R', (), {'choices': [type('C', (), {'message': message})]})


ROWS = [('반도체', '미래에셋증권', '비중확대', date(2026, 12, 2), '[2027년 전망] 반도체 (비중확대/유지)'),
        ('통신장비', '미래에셋증권', '비중확대', date(2026, 11, 28), '통신장비(비중확대/유지)'),
        ('은행', '미래에셋증권', '중립', date(2026, 11, 20), '은행 (중립/유지)')]


def test_run_sends_only_public_fields_and_saves(monkeypatch):
    conn, client = FakeConn(ROWS), FakeClient(GOOD)
    monkeypatch.setattr(summary, 'connect', lambda: conn)
    monkeypatch.setitem(summary.ENV, 'LLM_CHAT_MODEL', 'test-model')
    summary.run(today=date(2026, 12, 7), client=client)
    sent = json.loads(client.requests[0]['messages'][1]['content'])
    assert sent == summary.group_inputs(INPUTS)  # 업종명·증권사명·의견·발표일·제목만
    day, text, headline, sectors, start, model, version = conn.saved[0]
    assert (day, start, model, version) == (date(2026, 12, 7), date(2026, 11, 7), 'test-model', 'analyst-v3')
    assert sectors.obj == ['반도체', '통신장비', '은행'] and len(text.splitlines()) == 3
    assert headline == GOOD['headline']


def test_run_saves_summary_without_bad_headline(monkeypatch):
    conn, client = FakeConn(ROWS), FakeClient({**GOOD, 'headline': '가' * 61})
    monkeypatch.setattr(summary, 'connect', lambda: conn)
    monkeypatch.setitem(summary.ENV, 'LLM_CHAT_MODEL', 'test-model')
    summary.run(today=date(2026, 12, 7), client=client)
    assert conn.saved[0][1].startswith('이번 달에는') and conn.saved[0][2] is None  # 요약본은 저장, 한 줄 요약만 NULL


def test_run_skips_llm_when_no_sector(monkeypatch):
    conn, client = FakeConn([]), FakeClient(GOOD)
    monkeypatch.setattr(summary, 'connect', lambda: conn)
    summary.run(today=date(2026, 12, 7), client=client)
    assert client.requests == [] and conn.saved == []


def test_run_does_not_save_on_violation(monkeypatch):
    conn, client = FakeConn(ROWS), FakeClient({'overview': '반도체를 매수하세요.', 'groups': GOOD['groups']})
    monkeypatch.setattr(summary, 'connect', lambda: conn)
    monkeypatch.setitem(summary.ENV, 'LLM_CHAT_MODEL', 'test-model')
    with pytest.raises(ValueError):
        summary.run(today=date(2026, 12, 7), client=client)
    assert conn.saved == []
