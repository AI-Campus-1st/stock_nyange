'''Alembic 초기 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ROOT / 'migrations' / 'versions'

spec = importlib.util.spec_from_file_location('m0001', VERSIONS / '0001_initial_schema.py')
m0001 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0001)


def created_tables(sql):
    return re.findall(r'^CREATE TABLE (\w+)', sql, flags=re.M)


def test_downgrade_drops_every_created_table():
    sql = m0001.SQL_PATH.read_text(encoding='utf-8')
    tables = created_tables(sql)
    assert len(tables) == 46
    assert sorted(m0001.TABLES) == sorted(tables)


def test_downgrade_order_is_reverse_of_creation():
    tables = created_tables(m0001.SQL_PATH.read_text(encoding='utf-8'))
    assert m0001.TABLES == list(reversed(tables))


def test_first_revision_has_no_parent():
    assert (m0001.revision, m0001.down_revision) == ('0001', None)
