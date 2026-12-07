'''Alembic 0009 애널리스트 요약본 테이블 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0009', ROOT / 'migrations' / 'versions' / '0009_analyst_summaries.py')
m0009 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0009)

def table_block(sql, table):
    match = re.search(rf'^CREATE TABLE {table} \((.*?)^\);', sql, flags=re.M | re.S)
    assert match, f'{table} 정의 없음'
    return match.group(1)

def columns(block):
    '''열 이름과 정의(주석 제거, 공백 정리). 제약·기본 키 줄은 제외'''
    result = {}
    for line in block.splitlines():
        line = line.split('--')[0].strip().rstrip(',')
        m = re.match(r'^([a-z_]+)\s+(.*)$', line)
        if m and m.group(1) not in ('constraint', 'primary'):
            result[m.group(1)] = ' '.join(m.group(2).split())
    return result

def test_revision_chain():
    assert (m0009.revision, m0009.down_revision) == ('0009', '0008')

def test_downgrade_drops_created_table():
    created = re.findall(r'^CREATE TABLE (\w+)', m0009.UPGRADE, flags=re.M)
    assert created == m0009.TABLES
    assert re.findall(r'^DROP TABLE IF EXISTS (\w+)', m0009.DOWNGRADE, flags=re.M) == list(reversed(created))

def test_schema_doc_matches_migration():
    '''docs/schema.sql의 정의와 열·제약·색인이 같아야 함'''
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    assert columns(table_block(schema, 'mart_analyst_summaries')) == columns(table_block(m0009.UPGRADE, 'mart_analyst_summaries'))
    for name in re.findall(r'CONSTRAINT (\w+)', m0009.UPGRADE):
        assert f'CONSTRAINT {name} ' in schema, name
    for index in re.findall(r'CREATE INDEX (\w+) ON (.*);', m0009.UPGRADE):
        assert f'CREATE INDEX {index[0]} ON {index[1]};' in schema, index
