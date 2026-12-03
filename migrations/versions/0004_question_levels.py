'''문항 체계 반영 (Issue #137): docs/quiz/quiz.md의 문항 난이도(하수·중수·고수)와 인지 단계, 용어별 최고 수준

- learn_questions 열 추가
  - question_key: 원본 문항 파일(shared/word_questions/*.jsonl 등)의 문항 키. 재적재해도 question_id 유지
    - 단어 문항 형식: W<챕터>-<용어>-<번호> (예: W1-상한가-1). 같은 용어가 여러 분류에 있어도 챕터로 구분
  - level: 문항 난이도 하수 / 중수 / 고수 (진단 수준과 다른 값)
  - subcategory: 문항의 하위 분류 (분류별 정답률 점검용)
- learn_questions 제약 추가
  - stage 값 제한: 인식 / 이해 / 적용 / 해석
  - 난이도와 단계 대응: 하수 = 인식, 중수 = 이해, 고수 = 적용·해석
  - 단어 문항 조건: question_key·term·level·stage 필수, 하수는 meaning / blank, 중수는 result
    - CHECK는 결과가 NULL이면 통과로 처리하므로 필수 열은 IS NOT NULL로 명시
- glossary 열 추가
  - max_level: 용어별 최고 수준 하수 / 중수 / 고수 (미지정이면 NULL)
'''
from alembic import context, op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE learn_questions
    ADD COLUMN question_key VARCHAR(60),
    ADD COLUMN level VARCHAR(4),
    ADD COLUMN subcategory VARCHAR(30);

ALTER TABLE learn_questions
    ADD CONSTRAINT uq_learn_questions_key UNIQUE (question_key),
    ADD CONSTRAINT ck_learn_questions_level CHECK (level IN ('하수', '중수', '고수')),
    ADD CONSTRAINT ck_learn_questions_stage CHECK (stage IN ('인식', '이해', '적용', '해석')),
    ADD CONSTRAINT ck_learn_questions_level_stage CHECK (
        level IS NULL OR stage IS NULL
        OR (level = '하수' AND stage = '인식')
        OR (level = '중수' AND stage = '이해')
        OR (level = '고수' AND stage IN ('적용', '해석'))
    ),
    ADD CONSTRAINT ck_learn_questions_word CHECK (
        purpose <> 'word'
        OR (question_key IS NOT NULL AND term IS NOT NULL AND level IS NOT NULL AND stage IS NOT NULL AND (
            (level = '하수' AND qtype IN ('meaning', 'blank'))
            OR (level = '중수' AND qtype = 'result')
        ))
    );

ALTER TABLE glossary
    ADD COLUMN max_level VARCHAR(4);

ALTER TABLE glossary
    ADD CONSTRAINT ck_glossary_max_level CHECK (max_level IN ('하수', '중수', '고수'));
'''

DOWNGRADE = '''
ALTER TABLE glossary
    DROP CONSTRAINT IF EXISTS ck_glossary_max_level;

ALTER TABLE glossary
    DROP COLUMN IF EXISTS max_level;

ALTER TABLE learn_questions
    DROP CONSTRAINT IF EXISTS ck_learn_questions_word,
    DROP CONSTRAINT IF EXISTS ck_learn_questions_level_stage,
    DROP CONSTRAINT IF EXISTS ck_learn_questions_stage,
    DROP CONSTRAINT IF EXISTS ck_learn_questions_level,
    DROP CONSTRAINT IF EXISTS uq_learn_questions_key;

ALTER TABLE learn_questions
    DROP COLUMN IF EXISTS subcategory,
    DROP COLUMN IF EXISTS level,
    DROP COLUMN IF EXISTS question_key;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001·0002와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
