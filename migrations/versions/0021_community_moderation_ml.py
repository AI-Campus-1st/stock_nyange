'''커뮤니티 판별 기록에 머신러닝 1차 필터 결과 열 추가 (F-49, Issue #476)

- 금칙어를 통과한 글·댓글은 머신러닝 점수로 LLM 판별 대상을 고름 (backend/app/ml_filter.py)
  - 기준선 이상·무작위 확인·머신러닝 실패는 LLM 판별, 그 밖은 LLM 없이 게시
- method에 'ml' 추가: 점수가 기준선 아래라 LLM 없이 ok로 게시한 기록
- 새 열 (금칙어 판단과 주기 DB 스캔 기록은 NULL)
  - ml_score: 문제 글 점수 0~1 (머신러닝 실패 시 NULL)
  - ml_threshold: LLM 판별로 보내는 기준선
  - ml_model_version: 모델 버전 (예: cf-20261217-svc)
  - ml_route: llm(기준선 이상) / random(기준선 아래 무작위 확인) / skip(LLM 없이 게시) / error(머신러닝 실패, LLM 판별)
- 되돌리기: method 'ml' 행을 'llm'으로 바꾼 뒤 제약을 원래대로, 새 열 삭제
- 0020(용어 사전 출처·출제 대상)의 다음 리비전
'''
from alembic import context, op

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE community_moderations DROP CONSTRAINT community_moderations_method_check;
ALTER TABLE community_moderations ADD CONSTRAINT community_moderations_method_check
    CHECK (method IN ('llm', 'keyword', 'ml'));
ALTER TABLE community_moderations
    ADD COLUMN ml_score DOUBLE PRECISION CHECK (ml_score BETWEEN 0 AND 1),
    ADD COLUMN ml_threshold DOUBLE PRECISION,
    ADD COLUMN ml_model_version VARCHAR(40),
    ADD COLUMN ml_route VARCHAR(10) CHECK (ml_route IN ('llm', 'random', 'skip', 'error'));
'''

DOWNGRADE = '''
UPDATE community_moderations SET method = 'llm' WHERE method = 'ml';
ALTER TABLE community_moderations DROP CONSTRAINT community_moderations_method_check;
ALTER TABLE community_moderations ADD CONSTRAINT community_moderations_method_check
    CHECK (method IN ('llm', 'keyword'));
ALTER TABLE community_moderations
    DROP COLUMN IF EXISTS ml_route, DROP COLUMN IF EXISTS ml_model_version,
    DROP COLUMN IF EXISTS ml_threshold, DROP COLUMN IF EXISTS ml_score;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0020과 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
