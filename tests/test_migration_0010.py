'''Alembic 0010 애널리스트 요약본 한 줄 요약 열 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0010', ROOT / 'migrations' / 'versions' / '0010_analyst_headline.py')
m0010 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0010)


def test_revision_chain():
    assert (m0010.revision, m0010.down_revision) == ('0010', '0009')


def test_downgrade_drops_every_added_column():
    added = re.findall(r'ADD COLUMN (\w+)', m0010.UPGRADE)
    removed = re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0010.DOWNGRADE)
    assert added and sorted(added) == sorted(removed)


def test_schema_doc_has_same_column_definition():
    '''docs/schema.sql의 mart_analyst_summaries에 같은 열이 같은 정의로 있어야 함'''
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    for name, definition in re.findall(r'ADD COLUMN (\w+) ([^,;]+)', m0010.UPGRADE):
        assert re.search(rf'^\s+{name}\s+{re.escape(definition.strip())},', schema, flags=re.M), name
