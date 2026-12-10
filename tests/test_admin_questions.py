'''관리자 웹 문항 출제 상태 판정 테스트 (백엔드 출제 조건과 같은 기준)'''
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import db  # noqa: E402


def row(purpose='word', reviewed=False, paused=False, auto_check=None):
    return {'purpose': purpose, 'reviewed': reviewed, 'paused': paused, 'auto_check': auto_check}


@pytest.mark.parametrize('q, expected', [
    (row(reviewed=True), 'reviewed'),
    (row(reviewed=True, paused=True), 'paused'),
    (row(), 'waiting'),
    (row('custom', auto_check={'errors': []}), 'auto'),  # 검수 전 맞춤 문항도 자동 검사 통과면 출제 중
    (row('custom', auto_check={'errors': []}, paused=True), 'paused'),
    (row('custom', auto_check={'errors': ['보기 중복']}), 'waiting'),
    (row('custom'), 'waiting'),
    (row('challenge', auto_check={'errors': []}), 'waiting'),  # 자동 검사 출제는 맞춤 문항만
])
def test_serving_state(q, expected):
    assert db.serving_state(q) == expected
