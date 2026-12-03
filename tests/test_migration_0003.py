'''Alembic 0003 문항 체계 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0003', ROOT / 'migrations' / 'versions' / '0003_question_levels.py')
m0003 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0003)


def test_revision_chain():
    assert (m0003.revision, m0003.down_revision) == ('0003', '0002')


def test_downgrade_drops_every_added_column():
    added = re.findall(r'ADD COLUMN (\w+)', m0003.UPGRADE)
    removed = re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0003.DOWNGRADE)
    assert added and sorted(added) == sorted(removed)


def test_downgrade_drops_every_added_constraint():
    added = re.findall(r'ADD CONSTRAINT (\w+)', m0003.UPGRADE)
    removed = re.findall(r'DROP CONSTRAINT IF EXISTS (\w+)', m0003.DOWNGRADE)
    assert added and sorted(added) == sorted(removed)


def test_schema_doc_has_same_columns_and_constraints():
    '''docs/schema.sql에도 같은 열과 같은 이름의 제약이 있어야 함'''
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    for column in re.findall(r'ADD COLUMN (\w+)', m0003.UPGRADE):
        assert re.search(rf'^\s+{column}\s', schema, flags=re.M), column
    for constraint in re.findall(r'ADD CONSTRAINT (\w+)', m0003.UPGRADE):
        assert f'CONSTRAINT {constraint} ' in schema, constraint


def test_level_values_match_quiz_doc():
    '''문항 난이도 값은 docs/quiz/quiz.md의 하수 / 중수 / 고수와 같아야 함'''
    quiz = (ROOT / 'docs' / 'quiz' / 'quiz.md').read_text(encoding='utf-8')
    assert '| 구분 | 하수 | 중수 | 고수 |' in quiz
    assert m0003.UPGRADE.count("IN ('하수', '중수', '고수')") == 2
