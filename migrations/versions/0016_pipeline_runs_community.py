'''pipeline_runs.schedule에 community 허용 (F-48 커뮤니티 주기 DB 스캔 실행 기록)

- run_all.py --schedule community(30분 간격 scan_community)의 실행 기록 INSERT가 CHECK 제약에 막혀 기록이 남지 않던 문제
- 0003이 이름 없이 만든 CHECK라 PostgreSQL 자동 이름(pipeline_runs_schedule_check)으로 지우고 같은 이름으로 다시 생성
- downgrade: community 기록을 지운 뒤 원래 허용 목록(daily, weekly, local)으로 되돌림
- 0015(문항 출제 중지 열)의 다음 리비전
'''
from alembic import context, op

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE pipeline_runs DROP CONSTRAINT pipeline_runs_schedule_check;
ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_schedule_check
    CHECK (schedule IN ('daily', 'weekly', 'community', 'local'));
'''

DOWNGRADE = '''
DELETE FROM pipeline_runs WHERE schedule = 'community';
ALTER TABLE pipeline_runs DROP CONSTRAINT pipeline_runs_schedule_check;
ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_schedule_check
    CHECK (schedule IN ('daily', 'weekly', 'local'));
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0015와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
