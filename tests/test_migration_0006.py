'''Alembic 0006 도전 자료 세트 칼럼 보완 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0006', ROOT / 'migrations' / 'versions' / '0006_challenge_sets.py')
m0006 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0006)

EXPECTED_COLUMNS = [
    'set_key', 'title', 'category', 'subcategory', 'passage_format', 'source_key', 'source_title',
    'publisher', 'published_at', 'generator', 'auto_check',
]


def challenge_sets_block():
    '''docs/schema.sql에서 learn_challenge_sets 정의 부분만 잘라냄 (다른 테이블의 같은 이름 열과 구분)'''
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    match = re.search(r'^CREATE TABLE learn_challenge_sets \((.*?)^\);', schema, flags=re.M | re.S)
    assert match, 'learn_challenge_sets 정의 없음'
    return match.group(1)


def test_revision_chain():
    assert (m0006.revision, m0006.down_revision) == ('0006', '0005')


def test_added_columns_match_plan():
    '''계획서 7장 '스키마 보완' 표의 칼럼과 같아야 함'''
    assert re.findall(r'ADD COLUMN (\w+)', m0006.UPGRADE) == EXPECTED_COLUMNS


def test_downgrade_drops_every_added_column_in_reverse():
    added = re.findall(r'ADD COLUMN (\w+)', m0006.UPGRADE)
    removed = re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0006.DOWNGRADE)
    assert added and removed == list(reversed(added))


def test_downgrade_drops_every_added_constraint_in_reverse():
    added = re.findall(r'ADD CONSTRAINT (\w+)', m0006.UPGRADE)
    removed = re.findall(r'DROP CONSTRAINT IF EXISTS (\w+)', m0006.DOWNGRADE)
    assert added and removed == list(reversed(added))


def test_downgrade_drops_constraints_before_columns():
    assert m0006.DOWNGRADE.index('DROP CONSTRAINT') < m0006.DOWNGRADE.index('DROP COLUMN')


def test_schema_doc_has_same_columns_and_constraints():
    '''docs/schema.sql의 learn_challenge_sets 정의에도 같은 열과 같은 이름의 제약이 있어야 함'''
    block = challenge_sets_block()
    for column in re.findall(r'ADD COLUMN (\w+)', m0006.UPGRADE):
        assert re.search(rf'^\s+{column}\s', block, flags=re.M), column
    for constraint in re.findall(r'ADD CONSTRAINT (\w+)', m0006.UPGRADE):
        assert f'CONSTRAINT {constraint} ' in block, constraint


def test_schema_doc_has_same_column_types():
    '''열 자료형·NOT NULL·기본값이 마이그레이션과 docs/schema.sql에서 같아야 함 (주석과 이름 붙은 UNIQUE 제약은 비교에서 제외)'''
    block = challenge_sets_block()
    for column, definition in re.findall(r'ADD COLUMN (\w+) ([^,;]+)', m0006.UPGRADE):
        line = re.search(rf'^\s+{column}\s+(.*)$', block, flags=re.M).group(1)
        line = line.split('--')[0].strip().rstrip(',')
        line = re.sub(r'\s*CONSTRAINT \w+ UNIQUE', '', line)
        assert ' '.join(line.split()) == ' '.join(definition.split()), column


def test_schema_doc_has_same_check_values():
    '''CHECK 값 목록이 마이그레이션과 docs/schema.sql에서 같아야 함'''
    block = challenge_sets_block()
    for check in ["passage_format IN ('text', 'list')", "source_type IN ('disclosure', 'press')"]:
        assert check in m0006.UPGRADE, check
        assert check in block, check
