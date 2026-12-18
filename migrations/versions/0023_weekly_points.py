'''주간 리더보드 점수 테이블 추가 (Issue #487)

- weekly_points: 학습 탭 활동 점수(learn)·도전 탭 점수(challenge) 1건마다 1행
  - 기본 키 (user_id, board, week_start, ref_key)로 같은 문항은 한 주에 한 번만 셈
  - 순위: 그 주 점수 합 내림차순, 같으면 마지막 점수를 얻은 시각(earned_at 최댓값)이 이른 순
  - 주가 바뀌면 week_start가 달라져 자동으로 초기화
- 되돌리기: 테이블 삭제 (이미 지급한 순위 코인은 coin_ledger에 남음)
- 0022(커뮤니티 가릴 문구 열)의 다음 리비전
'''
from alembic import context, op

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None

UPGRADE = '''
CREATE TABLE weekly_points (
    user_id     BIGINT       NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    board       VARCHAR(10)  NOT NULL CONSTRAINT ck_weekly_points_board CHECK (board IN ('learn', 'challenge')),
    week_start  DATE         NOT NULL,
    ref_key     VARCHAR(40)  NOT NULL,
    points      SMALLINT     NOT NULL,
    earned_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, board, week_start, ref_key)
);
CREATE INDEX idx_weekly_points_board_week ON weekly_points (board, week_start);
'''

DOWNGRADE = '''
DROP TABLE IF EXISTS weekly_points;
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0022와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
