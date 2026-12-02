"""기존 DB의 glossary 기본 키를 term 하나에서 (term, category)로 바꾸는 1회용 구조 변경

- 대상: docs/schema.sql 변경 전 구조로 만들어진 DB (Docker 볼륨을 처음 만들 때 옛 schema.sql이 적용된 경우, 옛 덤프를 복원한 경우)
- 함께 바뀌는 테이블: glossary를 참조하는 learn_lesson_words, learn_questions, user_words
- 상태별 처리
  - glossary 없음: 새 구조로 생성
  - 이미 (term, category) 기본 키: 변경 없음
  - 옛 구조이고 4개 테이블이 모두 비어 있음: 구조 변경
  - 옛 구조인데 행이 있음: 변경 없이 행 수만 출력하고 종료 (새 NOT NULL 열에 넣을 값을 먼저 정해야 함)
- 모든 변경은 한 트랜잭션. 중간에 실패하면 전부 취소
- 접속: load_raw.py와 같은 `.env`의 POSTGRES_* 값
- 실행: 저장소 루트에서 `python pipeline/collect/migrate_glossary_pk.py` 후 `python pipeline/collect/load_raw.py glossary`
"""
import sys

from load_raw import connect

CREATE_SQL = '''
    CREATE TABLE glossary (
        term TEXT NOT NULL,
        category VARCHAR(20) NOT NULL,
        subcategory VARCHAR(30),
        english VARCHAR(120),
        explanation TEXT NOT NULL,
        source_hint TEXT,
        card JSONB,
        frequency INTEGER,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (term, category)
    )
'''

# 참조하는 쪽의 제약을 먼저 지워야 glossary 기본 키를 바꿀 수 있음
MIGRATE_SQL = [
    'ALTER TABLE learn_lesson_words DROP CONSTRAINT learn_lesson_words_term_fkey, '
    'DROP CONSTRAINT learn_lesson_words_term_key',
    'ALTER TABLE learn_questions DROP CONSTRAINT learn_questions_term_fkey',
    'ALTER TABLE user_words DROP CONSTRAINT user_words_term_fkey, DROP CONSTRAINT user_words_pkey',
    'ALTER TABLE glossary DROP CONSTRAINT glossary_pkey',
    'ALTER TABLE glossary ALTER COLUMN category SET NOT NULL, ADD COLUMN english VARCHAR(120), '
    'ADD COLUMN source_hint TEXT, ADD PRIMARY KEY (term, category)',
    'ALTER TABLE learn_lesson_words ADD COLUMN category VARCHAR(20) NOT NULL, ADD UNIQUE (term, category), '
    'ADD FOREIGN KEY (term, category) REFERENCES glossary (term, category)',
    'ALTER TABLE learn_questions ADD COLUMN term_category VARCHAR(20), '
    'ADD FOREIGN KEY (term, term_category) REFERENCES glossary (term, category)',
    'ALTER TABLE user_words ADD COLUMN category VARCHAR(20) NOT NULL, ADD PRIMARY KEY (user_id, term, category), '
    'ADD FOREIGN KEY (term, category) REFERENCES glossary (term, category)',
]

PK_SQL = '''
    SELECT a.attname FROM pg_index i
    JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
    WHERE i.indrelid = 'glossary'::regclass AND i.indisprimary
'''

CHECK_TABLES = ['glossary', 'learn_lesson_words', 'learn_questions', 'user_words']


def migrate(conn):
    '''DB 상태를 확인해 필요한 경우에만 구조를 바꾸고 결과 문자열 반환'''
    if conn.execute("SELECT to_regclass('public.glossary')").fetchone()[0] is None:
        conn.execute(CREATE_SQL)
        conn.commit()
        return 'created: 새 구조로 glossary 생성'

    pk = sorted(row[0] for row in conn.execute(PK_SQL))
    if pk == ['category', 'term']:
        return 'unchanged: 이미 (term, category) 기본 키'

    counts = {t: conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in CHECK_TABLES}
    if any(counts.values()):
        return f'stopped: 옛 구조인데 행이 있어 변경하지 않음 {counts}'

    for sql in MIGRATE_SQL:
        conn.execute(sql)
    conn.commit()
    return 'migrated: (term, category) 기본 키로 변경'


def main():
    with connect() as conn:
        result = migrate(conn)
    print(result)
    if result.startswith('stopped'):
        sys.exit(1)


if __name__ == '__main__':
    main()
