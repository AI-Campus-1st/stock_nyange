'''Alembic 0002 관리자 웹 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0002', ROOT / 'migrations' / 'versions' / '0002_admin_web.py')
m0002 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0002)


def test_revision_chain():
    assert (m0002.revision, m0002.down_revision) == ('0002', '0001')


def test_downgrade_drops_every_created_table_in_reverse():
    created = re.findall(r'^CREATE TABLE (\w+)', m0002.UPGRADE, flags=re.M)
    dropped = re.findall(r'^DROP TABLE IF EXISTS (\w+)', m0002.DOWNGRADE, flags=re.M)
    assert created == m0002.TABLES
    assert dropped == list(reversed(created))


def test_downgrade_drops_added_user_columns():
    added = re.findall(r'ADD COLUMN (\w+)', m0002.UPGRADE)
    removed = re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0002.DOWNGRADE)
    assert sorted(added) == sorted(removed)


def test_schema_doc_has_same_tables():
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    for table in m0002.TABLES:
        assert f'CREATE TABLE {table} (' in schema
    for column in re.findall(r'ADD COLUMN (\w+)', m0002.UPGRADE):
        assert re.search(rf'^\s+{column}\s', schema, flags=re.M), column
