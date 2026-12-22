'''레슨 자동 묶음 테스트: 6단계 순서, 1·2장 혼합, 3장 후순위 (pipeline/process/lessons.py)'''
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline' / 'process'))

from lessons import plan, word_order  # noqa: E402


def word(term, difficulty='하', level='하수', frequency=1, category='주식·시장'):
    return {'term': term, 'category': category, 'difficulty': difficulty, 'max_level': level, 'frequency': frequency}


def test_six_stage_order():
    stages = [(d, lv) for d in '하중상' for lv in ('하수', '중수')]
    words = [word(f'{d}{lv}', d, lv, frequency=i) for i, (d, lv) in enumerate(stages)]  # 뒤 단계일수록 빈도가 큼
    assert [w['term'] for w in sorted(reversed(words), key=word_order)] == [f'{d}{lv}' for d, lv in stages]


def test_frequency_then_name_within_stage():
    words = [word('나', frequency=None), word('다', frequency=5), word('가', frequency=5), word('라', frequency=9)]
    assert [w['term'] for w in sorted(words, key=word_order)] == ['라', '가', '다', '나']


def test_missing_difficulty_is_error():
    with pytest.raises(ValueError):
        word_order(word('가', difficulty=None))


def test_chapters_1_and_2_mixed_then_3():
    words = ([word(f'주{i}', '하' if i < 5 else '상', frequency=100 - i) for i in range(7)]
             + [word(f'금{i}', '중', category='금융·경제') for i in range(5)]
             + [word('공시', frequency=999, category='기업·공시')])
    lessons = plan(words)
    assert [(x['chapter_no'], x['seq'], len(x['words'])) for x in lessons] == [(1, 1, 5), (2, 2, 5), (1, 3, 2), (3, 1, 1)]
