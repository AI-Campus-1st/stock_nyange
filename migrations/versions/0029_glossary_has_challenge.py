'''용어 사전에 도전 세트 선수 용어 여부(has_challenge) 열 추가

- max_level: 사람이 정한 최고 수준 하수 / 중수만 저장 (원본은 shared/glossary_terms.csv, 관리자 웹에서도 수정)
- has_challenge: 출제 가능 도전 세트의 선수 용어인지 여부 (docs/quiz/quiz.md의 고수). pipeline/process/challenge_sets.py load가 계산
- 이미 고수로 바뀐 행은 원래 값이 DB에 없으므로 출제 중인 단어 문항으로 정함: 중수 문항이 있으면 중수, 하수 문항만 있으면 하수, 문항이 없으면 NULL
  - NULL이면 load_raw.py glossary 적재 때 원본 CSV 값으로 채워짐
- 내리면 has_challenge인 용어의 max_level은 다시 고수가 됨
'''
from alembic import context, op

revision = '0029'
down_revision = '0028'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE glossary ADD COLUMN has_challenge BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE glossary g
SET has_challenge = TRUE,
    max_level = (SELECT CASE bool_or(q.level = '중수') WHEN TRUE THEN '중수' WHEN FALSE THEN '하수' END
                 FROM learn_questions q
                 WHERE q.purpose = 'word' AND NOT q.paused AND q.term = g.term AND q.term_category = g.category)
WHERE g.max_level = '고수';
ALTER TABLE glossary DROP CONSTRAINT ck_glossary_max_level;
ALTER TABLE glossary ADD CONSTRAINT ck_glossary_max_level CHECK (max_level IN ('하수', '중수'));
'''

DOWNGRADE = '''
ALTER TABLE glossary DROP CONSTRAINT ck_glossary_max_level;
ALTER TABLE glossary ADD CONSTRAINT ck_glossary_max_level CHECK (max_level IN ('하수', '중수', '고수'));
UPDATE glossary SET max_level = '고수' WHERE has_challenge;
ALTER TABLE glossary DROP COLUMN IF EXISTS has_challenge;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0028과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
