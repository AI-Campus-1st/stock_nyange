'''Alembic 0011 실데이터 문항 입력 데이터 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0011', ROOT / 'migrations' / 'versions' / '0011_realdata_inputs.py')
m0011 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0011)
SCHEMA = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')


def test_revision_chain():
    assert (m0011.revision, m0011.down_revision) == ('0011', '0010')


def test_downgrade_reverts_every_change():
    assert sorted(re.findall(r'ADD COLUMN (\w+)', m0011.UPGRADE)) == sorted(re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0011.DOWNGRADE))
    assert re.findall(r'ADD CONSTRAINT (\w+)', m0011.UPGRADE) == re.findall(r'DROP CONSTRAINT IF EXISTS (\w+)', m0011.DOWNGRADE)
    assert re.findall(r'CREATE TABLE (\w+)', m0011.UPGRADE) == re.findall(r'DROP TABLE IF EXISTS (\w+)', m0011.DOWNGRADE)


def test_schema_doc_matches():
    '''docs/schema.sql에 같은 열·제약·테이블이 같은 정의로 있어야 함'''
    for name, definition in re.findall(r'ADD COLUMN (\w+) ([^,;]+)', m0011.UPGRADE):
        assert re.search(rf'^\s+{name}\s+{re.escape(definition.strip())},', SCHEMA, flags=re.M), name
    assert 'ck_mart_disclosure_labels_use_type' in SCHEMA
    table = re.search(r'CREATE TABLE mart_price_adjust_events \((.*?)\n\);', m0011.UPGRADE, flags=re.S).group(1)
    flat = [re.sub(r'\s+', ' ', line).strip() for line in SCHEMA.splitlines()]  # 정렬용 공백 차이는 무시
    for line in table.strip().splitlines():
        assert re.sub(r'\s+', ' ', line).strip() in flat, line.strip()
