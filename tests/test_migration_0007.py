'''Alembic 0007 애널리스트 의견 테이블 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0007', ROOT / 'migrations' / 'versions' / '0007_analyst_opinions.py')
m0007 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0007)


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
    assert (m0007.revision, m0007.down_revision) == ('0007', '0006')


def test_downgrade_drops_created_table():
    created = re.findall(r'^CREATE TABLE (\w+)', m0007.UPGRADE, flags=re.M)
    assert created == m0007.TABLES
    assert re.findall(r'^DROP TABLE IF EXISTS (\w+)', m0007.DOWNGRADE, flags=re.M) == list(reversed(created))


def test_schema_doc_matches_migration():
    '''docs/schema.sql의 정의와 열·제약·색인이 같아야 함'''
    schema = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
    assert columns(table_block(schema, 'raw_analyst_opinions')) == columns(table_block(m0007.UPGRADE, 'raw_analyst_opinions'))
    for name in re.findall(r'CONSTRAINT (\w+)', m0007.UPGRADE):
        assert f'CONSTRAINT {name} ' in schema, name
    for index in re.findall(r'CREATE INDEX (\w+) ON (.*);', m0007.UPGRADE):
        assert f'CREATE INDEX {index[0]} ON {index[1]};' in schema, index


def test_opinion_values_match_collector_mapping():
    '''CHECK의 표시 단계 값이 수집기 매핑 값과 같아야 함'''
    spec_c = importlib.util.spec_from_file_location('mirae_analyst', ROOT / 'pipeline' / 'collect' / 'mirae_analyst.py')
    mirae = importlib.util.module_from_spec(spec_c)
    spec_c.loader.exec_module(mirae)
    check = re.search(r'opinion IN \(([^)]*)\)', m0007.UPGRADE).group(1)
    allowed = set(re.findall(r"'([^']+)'", check))
    assert allowed == set(mirae.STOCK_OPINIONS.values()) | set(mirae.SECTOR_OPINIONS.values())
