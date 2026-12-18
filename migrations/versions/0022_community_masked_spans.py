'''커뮤니티 글·댓글에 가릴 문구 열 추가 (F-49, Issue #483)

- LLM이 욕설·개인정보로 판정한 글·댓글은 해당 문구만 *로 가리고 게시 (backend/app/community.py mask_text)
- masked_spans: 가릴 문구 목록 (JSONB, 없으면 NULL). 원문(title·body)은 그대로 두고 응답할 때만 가림
  - 작성자가 고쳐 다시 판별하거나 관리자가 '문제없음'으로 처리하면 NULL로 돌아감
- 되돌리기: 두 열 삭제 (가린 글은 원문 그대로 보이게 됨)
- 0021(판별 기록 머신러닝 열)의 다음 리비전
'''
from alembic import context, op

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE community_posts ADD COLUMN masked_spans JSONB;
ALTER TABLE community_comments ADD COLUMN masked_spans JSONB;
'''

DOWNGRADE = '''
ALTER TABLE community_comments DROP COLUMN IF EXISTS masked_spans;
ALTER TABLE community_posts DROP COLUMN IF EXISTS masked_spans;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0021과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
