'''Alembic 0028 레슨 회차 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0028', ROOT / 'migrations' / 'versions' / '0028_lesson_rounds.py')
m0028 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0028)
SCHEMA = (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')


def test_revision_chain():
    assert (m0028.revision, m0028.down_revision) == ('0028', '0027')


def test_downgrade_deletes_repeats_before_restoring_key():
    '''2회차 이상 행이 남아 있으면 예전 기본 키를 만들 수 없음'''
    assert m0028.DOWNGRADE.index('DELETE FROM') < m0028.DOWNGRADE.index('ADD PRIMARY KEY (user_id, lesson_id)')


def test_schema_doc_matches():
    body = re.search(r'CREATE TABLE user_lesson_progress \((.*?)\n\);', SCHEMA, flags=re.S).group(1)
    assert re.search(r'round_no\s+SMALLINT\s+NOT NULL DEFAULT 1 CHECK \(round_no >= 1\)', body)
    assert 'PRIMARY KEY (user_id, lesson_id, round_no)' in body and 'PRIMARY KEY (user_id, lesson_id, round_no)' in m0028.UPGRADE
