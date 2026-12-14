'''관리자 웹 문항 출제 상태 판정 테스트 (백엔드 출제 조건과 같은 기준)'''
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import db  # noqa: E402


def row(purpose='word', reviewed=False, paused=False):
    return {'purpose': purpose, 'reviewed': reviewed, 'paused': paused}


@pytest.mark.parametrize('q, expected', [
    (row(reviewed=True), 'reviewed'),
    (row(reviewed=True, paused=True), 'paused'),
    (row(), 'waiting'),
    (row('challenge', reviewed=True), 'reviewed'),
    (row('challenge', reviewed=True, paused=True), 'paused'),
    (row('challenge'), 'waiting'),
])
def test_serving_state(q, expected):
    assert db.serving_state(q) == expected
