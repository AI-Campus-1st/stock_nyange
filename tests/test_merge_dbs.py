'''DB 병합 스크립트 규칙 테스트 (DB 없이 제외 대상·우선순위·충돌 처리 SQL만 확인)'''
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / 'pipeline' / 'collect' / 'merge_dbs.py'
spec = importlib.util.spec_from_file_location('merge_dbs', MODULE_PATH)
md = importlib.util.module_from_spec(spec)
spec.loader.exec_module(md)


def test_excludes_user_and_operation_tables():
    for table in ['users', 'user_words', 'community_posts', 'coin_ledger', 'sessions', 'admin_users',
                  'alembic_version', 'pipeline_runs', 'llm_usage']:
        assert md.is_excluded(table), table
    for table in ['glossary', 'learn_questions', 'raw_news', 'mart_sector_leaders', 'public_docs', 'store_items']:
        assert not md.is_excluded(table), table


def test_review_first_then_latest():
    ranks = md.rank_exprs('learn_questions', [])
    assert ranks[0].startswith('coalesce({t}.reviewed')
    assert 'reviewed_at' in ranks[1]
    assert 'created_at' in ranks[2]


def test_default_rank_uses_collected_at_or_source_order():
    assert md.rank_exprs('raw_news', ['news_id', 'collected_at']) == [md.latest('collected_at')]
    assert md.rank_exprs('mart_sector_leaders', ['base_date', 'rank']) == []


def test_term_example_status_order():
    expr = md.RANKS['learn_term_examples'][0]
    assert "WHEN 'used' THEN 2" in expr and "WHEN 'rejected' THEN 1" in expr


def test_conflict_updates_only_when_rank_is_higher():
    clause = md.conflict_clause('glossary', ['term', 'category'], ['explanation'], md.RANKS['glossary'])
    assert clause.startswith('ON CONFLICT ("term", "category") DO UPDATE SET "explanation" = EXCLUDED."explanation"')
    assert "WHERE ROW(coalesce(EXCLUDED.updated_at, '-infinity')) > ROW(coalesce(cur.updated_at, '-infinity'))" in clause


def test_conflict_keeps_existing_row_without_rank_or_key():
    assert md.conflict_clause('stock_sectors', ['base_date', 'stock_code'], ['sector'], []) == \
        'ON CONFLICT ("base_date", "stock_code") DO NOTHING'
    assert md.conflict_clause('x', [], ['a'], md.RANKS['glossary']) == 'ON CONFLICT DO NOTHING'


def test_remap_targets_are_serial_tables():
    for cols in md.REMAPS.values():
        for parent in cols.values():
            assert parent in md.SERIALS
    for _col, parent in md.WINNER_ONLY.values():
        assert parent in md.SERIALS


def test_ident_escapes_quotes():
    assert md.ident('a"b') == '"a""b"'
    assert md.sql_str("it's") == "'it''s'"
