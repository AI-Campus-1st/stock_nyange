'''문항·자료 세트 검수 결과와 검수 메모 (F-53 관리자 웹 문제은행)

- review_result: 관리자 웹 문제은행의 검수 결과. pass(통과) / revise(수정 필요) / discard(폐기), 검수 전이면 NULL
  - 출제 여부(reviewed)는 pass일 때만 TRUE (관리자 웹이 함께 바꿈). 출제 조건(reviewed, paused)은 그대로
  - 원본 파일에서 검수를 마치고 적재한 행은 reviewed = TRUE이고 review_result는 NULL
- review_note: 검수 메모 1칸 (팀 논의 결과 또는 담당자가 정리한 내용, 덮어씀)
- 원본 재적재(word_questions, challenge_sets): 내용이 바뀌면 review_result를 비우고 review_note는 유지
- 대상: learn_questions, learn_challenge_sets. 기존 행은 둘 다 NULL
- 0017(맞춤 문항 제거)의 다음 리비전
'''
from alembic import context, op

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE learn_questions
    ADD COLUMN review_result VARCHAR(10),
    ADD COLUMN review_note TEXT;
ALTER TABLE learn_questions
    ADD CONSTRAINT ck_learn_questions_review_result CHECK (review_result IN ('pass', 'revise', 'discard'));

ALTER TABLE learn_challenge_sets
    ADD COLUMN review_result VARCHAR(10),
    ADD COLUMN review_note TEXT;
ALTER TABLE learn_challenge_sets
    ADD CONSTRAINT ck_learn_challenge_sets_review_result CHECK (review_result IN ('pass', 'revise', 'discard'));
'''

DOWNGRADE = '''
ALTER TABLE learn_challenge_sets DROP CONSTRAINT IF EXISTS ck_learn_challenge_sets_review_result;
ALTER TABLE learn_challenge_sets DROP COLUMN IF EXISTS review_note, DROP COLUMN IF EXISTS review_result;
ALTER TABLE learn_questions DROP CONSTRAINT IF EXISTS ck_learn_questions_review_result;
ALTER TABLE learn_questions DROP COLUMN IF EXISTS review_note, DROP COLUMN IF EXISTS review_result;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0017과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
