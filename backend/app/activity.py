'''활동일 기록 (F-53, docs/tech_spec.md 6-4)

- 로그인 상태의 API 요청마다 user_activity_days에 (회원, 한국 시간 날짜)를 upsert
  - 그날 첫 요청: 행 추가 (first_seen_at = last_seen_at = 요청 시각)
  - 같은 날 두 번째부터: last_seen_at만 갱신
- 관리자 웹 사용자 통계(DAU·WAU·MAU, 이용 기간, 이탈)의 기준 데이터
- 별도 API 없이 현재 사용자 확인 의존성(app/auth.py)에서 호출
'''

from datetime import datetime, timedelta, timezone

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import UserActivityDay

KST = timezone(timedelta(hours=9))  # app.learn이 app.auth를 가져오므로 순환 참조를 피해 따로 정의


def record_activity(db: Session, user_id: int, now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    # INSERT ... ON CONFLICT DO UPDATE: 조회 후 저장을 한 문장으로 처리해 동시 요청에도 중복 행 없음
    # - 운영은 PostgreSQL, 테스트는 SQLite라 DB 종류에 맞는 insert 사용 (두 DB 모두 같은 문법 지원)
    insert = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
    stmt = insert(UserActivityDay).values(user_id=user_id, activity_date=now.astimezone(KST).date(),
                                          first_seen_at=now, last_seen_at=now)
    db.execute(stmt.on_conflict_do_update(index_elements=['user_id', 'activity_date'], set_={'last_seen_at': now}))
    db.commit()
