'''문항 출제 중지 표시 열 (F-53 관리자 웹 문항 신고)

- learn_questions.paused: 관리자가 출제 중지한 문항이면 TRUE. 출제 조건은 검수 여부와 별개로 paused = FALSE
  - 맞춤 문항은 검수 전(reviewed = FALSE)에도 자동 검사 오류가 없으면 출제하므로 reviewed만으로는 중지를 표시할 수 없음
  - 문항 재적재(word_questions, challenge_sets)는 이 열을 바꾸지 않으므로 원본 재적재가 중지를 되돌리지 않음
- 기존 중지 문항 이전: 감사 기록(admin_audit_logs)의 마지막 출제 중지·재개 기록이 중지이고 아직 reviewed = FALSE인 문항을 paused = TRUE로
- 0014(public_docs 임베딩 인덱스 재생성)의 다음 리비전
'''
from alembic import context, op

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE learn_questions ADD COLUMN paused BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE learn_questions q SET paused = TRUE
FROM (SELECT DISTINCT ON (target_id) target_id, action
      FROM admin_audit_logs
      WHERE target_type = 'question' AND action IN ('question_pause', 'question_resume')
      ORDER BY target_id, created_at DESC, log_id DESC) last
WHERE last.action = 'question_pause' AND q.question_id::text = last.target_id AND NOT q.reviewed;
'''

DOWNGRADE = '''
ALTER TABLE learn_questions DROP COLUMN IF EXISTS paused;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0014와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
