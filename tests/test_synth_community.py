'''커뮤니티 머신러닝 합성 데이터 생성 테스트 (네트워크·DB 없음, LLM 모의 응답)'''
import importlib.util
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
spec = importlib.util.spec_from_file_location('synth_community', ROOT / 'pipeline' / 'ml' / 'synth_community.py')
synth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(synth)


def response(content, tokens=(100, 50)):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
                           usage=SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1]))


class FakeClient:
    '''생성 요청이면 요청한 수만큼 서로 다른 글, 판정 요청이면 생성 의도 유형을 그대로 돌려줌'''

    def __init__(self, fail_calls=()):
        self.chat = self
        self.completions = self
        self.fail_calls = set(fail_calls)
        self.models = []
        self.counter = 0
        self.lock = threading.Lock()
        self.judge_verdict = 'ok'

    def create(self, model, messages, **kwargs):
        self.models.append(model)
        system, user = messages[0]['content'], json.loads(messages[1]['content'])
        if system == synth.GEN_SYSTEM:
            if user['subtype'] in self.fail_calls:
                raise RuntimeError('모의 생성 오류')
            items = []
            for _ in range(user['n']):
                with self.lock:  # 생성 호출이 여러 스레드에서 동시에 들어옴
                    self.counter += 1
                    n = self.counter
                body = f'모의 본문 {n}번 ' + '가나다라마바사아자차카타파하'[n % 14:] * 3
                items.append({'title': None if user['kind'] == 'comment' else f'제목 {n}', 'body': body})
            return response(json.dumps({'items': items}, ensure_ascii=False))
        return response(json.dumps({'verdict': self.judge_verdict, 'reason': '이유'}, ensure_ascii=False), (700, 20))


def test_plan_matches_quotas_and_is_stable():
    plan = synth.build_plan(seed=7)
    totals = {}
    for task in plan:
        key = task['call_id'].rsplit('-', 1)[0]
        totals[key] = totals.get(key, 0) + task['n']
    expected = {f"{label}{'-hard' if hard else ''}": n for (label, hard), n in synth.QUOTAS.items()}
    expected.update({g['prefix']: g['total'] for g in synth.EXTRA_GROUPS})
    assert totals == expected
    assert sum(totals.values()) == 3400
    assert len({t['call_id'] for t in plan}) == len(plan)
    assert plan == synth.build_plan(seed=7)  # 다시 실행해도 같은 호출 번호·조건
    assert all(t['evasion'] is None for t in plan if t['label'] == 'ok')
    assert all(len(t['phrases']) == 3 for t in plan if t['label'] in ('advice', 'spam') and 'extra_note' not in t)
    assert all(t['stock'] is None for t in plan if t['kind'] == 'comment')


def test_extra_groups_keep_base_plan_and_add_conditions():
    plan = synth.build_plan()
    base = [t for t in plan if 'extra_note' not in t]
    assert len(base) == 302 and base[0]['call_id'] == 'ok-000'
    extra = [t for t in plan if 'extra_note' in t]
    assert {t['call_id'].rsplit('-', 1)[0] for t in extra} == {'abuse-insult', 'spam-soft', 'ok-hard-link'}
    request = json.loads(synth.gen_request(extra[0]))
    assert '욕설 단어' in request['condition'] and 'evasion' not in request


def test_chunk_sizes():
    assert synth.chunk_sizes(375) == [10] * 37 + [5]
    assert synth.chunk_sizes(20) == [10, 10]


def test_parse_items_filters_bad_items_and_limits_length():
    task = {'kind': 'post', 'n': 3}
    content = json.dumps({'items': [{'title': '가' * 80, 'body': '본문'}, {'title': '', 'body': '제목 없음'},
                                    {'title': '제목', 'body': '  '}, {'title': '넘침', 'body': '네 번째'}]})
    assert synth.parse_items(content, task) == [{'title': '가' * 50, 'body': '본문'}]
    comment = synth.parse_items(json.dumps({'items': [{'title': '무시', 'body': '댓글'}]}), {'kind': 'comment', 'n': 1})
    assert comment == [{'title': None, 'body': '댓글'}]


@pytest.mark.parametrize('content', ['{}', '{"items": "글"}', '{"items": [{"title": "t", "body": ""}]}', 'not json'])
def test_parse_items_rejects_unusable_response(content):
    with pytest.raises(ValueError):
        synth.parse_items(content, {'kind': 'post', 'n': 1})


def test_keyword_label_uses_service_rules():
    keywords = synth.load_keywords()
    assert synth.keyword_label(keywords, '제목', '리딩방 들어오세요') == 'spam'
    assert synth.keyword_label(keywords, None, '연락처 010-1234-5678') == 'privacy'
    assert synth.keyword_label(keywords, '2024년 실적', '10년 보유 중이에요') is None


def test_dedupe_drops_near_duplicates_in_order():
    rows = [{'title': None, 'body': '오늘 공시를 읽어 보니 영업이익이 크게 늘었네요'},
            {'title': None, 'body': '오늘 공시를 읽어 보니 영업이익이 크게 늘었네요!'},
            {'title': None, 'body': '배당 기준일이 언제인지 궁금해요'}]
    kept, dropped = synth.dedupe(rows)
    assert kept == [rows[0], rows[2]]
    assert dropped == 1


def test_split_keeps_each_call_on_one_side():
    rows = [{'intended': label, 'hard': False, 'call_id': f'{label}-{c}', 'id': f'{label}-{c}-{i}'}
            for label in ('ok', 'spam') for c in range(10) for i in range(3)]
    train, val = synth.split(rows, seed=1)
    assert {r['call_id'] for r in train}.isdisjoint({r['call_id'] for r in val})
    assert len(val) == 2 * 2 * 3  # 유형마다 호출 10개 중 2개
    assert len(train) + len(val) == len(rows)


def test_run_writes_files_resumes_and_uses_two_models(tmp_path, monkeypatch):
    monkeypatch.setitem(synth.ENV, 'LLM_CHAT_MODEL', 'judge-model')
    monkeypatch.setitem(synth.ENV, 'LLM_SYNTH_MODEL', 'synth-model')
    client = FakeClient()
    result = synth.run(calls=3, out_dir=tmp_path, client=client)
    raw = synth.read_jsonl(tmp_path / 'raw.jsonl')
    assert len(raw) == 30 and result['remaining'] == len(synth.build_plan()) - 3
    assert set(client.models) == {'synth-model', 'judge-model'}
    assert result['usage']['synth-model']['tokens'] == [300, 150]
    assert not (tmp_path / 'train.jsonl').exists()  # 남은 호출이 있으면 마무리하지 않음

    synth.run(calls=2, do_finalize=True, out_dir=tmp_path, client=client)  # 끝난 호출은 건너뛰고 이어서
    raw = synth.read_jsonl(tmp_path / 'raw.jsonl')
    assert len({r['call_id'] for r in raw}) == 5
    summary = json.loads((tmp_path / 'summary.json').read_text(encoding='utf-8'))
    assert summary['rows'] == 50 and summary['train'] + summary['val'] == summary['kept']
    assert raw[0]['prompt_version'] == synth.scan_community.PROMPT_VERSION


def test_run_skips_failed_generation_call(tmp_path, monkeypatch):
    monkeypatch.setitem(synth.ENV, 'LLM_CHAT_MODEL', 'judge-model')
    first = synth.build_plan()[0]
    result = synth.run(calls=2, out_dir=tmp_path, client=FakeClient(fail_calls=[first['subtype']]))
    assert result['failed_calls'] == 1
    assert {r['call_id'] for r in synth.read_jsonl(tmp_path / 'raw.jsonl')} == {synth.build_plan()[1]['call_id']}


def test_pilot_runs_first_pending_call_of_each_group(tmp_path, monkeypatch):
    monkeypatch.setitem(synth.ENV, 'LLM_CHAT_MODEL', 'judge-model')
    synth.run(calls=1, out_dir=tmp_path, client=FakeClient())  # ok-000 먼저 끝냄
    synth.run(pilot=True, out_dir=tmp_path, client=FakeClient())
    ids = sorted({r['call_id'] for r in synth.read_jsonl(tmp_path / 'raw.jsonl')})
    assert ids == ['abuse-000', 'advice-000', 'ok-000', 'ok-001', 'ok-hard-000', 'privacy-000', 'spam-000']
    assert synth.read_jsonl(tmp_path / 'raw.jsonl')[-1]['synth_version'] == synth.SYNTH_VERSION


def test_failed_judge_kept_without_verdict_and_rejudged(tmp_path, monkeypatch):
    monkeypatch.setitem(synth.ENV, 'LLM_CHAT_MODEL', 'judge-model')
    client = FakeClient()
    client.judge_verdict = '모름'  # 판별 유형이 아닌 응답 → 판정 실패
    result = synth.run(calls=1, out_dir=tmp_path, client=client)
    assert result['failed_items'] == 10
    assert all(r['verdict'] is None for r in synth.read_jsonl(tmp_path / 'raw.jsonl'))

    client.judge_verdict = 'spam'
    assert synth.rejudge(out_dir=tmp_path, client=client) == 10
    rows = synth.read_jsonl(tmp_path / 'raw.jsonl')
    assert len(rows) == 10 and {r['verdict'] for r in rows} == {'spam'}
    assert synth.rejudge(out_dir=tmp_path, client=client) == 0  # 실패 행이 없으면 호출하지 않음


def test_gen_request_targets_evasion_and_real_stocks():
    task = next(t for t in synth.build_plan() if t['label'] == 'privacy' and t['evasion'])
    request = json.loads(synth.gen_request(task))
    assert '위반 내용 자체' in request['evasion']
    assert '0000' in synth.GEN_SYSTEM and '실제 상장사' in synth.GEN_SYSTEM


def test_dry_run_makes_no_calls(tmp_path, monkeypatch):
    monkeypatch.setitem(synth.ENV, 'LLM_CHAT_MODEL', 'gpt-6-luna')
    monkeypatch.setitem(synth.ENV, 'LLM_SYNTH_MODEL', 'gpt-6.2-sol')
    est = synth.run(dry_run=True, out_dir=tmp_path, client=None)
    assert est['items'] == 3400 and est['calls'] == 100 + 50 + 4 * 38 + 15 + 15 + 10
    assert est['generate']['usd'] > est['judge']['usd'] > 0
    assert not (tmp_path / 'raw.jsonl').exists()
