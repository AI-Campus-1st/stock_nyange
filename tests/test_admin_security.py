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


T0 = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


def at(*minutes):
    return [T0 + timedelta(minutes=m) for m in minutes]


@pytest.mark.parametrize('failures, now_min, remaining_min', [
    (at(0, 1, 2, 3), 4, None),                  # 4회: 잠기지 않음
    (at(0, 1, 2, 3, 4), 4, 15),                 # 5번째 실패 시각부터 15분
    (at(0, 1, 2, 3, 4), 18, 1),
    (at(0, 1, 2, 3, 4), 19, None),              # 5번째 실패 + 15분에 풀림
    (at(0, 14, 14, 14, 14), 15.5, 13.5),        # 가장 오래된 실패가 15분을 넘겨도 잠금 유지 (#403)
    (at(0, 14, 14, 14, 14), 29, None),
    (at(0, 1, 2, 3, 15.5), 16, None),           # 5회가 15분 안에 들지 않음
    (at(0, 1, 2, 3, 4, 20, 21, 22, 23), 24, None),  # 잠금이 끝난 뒤 실패는 새로 5회를 채워야 잠김
    (at(0, 1, 2, 3, 4, 20, 21, 22, 23, 24), 24, 15),
])
def test_lock_remaining(failures, now_min, remaining_min):
    remaining = security.lock_remaining(failures, T0 + timedelta(minutes=now_min))
    assert remaining == (None if remaining_min is None else timedelta(minutes=remaining_min))


@pytest.mark.parametrize('seconds, minutes', [(30, 1), (60, 1), (61, 2), (13.5 * 60, 14), (15 * 60, 15)])
def test_lock_message_rounds_up(seconds, minutes):
    assert security.lock_message(timedelta(seconds=seconds)) == f'로그인 실패가 많아 잠겼어요. {minutes}분 뒤에 다시 시도해 주세요'


def test_validate_word_ok_and_clean():
    w = glossary.validate_word({'term': ' 거래정지 ', 'category': '기업·공시', 'subcategory': '', 'english': 'Trading Halt',
                                'explanation': ' 매매를 멈추는 것 ', 'source_hint': None, 'frequency': '12', 'difficulty': '하',
                                'max_level': '중수'})
    assert w == {'term': '거래정지', 'category': '기업·공시', 'subcategory': None, 'english': 'Trading Halt',
                 'explanation': '매매를 멈추는 것', 'source_hint': None, 'frequency': 12, 'source': None, 'quiz_target': True,
                 'difficulty': '하', 'max_level': '중수'}


def test_validate_word_source_and_quiz_target():
    '''출제 대상이 아니면 용어 난이도는 비우고, 최고 수준은 유지'''
    w = glossary.validate_word({'term': '통화승수', 'category': '금융·경제', 'explanation': '풀이',
                                'source': ' 한국은행 경제금융용어 800선 (LLM 수정) ', 'quiz_target': False, 'difficulty': '중',
                                'max_level': '중수'})
    assert (w['source'], w['quiz_target']) == ('한국은행 경제금융용어 800선 (LLM 수정)', False)
    assert (w['difficulty'], w['max_level']) == (None, '중수')


@pytest.mark.parametrize('difficulty, max_level', [(None, None), ('하', None), (None, '하수'), ('쉬움', '하수'), ('하', '고수')])
def test_quiz_target_needs_difficulty_and_max_level(difficulty, max_level):
    with pytest.raises(ValueError) as e:
        glossary.validate_word({'term': '블록체인', 'category': '금융·경제', 'explanation': '풀이', 'quiz_target': True,
                                'difficulty': difficulty, 'max_level': max_level})
    assert e.value.args[0] == ['출제 대상이면 용어 난이도와 최고 수준을 모두 골라 주세요']


def test_validate_word_problems():
    with pytest.raises(ValueError) as e:
        glossary.validate_word({'term': '', 'category': '기타', 'explanation': '', 'frequency': '-1', 'english': 'x' * 121})
    problems = e.value.args[0]
    assert len(problems) == 6


def test_csv_export_matches_shared_columns():
    root = Path(__file__).resolve().parents[1]
    with open(root / 'shared' / 'glossary_terms.csv', encoding='utf-8-sig', newline='') as f:
        shared_header = next(csv.reader(f))
    text = glossary.to_csv([{'term': '공시', 'category': '기업·공시', 'subcategory': '공시 제도', 'english': 'Disclosure',
                             'explanation': '회사가 알리는 정보', 'source_hint': '전 공시', 'frequency': None},
                            {'term': '매수', 'category': '주식·시장', 'subcategory': None, 'english': None,
                             'explanation': '주식을 사는 것', 'source_hint': None, 'frequency': 3, 'max_level': '하수',
                             'source': '재정경제부 시사경제용어사전 (LLM 수정)', 'quiz_target': False,
                             'difficulty': '하'}])
    rows = list(csv.reader(io.StringIO(text.lstrip('﻿'))))
    assert rows[0] == shared_header
    assert rows[1][:4] == ['1장 주식', '주식·시장', '', '매수']
    assert rows[1][7:] == ['3', '하수', '재정경제부 시사경제용어사전 (LLM 수정)', 'F', '하']
    assert rows[2][8:] == ['', '', 'T', '']
    assert rows[2][:4] == ['3장 공시', '기업·공시', '공시 제도', '공시']


def test_csv_export_is_readable_by_loader(tmp_path):
    '''관리자 웹에서 저장한 용어의 CSV를 load_raw.py glossary_rows가 그대로 읽고, 고를 수 있는 값도 서로 같음'''
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pipeline.collect import load_raw as lr
    form = {'category': '금융·경제', 'explanation': '풀이', 'difficulty': '중', 'max_level': '중수'}
    words = [glossary.validate_word({**form, 'term': '블록체인', 'quiz_target': True}),
             glossary.validate_word({**form, 'term': '통화승수', 'quiz_target': False})]
    path = tmp_path / 'glossary_terms.csv'
    path.write_bytes(glossary.to_csv(words).encode('utf-8'))
    # (용어, 최고 수준, 출제 대상, 용어 난이도)
    assert [(r[0], r[7], r[9], r[10]) for r in lr.glossary_rows(path)] == [('블록체인', '중수', True, '중'),
                                                                          ('통화승수', '중수', False, None)]
    assert (set(glossary.DIFFICULTIES), set(glossary.MAX_LEVELS)) == (lr.GLOSSARY_DIFFICULTIES, lr.GLOSSARY_LEVELS)


def test_csv_export_with_challenge_terms_keeps_source(tmp_path):
    '''도전 세트 선수 용어(고수)가 있어도 내려받은 CSV는 원본과 값이 같고 단어 문항 검사를 통과함'''
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pipeline.collect import load_raw as lr
    from pipeline.process import challenge_sets as cs
    from pipeline.process import word_questions as wq
    prereq = {(p['term'], p['category']) for _, _, s in cs.read_sets() for q in s['questions'] for p in q['prereq']}
    keys = ('term', 'category', 'subcategory', 'english', 'explanation', 'source_hint', 'frequency', 'max_level', 'source',
            'quiz_target', 'difficulty')
    source = lr.glossary_rows()
    rows = [dict(zip(keys, r)) | {'has_challenge': r[:2] in prereq} for r in source]
    path = tmp_path / 'glossary_terms.csv'
    path.write_bytes(glossary.to_csv(rows).encode('utf-8'))
    assert prereq and sorted(lr.glossary_rows(path)[i][:2] for i in range(len(source))) == sorted(r[:2] for r in source)
    assert {r[:2]: r for r in lr.glossary_rows(path)} == {r[:2]: r for r in source}
    assert wq.check_all(wq.read_questions(), wq.read_glossary(path))[1] == []
