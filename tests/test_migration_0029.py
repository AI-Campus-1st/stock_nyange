'''Alembic 0029 도전 세트 여부 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0029', ROOT / 'migrations' / 'versions' / '0029_glossary_has_challenge.py')
m0029 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0029)
SCHEMA = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')


def test_revision_chain():
    assert (m0029.revision, m0029.down_revision) == ('0029', '0028')


def test_high_level_moves_around_check_change():
    '''고수 행이 남아 있으면 새 CHECK를 만들 수 없고, 되돌릴 때는 CHECK를 넓힌 뒤에 고수로 바꿔야 함'''
    up, down = m0029.UPGRADE, m0029.DOWNGRADE
    assert up.index('SET has_challenge = TRUE') < up.index("CHECK (max_level IN ('하수', '중수'))")
    assert (down.index("CHECK (max_level IN ('하수', '중수', '고수'))") < down.index("SET max_level = '고수'")
            < down.index('DROP COLUMN IF EXISTS has_challenge'))


def test_schema_doc_matches():
    body = re.search(r'CREATE TABLE glossary \((.*?)\n\);', SCHEMA, flags=re.S).group(1)
    assert "CONSTRAINT ck_glossary_max_level CHECK (max_level IN ('하수', '중수'))" in body
    assert re.search(r'has_challenge\s+BOOLEAN\s+NOT NULL DEFAULT FALSE', body)
