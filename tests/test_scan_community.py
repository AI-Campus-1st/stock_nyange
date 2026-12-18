'''주기 DB 스캔(pipeline/llm/scan_community.py)의 욕설·개인정보 가림 규칙'''
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
spec = importlib.util.spec_from_file_location('scan_community', ROOT / 'pipeline' / 'llm' / 'scan_community.py')
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)


def client_answering(answer):
    '''chat.completions.create가 answer(dict)를 JSON으로 돌려주는 가짜 OpenAI 클라이언트'''
    reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(answer)))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: reply)))


def test_mask_kept_only_when_in_text():
    payload = {'title': '질문', 'body': '홍길동 010 번호 알려 줌'}
    answer = {'verdict': 'privacy', 'reason': '이름 노출', 'mask': ['홍길동', '없는 말', ' ', 3]}
    verdict, reason, mask = scan.judge(client_answering(answer), 'm', payload)
    assert (verdict, reason, mask) == ('privacy', '이름 노출', ('홍길동',))
    assert scan.status_of(verdict, mask) == 'flagged'


def test_status_without_mask():
    payload = {'body': '평범한 글'}
    for answer, status in (({'verdict': 'abuse', 'mask': ['욕']}, 'held'),        # 글에 없는 문구만 → 보류
                           ({'verdict': 'abuse', 'mask': 'not list'}, 'held'),
                           ({'verdict': 'ok', 'mask': ['평범한']}, 'visible'),    # 위반이 아니면 가리지 않음
                           ({'verdict': 'spam'}, 'held')):
        verdict, _, mask = scan.judge(client_answering(answer), 'm', payload)
        assert scan.status_of(verdict, mask) == status
        assert mask == () or verdict in ('abuse', 'privacy')
