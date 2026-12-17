'''용어 사전에 설명 출처(source)와 출제 대상(quiz_target) 열 추가

- source: 쉬운 풀이의 출처. 여러 곳이면 '; '로 병기 (예: 한국은행 경제금융용어 800선 (LLM 수정))
  - LLM이 출처 설명을 고쳐 쓴 풀이는 출처 뒤에 '(LLM 수정)' 표기. 유사한 출처가 없으면 NULL
- quiz_target: 레슨 단어·단어 문항 출제 대상 여부. 외부 사전에서 가져와 툴팁·챗봇·RAG에만 쓰는 용어는 FALSE
  - 기존 행은 모두 TRUE (기본값)
- 원본은 shared/glossary_terms.csv의 '출처', '출제 대상'(T/F) 열 (적재: pipeline/collect/load_raw.py glossary)
- 0019(커뮤니티 보류·알림 상태)의 다음 리비전
'''
from alembic import context, op

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE glossary
    ADD COLUMN source TEXT,
    ADD COLUMN quiz_target BOOLEAN NOT NULL DEFAULT TRUE;
'''

DOWNGRADE = '''
ALTER TABLE glossary DROP COLUMN IF EXISTS quiz_target, DROP COLUMN IF EXISTS source;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0019와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
