'''커뮤니티 글·댓글 게시 상태에 held(보류)와 flagged(관리자 알림) 추가 (F-49)

- held: 홍보 금칙어에 걸렸거나 LLM 판별이 홍보(spam)인 글·댓글. 작성자 본인에게는 게시된 것처럼 보이고 다른 회원에게는 보이지 않음
  - 관리자 웹에서 승인(visible), 숨김(hidden), 숨김과 작성 금지 중 하나로 처리. 처리 전까지 held 유지
  - hidden_reason에 판별 유형을 저장 (관리자 검토용, 작성자에게는 보내지 않음)
- flagged: LLM 판별이 욕설(abuse)·개인정보(privacy)인 글·댓글. 게시는 유지하고 관리자에게 알림
  - 관리자 웹에서 문제없음(visible), 삭제(hidden), 삭제와 작성 금지 중 하나로 처리
- 대상: community_posts, community_comments의 status CHECK 제약. 기존 행은 그대로
- 되돌리기: held 행은 hidden, flagged 행은 visible로 바꾼 뒤 제약을 원래대로
- 0018(문항 검수 결과)의 다음 리비전
'''
from alembic import context, op

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE community_posts DROP CONSTRAINT community_posts_status_check;
ALTER TABLE community_posts ADD CONSTRAINT community_posts_status_check
    CHECK (status IN ('visible', 'pending', 'flagged', 'held', 'hidden'));
ALTER TABLE community_comments DROP CONSTRAINT community_comments_status_check;
ALTER TABLE community_comments ADD CONSTRAINT community_comments_status_check
    CHECK (status IN ('visible', 'pending', 'flagged', 'held', 'hidden'));
'''

DOWNGRADE = '''
UPDATE community_posts SET status = 'hidden' WHERE status = 'held';
UPDATE community_comments SET status = 'hidden' WHERE status = 'held';
UPDATE community_posts SET status = 'visible', hidden_reason = NULL WHERE status = 'flagged';
UPDATE community_comments SET status = 'visible', hidden_reason = NULL WHERE status = 'flagged';
ALTER TABLE community_posts DROP CONSTRAINT community_posts_status_check;
ALTER TABLE community_posts ADD CONSTRAINT community_posts_status_check
    CHECK (status IN ('visible', 'pending', 'hidden'));
ALTER TABLE community_comments DROP CONSTRAINT community_comments_status_check;
ALTER TABLE community_comments ADD CONSTRAINT community_comments_status_check
    CHECK (status IN ('visible', 'pending', 'hidden'));
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0018과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
