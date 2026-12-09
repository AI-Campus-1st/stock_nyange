'''관리자 웹 비밀번호·임시 비밀번호·용어 검증 테스트'''
import csv
import io
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import glossary, security  # noqa: E402


def test_hash_and_verify():
    h = security.hash_password('correct horse 1')
    assert h.startswith('$argon2id$')
    assert security.verify_password(h, 'correct horse 1')
    assert not security.verify_password(h, 'wrong')
    assert not security.verify_password('not-a-hash', 'x')


def test_temp_password_rules():
    seen = set()
    for _ in range(200):
        p = security.generate_temp_password()
        assert len(p) == security.TEMP_PASSWORD_LENGTH
        assert not set(p) & set('0O1lI')
        assert any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p)
        seen.add(p)
    assert len(seen) == 200


def test_temp_password_expiry():
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert security.temp_password_expiry(now) == now + timedelta(hours=24)


@pytest.mark.parametrize('pw, pw2, ok', [
    ('abcdefgh12', 'abcdefgh12', True),
    ('short1', 'short1', False),
    ('onlyletters', 'onlyletters', False),
    ('1234567890', '1234567890', False),
    ('abcdefgh12', 'abcdefgh13', False),
])
def test_admin_password_policy(pw, pw2, ok):
    assert (security.admin_password_problem(pw, pw2) is None) is ok


def test_lock_after_limit():
    assert not security.is_locked(security.LOGIN_FAIL_LIMIT - 1)
    assert security.is_locked(security.LOGIN_FAIL_LIMIT)


def test_validate_word_ok_and_clean():
    w = glossary.validate_word({'term': ' 거래정지 ', 'category': '기업·공시', 'subcategory': '', 'english': 'Trading Halt',
                                'explanation': ' 매매를 멈추는 것 ', 'source_hint': None, 'frequency': '12'})
    assert w == {'term': '거래정지', 'category': '기업·공시', 'subcategory': None, 'english': 'Trading Halt',
                 'explanation': '매매를 멈추는 것', 'source_hint': None, 'frequency': 12}


def test_validate_word_problems():
    with pytest.raises(ValueError) as e:
        glossary.validate_word({'term': '', 'category': '기타', 'explanation': '', 'frequency': '-1', 'english': 'x' * 121})
    problems = e.value.args[0]
    assert len(problems) == 5


def test_csv_export_matches_shared_columns():
    root = Path(__file__).resolve().parents[1]
    with open(root / 'shared' / 'glossary_terms.csv', encoding='utf-8-sig', newline='') as f:
        shared_header = next(csv.reader(f))
    text = glossary.to_csv([{'term': '공시', 'category': '기업·공시', 'subcategory': '공시 제도', 'english': 'Disclosure',
                             'explanation': '회사가 알리는 정보', 'source_hint': '전 공시', 'frequency': None},
                            {'term': '매수', 'category': '주식·시장', 'subcategory': None, 'english': None,
                             'explanation': '주식을 사는 것', 'source_hint': None, 'frequency': 3, 'max_level': '하수'}])
    rows = list(csv.reader(io.StringIO(text.lstrip('﻿'))))
    assert rows[0] == shared_header
    assert rows[1][:4] == ['1장 주식', '주식·시장', '', '매수'] and rows[1][7:] == ['3', '하수']
    assert rows[2][8] == ''
    assert rows[2][:4] == ['3장 공시', '기업·공시', '공시 제도', '공시']
