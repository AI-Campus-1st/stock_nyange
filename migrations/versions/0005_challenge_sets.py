'''도전 자료 세트 칼럼 보완 (Issue #137): docs/quiz/quiz_prod_plan_high.md 7장 '스키마 보완'

- learn_challenge_sets 열 추가
  - set_key: 원본 세트 파일(shared/challenge_sets/*.jsonl)의 세트 키 (예: C3-001). 재적재해도 set_id 유지
  - title: 자료 목록 카드 제목 (SCR-04-E02)
  - category, subcategory: 세트 분류 (세트가 주로 다루는 하위 분류). 하위 분류별 세트 수 관리, 목록 묶음 표시
  - passage_format: 자료 렌더링 형식 text(문단) / list(공시 표 항목의 '항목: 값' 목록). 기본값 text
  - source_key: 원천 키 (공시 rcept_no 또는 보도자료 '<source>:<출처 고유 키>'). 원문 대조 검사용
  - source_title, publisher, published_at: 공시 보고서명·보도자료 제목, 공시 회사명·발행 기관, 자료 기준일 (CMP-03-E02 표시)
  - generator: 작성자 (AI 모델 ID 또는 admin:<관리자 아이디>). 내부 관리용, 사용자 API에 내보내지 않음
  - auto_check: 세트 단위 자동 검사 결과 (JSONB)
- learn_challenge_sets 제약 추가
  - set_key 중복 금지 (UNIQUE는 NULL 여러 개를 허용하므로 기존 행이 있어도 추가 가능)
  - passage_format 값 제한: text / list
  - source_type 값 제한: disclosure / press (원문 게재 불가 자료인 뉴스 차단)
    - 기존 행에 news가 있으면 제약 추가가 실패하므로 적용 전 확인 필요
'''
from alembic import context, op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE learn_challenge_sets
    ADD COLUMN set_key VARCHAR(20),
    ADD COLUMN title TEXT,
    ADD COLUMN category VARCHAR(20),
    ADD COLUMN subcategory VARCHAR(30),
    ADD COLUMN passage_format VARCHAR(10) NOT NULL DEFAULT 'text',
    ADD COLUMN source_key VARCHAR(80),
    ADD COLUMN source_title TEXT,
    ADD COLUMN publisher TEXT,
    ADD COLUMN published_at DATE,
    ADD COLUMN generator VARCHAR(50),
    ADD COLUMN auto_check JSONB;

ALTER TABLE learn_challenge_sets
    ADD CONSTRAINT uq_learn_challenge_sets_key UNIQUE (set_key),
    ADD CONSTRAINT ck_learn_challenge_sets_format CHECK (passage_format IN ('text', 'list')),
    ADD CONSTRAINT ck_learn_challenge_sets_source CHECK (source_type IN ('disclosure', 'press'));
'''

DOWNGRADE = '''
ALTER TABLE learn_challenge_sets
    DROP CONSTRAINT IF EXISTS ck_learn_challenge_sets_source,
    DROP CONSTRAINT IF EXISTS ck_learn_challenge_sets_format,
    DROP CONSTRAINT IF EXISTS uq_learn_challenge_sets_key;

ALTER TABLE learn_challenge_sets
    DROP COLUMN IF EXISTS auto_check,
    DROP COLUMN IF EXISTS generator,
    DROP COLUMN IF EXISTS published_at,
    DROP COLUMN IF EXISTS publisher,
    DROP COLUMN IF EXISTS source_title,
    DROP COLUMN IF EXISTS source_key,
    DROP COLUMN IF EXISTS passage_format,
    DROP COLUMN IF EXISTS subcategory,
    DROP COLUMN IF EXISTS category,
    DROP COLUMN IF EXISTS title,
    DROP COLUMN IF EXISTS set_key;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0004와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
