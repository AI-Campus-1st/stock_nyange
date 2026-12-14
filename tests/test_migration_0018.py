'''Alembic 0018 검수 결과·메모 열 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0018', ROOT / 'migrations' / 'versions' / '0018_review_result_note.py')
m0018 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0018)
SCHEMA = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')
TABLES = ('learn_questions', 'learn_challenge_sets')


def test_revision_chain():
    assert (m0018.revision, m0018.down_revision) == ('0018', '0017')


def test_both_tables_get_columns_and_constraint():
    for table in TABLES:
        block = re.search(rf'ALTER TABLE {table}\s+ADD COLUMN.*?;', m0018.UPGRADE, flags=re.S).group(0)
        assert 'review_result VARCHAR(10)' in block and 'review_note TEXT' in block
        assert f"ck_{table}_review_result CHECK (review_result IN ('pass', 'revise', 'discard'))" in m0018.UPGRADE


def test_downgrade_reverts_every_change():
    assert sorted(re.findall(r'ADD COLUMN (\w+)', m0018.UPGRADE)) == sorted(re.findall(r'DROP COLUMN IF EXISTS (\w+)', m0018.DOWNGRADE))
    assert sorted(re.findall(r'ADD CONSTRAINT (\w+)', m0018.UPGRADE)) == sorted(re.findall(r'DROP CONSTRAINT IF EXISTS (\w+)', m0018.DOWNGRADE))


def test_schema_doc_matches():
    '''docs/schema.sql의 두 테이블에 같은 열과 같은 CHECK 제약이 있어야 함'''
    for table in TABLES:
        body = re.search(rf'CREATE TABLE {table} \((.*?)\n\);', SCHEMA, flags=re.S).group(1)
        assert re.search(rf"^\s+review_result\s+VARCHAR\(10\)\s+CONSTRAINT ck_{table}_review_result "
                         r"CHECK \(review_result IN \('pass', 'revise', 'discard'\)\),", body, flags=re.M), table
        assert re.search(r'^\s+review_note\s+TEXT,', body, flags=re.M), table
