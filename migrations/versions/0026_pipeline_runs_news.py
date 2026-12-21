'''pipeline_runs.schedule에 news 허용 (F-57 오늘의 뉴스 배치 실행 기록, Issue #486)

- run_all.py --schedule news(매일 08:00 KST build_news_briefs)의 실행 기록이 CHECK 제약에 막히지 않게 함
- 0003이 이름 없이 만든 CHECK라 PostgreSQL 자동 이름(pipeline_runs_schedule_check)으로 지우고 같은 이름으로 다시 생성 (0016과 같은 방식)
- downgrade: news 기록을 지운 뒤 원래 허용 목록(daily, weekly, community, local)으로 되돌림
- 0025(오늘의 뉴스와 업종 개인화 테이블)의 다음 리비전
'''
from alembic import context, op

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None

UPGRADE = '''
ALTER TABLE pipeline_runs DROP CONSTRAINT pipeline_runs_schedule_check;
ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_schedule_check
    CHECK (schedule IN ('daily', 'weekly', 'community', 'news', 'local'));
'''

DOWNGRADE = '''
DELETE FROM pipeline_runs WHERE schedule = 'news';
ALTER TABLE pipeline_runs DROP CONSTRAINT pipeline_runs_schedule_check;
ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_schedule_check
    CHECK (schedule IN ('daily', 'weekly', 'community', 'local'));
'''


def run_sql(sql):
    '''여러 문장 SQL을 psycopg로 직접 실행 (0001~0025와 같은 방식, `--sql` 모드는 SQL만 출력)'''
    if context.is_offline_mode():
        op.execute(sql)
        return
    op.get_bind().connection.driver_connection.cursor().execute(sql)


def upgrade():
    run_sql(UPGRADE)


def downgrade():
    run_sql(DOWNGRADE)
