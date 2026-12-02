'''초기 스키마 (2026-12-02 기준 docs/schema.sql, 테이블 46개)

- 같은 폴더의 `0001_initial_schema.sql`을 그대로 실행
  - docs/schema.sql은 설계 기준 문서라 이후 계속 바뀌므로, 이 시점의 내용을 복사해 고정
  - 이후 스키마 변경은 새 마이그레이션 파일(0002~)로 추가하고 docs/schema.sql도 함께 수정
- 기존 DB(docs/schema.sql로 이미 테이블을 만든 DB)는 다시 만들지 않고 `alembic stamp 0001`로 적용 완료 표시
- 되돌리기(downgrade)는 테이블 46개를 삭제. pgvector 확장은 다른 DB 객체가 쓸 수 있어 남겨 둠
'''
from pathlib import Path

from alembic import context, op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

SQL_PATH = Path(__file__).with_suffix('.sql')

# 외래 키로 참조되는 테이블이 뒤에 오도록 생성 역순으로 나열
TABLES = [
    'community_moderations', 'community_reports', 'community_likes', 'community_comments', 'community_posts',
    'public_docs', 'coin_orders', 'user_equipped', 'user_items', 'coin_ledger', 'user_wallets', 'llm_usage',
    'user_challenge_attempts', 'user_words', 'user_mock_holdings', 'user_lesson_progress', 'user_learning',
    'sessions', 'user_watchlist', 'users', 'store_items', 'reward_stock_options', 'learn_questions',
    'learn_challenge_sets', 'learn_lesson_words', 'learn_lessons', 'learn_chapters', 'glossary',
    'mart_price_jumps', 'mart_disclosure_labels', 'mart_sector_trend', 'stock_sectors', 'mart_sector_leaders', 'corp_master', 'raw_news',
    'raw_press_releases', 'raw_indicators', 'raw_prices', 'raw_delisting', 'raw_market_actions',
    'raw_kind_managed', 'raw_disclosures', 'raw_audit_opinions', 'raw_financials', 'raw_corp_info',
    'raw_corp_codes',
]


def run_sql(sql):
    '''여러 문장이 든 SQL을 psycopg로 직접 실행

    - SQLAlchemy text()는 `:이름`을 바인드 변수로 해석하므로 주석·문자열의 콜론과 충돌할 수 있어 사용하지 않음
    - 파라미터 없이 실행하면 psycopg가 세미콜론으로 나뉜 여러 문장을 한 번에 처리
    '''
    if context.is_offline_mode():  # `--sql`: DB 없이 SQL만 출력
        op.execute(sql)
        return
    cursor = op.get_bind().connection.driver_connection.cursor()
    cursor.execute(sql)


def upgrade():
    run_sql(SQL_PATH.read_text(encoding='utf-8'))


def downgrade():
    run_sql(''.join(f'DROP TABLE IF EXISTS {name} CASCADE;\n' for name in TABLES))
