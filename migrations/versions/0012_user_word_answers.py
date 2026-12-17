'''단어 테스트 답안 기록 테이블 추가 (F-43 단어장 테스트 기록, Issue #292)

- user_word_answers: 단어 테스트에서 기록에 반영된 답안 (단어마다 하루 1행)
  - 같은 단어는 하루 1번만 user_words에 반영하는 채점 규칙과 같은 단위라서 (회원, 단어, 분류, 풀이일)이 기본 키
  - result: correct(정답) / wrong(오답) / skipped(건너뜀). 단어장 상세의 테스트 기록에 사용
  - question_id: 출제 문항. 문항이 지워지면 NULL
- 기존 답안은 기록이 없어 빈 상태로 시작
- 0011(Issue #270 실데이터 문항 입력)의 다음 리비전
'''
from alembic import context, op

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE user_word_answers (
    user_id         BIGINT       NOT NULL,
    term            TEXT         NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    solved_on       DATE         NOT NULL,
    question_id     BIGINT       REFERENCES learn_questions (question_id) ON DELETE SET NULL,
    result          VARCHAR(10)  NOT NULL CHECK (result IN ('correct', 'wrong', 'skipped')),
    PRIMARY KEY (user_id, term, category, solved_on),
    FOREIGN KEY (user_id, term, category) REFERENCES user_words (user_id, term, category) ON DELETE CASCADE
);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS user_word_answers;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0011과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
