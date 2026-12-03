'''용어 사전 CSV 파싱 테스트 (DB 없이 glossary_rows만 확인)'''
import csv
import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect' / 'load_raw.py'
spec = importlib.util.spec_from_file_location('load_raw', MODULE_PATH)
lr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lr)

HEADER = ['챕터', '분류', '하위 분류', '용어', '영문/약어', '쉬운 풀이', '주로 나오는 자료 (예시)', '자료 빈도']


def write_csv(path, rows):
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
    return path


def test_parses_row_and_blank_fields(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['3장 공시', '기업·공시', '공시 일반', '공시', 'Disclosure', ' 회사가 알리는 정보 ', '사업보고서', '12'],
        ['1', '주식·시장', '', 'PER', '', '주가 / 주당순이익', '', ''],
    ])
    rows = lr.glossary_rows(path)
    assert rows[0] == ('공시', '기업·공시', '공시 일반', 'Disclosure', '회사가 알리는 정보', '사업보고서', 12, None)
    assert rows[1] == ('PER', '주식·시장', None, None, '주가 / 주당순이익', None, None, None)


def test_same_term_in_two_categories_allowed(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['1', '주식·시장', '', '배당', '', '풀이1', '', ''],
        ['3', '기업·공시', '', '배당', '', '풀이2', '', ''],
    ])
    assert [(r[0], r[1]) for r in lr.glossary_rows(path)] == [('배당', '주식·시장'), ('배당', '기업·공시')]


def test_duplicate_key_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['1', '주식·시장', '', '배당', '', '풀이1', '', ''],
        ['1', '주식·시장', '', '배당', '', '풀이2', '', ''],
    ])
    with pytest.raises(ValueError, match='중복'):
        lr.glossary_rows(path)


def test_unknown_category_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [['1', '기타', '', '배당', '', '풀이', '', '']])
    with pytest.raises(ValueError, match='분류'):
        lr.glossary_rows(path)


def test_missing_explanation_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [['1', '주식·시장', '', '배당', '', '', '', '']])
    with pytest.raises(ValueError, match='쉬운 풀이'):
        lr.glossary_rows(path)


def test_shared_csv_is_valid():
    rows = lr.glossary_rows()
    assert len(rows) == 403


def write_level_csv(path, rows):
    '''`최고 수준` 칼럼을 추가한 CSV'''
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(HEADER + ['최고 수준'])
        w.writerows(rows)
    return path


def test_max_level_column_parsed(tmp_path):
    path = write_level_csv(tmp_path / 'g.csv', [
        ['1장 주식', '주식·시장', '', '상한가', '', '풀이', '', '', '하수'],
        ['3장 공시', '기업·공시', '', '유상증자', '', '풀이', '', '', '중수'],
        ['3장 공시', '기업·공시', '', '공시', '', '풀이', '', '', ''],
    ])
    assert [r[7] for r in lr.glossary_rows(path)] == ['하수', '중수', None]


def test_max_level_rejects_other_values(tmp_path):
    '''고수는 도전 자료 세트 적재에서만 지정하므로 CSV 값으로 받지 않음'''
    for value in ['고수', '초보']:
        path = write_level_csv(tmp_path / 'g.csv', [['1장 주식', '주식·시장', '', '상한가', '', '풀이', '', '', value]])
        with pytest.raises(ValueError, match='최고 수준'):
            lr.glossary_rows(path)


def test_chapter_rows(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['3장 공시', '기업·공시', '', '공시', '', '풀이', '', ''],
        ['1장 주식', '주식·시장', '', '상한가', '', '풀이', '', ''],
        ['1장 주식', '주식·시장', '', '하한가', '', '풀이', '', ''],
    ])
    assert lr.chapter_rows(path) == [(1, '주식'), (3, '공시')]


def test_chapter_format_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [['1', '주식·시장', '', '상한가', '', '풀이', '', '']])
    with pytest.raises(ValueError, match='형식'):
        lr.chapter_rows(path)


def test_chapter_with_two_titles_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['1장 주식', '주식·시장', '', '상한가', '', '풀이', '', ''],
        ['1장 증권', '주식·시장', '', '하한가', '', '풀이', '', ''],
    ])
    with pytest.raises(ValueError, match='이름'):
        lr.chapter_rows(path)


def test_chapter_with_two_categories_rejected(tmp_path):
    path = write_csv(tmp_path / 'g.csv', [
        ['1장 주식', '주식·시장', '', '상한가', '', '풀이', '', ''],
        ['1장 주식', '금융·경제', '', '환율', '', '풀이', '', ''],
    ])
    with pytest.raises(ValueError, match='분류'):
        lr.chapter_rows(path)


def test_shared_csv_chapters():
    assert lr.chapter_rows() == [(1, '주식'), (2, '금융'), (3, '공시')]
