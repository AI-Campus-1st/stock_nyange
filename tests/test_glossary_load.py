'''용어 사전 CSV 파싱 테스트 (DB 없이 glossary_rows만 확인)'''
import csv
import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect' / 'load_raw.py'
spec = importlib.util.spec_from_file_location('load_raw', MODULE_PATH)
lr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lr)

HEADER = ['챕터', '분류', '하위 분류', '용어', '영문/약어', '쉬운 풀이', '주로 나오는 자료 (예시)', '기존 사전 수록', '자료 빈도']


def write_csv(path, rows):
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
    return path


def test_parses_row_and_blank_fields(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['3', '기업·공시', '공시 일반', '공시', 'Disclosure', ' 회사가 알리는 정보 ', '사업보고서', 'O', '12'],
        ['1', '주식·시장', '', 'PER', '', '주가 / 주당순이익', '', '', ''],
    ])
    rows = lr.glossary_rows(path)
    assert rows[0] == ('공시', '기업·공시', '공시 일반', 'Disclosure', '회사가 알리는 정보', '사업보고서', 12)
    assert rows[1] == ('PER', '주식·시장', None, None, '주가 / 주당순이익', None, None)


def test_same_term_in_two_categories_allowed(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['1', '주식·시장', '', '배당', '', '풀이1', '', '', ''],
        ['3', '기업·공시', '', '배당', '', '풀이2', '', '', ''],
    ])
    assert [(r[0], r[1]) for r in lr.glossary_rows(path)] == [('배당', '주식·시장'), ('배당', '기업·공시')]


def test_duplicate_key_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['1', '주식·시장', '', '배당', '', '풀이1', '', '', ''],
        ['1', '주식·시장', '', '배당', '', '풀이2', '', '', ''],
    ])
    with pytest.raises(ValueError, match='중복'):
        lr.glossary_rows(path)


def test_unknown_category_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [['1', '기타', '', '배당', '', '풀이', '', '', '']])
    with pytest.raises(ValueError, match='분류'):
        lr.glossary_rows(path)


def test_missing_explanation_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [['1', '주식·시장', '', '배당', '', '', '', '', '']])
    with pytest.raises(ValueError, match='쉬운 풀이'):
        lr.glossary_rows(path)


def test_shared_csv_is_valid():
    rows = lr.glossary_rows()
    assert len(rows) == 403
