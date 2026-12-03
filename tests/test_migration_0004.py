'''Alembic 0004 용례 후보 풀 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0004', ROOT / 'migrations' / 'versions' / '0004_term_examples.py')
m0004 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0004)


def test_revision_chain():
    assert (m0004.revision, m0004.down_revision) == ('0004', '0003')


def test_downgrade_drops_every_created_table_in_reverse():
    created = re.findall(r'^CREATE TABLE (\w+)', m0004.UPGRADE, flags=re.M)
    dropped = re.findall(r'^DROP TABLE IF EXISTS (\w+)', m0004.DOWNGRADE, flags=re.M)
    assert created == m0004.TABLES
    assert dropped == list(reversed(created))


def test_schema_doc_has_same_tables_and_constraints():
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    for table in m0004.TABLES:
        assert f'CREATE TABLE {table} (' in schema
    for name in re.findall(r'CONSTRAINT (\w+)', m0004.UPGRADE):
        assert f'CONSTRAINT {name} ' in schema, name
    for index in re.findall(r'CREATE INDEX (\w+)', m0004.UPGRADE):
        assert f'CREATE INDEX {index} ' in schema, index
