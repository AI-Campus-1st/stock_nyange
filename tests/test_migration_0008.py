'''Alembic 0008 공시 라벨 검수 열 마이그레이션과 전체 마이그레이션·docs/schema.sql 열 일치 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ROOT / 'migrations' / 'versions'


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m0008 = load(VERSIONS / '0008_disclosure_label_review.py')


def table_columns(sql):
    '''CREATE TABLE마다 열 이름 집합. 제약·기본 키 줄과 주석은 제외'''
    tables = {}
    for name, body in re.findall(r'^CREATE TABLE (?:IF NOT EXISTS )?(\w+) \((.*?)^\);', sql, flags=re.M | re.S):
        cols = set()
        for line in body.splitlines():
            m = re.match(r'^([a-z_][a-z0-9_]*)\s', line.split('--')[0].strip() + ' ')
            if m and m.group(1) not in ('constraint', 'primary', 'unique', 'check', 'foreign'):
                cols.add(m.group(1))
        tables[name] = cols
    return tables


def test_revision_chain():
    assert (m0008.revision, m0008.down_revision) == ('0008', '0007')


def test_downgrade_drops_every_added_column():
    added = re.findall(r'ADD COLUMN (\w+)', m0008.UPGRADE)
    assert added and sorted(added) == sorted(re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0008.DOWNGRADE))


def test_migrations_build_same_columns_as_schema_doc():
    '''0001 SQL + 이후 마이그레이션의 CREATE TABLE·ADD COLUMN 누적 결과가 docs/schema.sql과 테이블·열 모두 같아야 함'''
    built = table_columns((VERSIONS / '0001_initial_schema.sql').read_text(encoding='utf-8'))
    for path in sorted(VERSIONS.glob('0*.py'))[1:]:
        upgrade = load(path).UPGRADE
        built.update(table_columns(upgrade))
        for table, body in re.findall(r'ALTER TABLE (\w+)(.*?);', upgrade, flags=re.S):
            built[table] |= set(re.findall(r'ADD COLUMN (?:IF NOT EXISTS )?(\w+)', body))
    schema = table_columns((ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8'))
    assert built == schema
