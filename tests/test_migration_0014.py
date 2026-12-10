'''Alembic 0014 벡터 인덱스 재생성 마이그레이션 정합성 테스트 (DB 없이 파일 내용만 확인)'''
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m0014', ROOT / 'migrations' / 'versions' / '0014_rebuild_public_docs_embedding_index.py')
m0014 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m0014)


def test_revision_chain():
    assert (m0014.revision, m0014.down_revision) == ('0014', '0013')


def test_reindex_is_concurrent_and_index_exists_in_schema():
    '''검색을 멈추지 않는 CONCURRENTLY 재생성이고, 대상 인덱스가 docs/schema.sql에 정의돼 있어야 함'''
    assert f'REINDEX INDEX CONCURRENTLY {m0014.INDEX}' in m0014.UPGRADE
    assert m0014.UPGRADE.index(f'DROP INDEX CONCURRENTLY IF EXISTS {m0014.INDEX}_ccnew') < m0014.UPGRADE.index(f'REINDEX INDEX CONCURRENTLY {m0014.INDEX}')
    assert m0014.INDEX in (ROOT / 'docs' / 'schema.sql').read_text(encoding='utf-8')


def test_statements_split_one_by_one():
    '''CONCURRENTLY는 트랜잭션 밖에서 한 문장씩 실행해야 해 6개 문장으로 나뉘어야 함'''
    sqls = [s.strip() for s in m0014.UPGRADE.split(';') if s.strip()]
    assert len(sqls) == 6 and sqls[3] == f'REINDEX INDEX CONCURRENTLY {m0014.INDEX}'
