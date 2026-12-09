'''버그 제보 API (F-53, POP-09, docs/tech_spec.md 6-4)

- 계정 화면(SCR-09) [버그 제보]에서 등록. 관리자 웹이 새 제보(status = new)를 알림으로 보여 주고 상태를 관리
- 분류: error(오류) / display(화면 표시) / content(문제·단어 내용) / other(기타)
- 내용: 앞뒤 공백을 지운 뒤 1~2000자. 화면 ID·앱 버전은 화면이 자동 첨부 (없어도 됨)
- 로그인 사용자만. 회원당 하루(한국 시간) 10건, 넘으면 429 RATE_LIMITED
'''

from datetime import datetime, time, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.errors import AppError
from app.learn import KST
from app.models import BugReport

DAILY_LIMIT = 10

router = APIRouter(prefix='/api')


class BugReportIn(BaseModel):
    category: Literal['error', 'display', 'content', 'other']
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    screen_id: Annotated[str, StringConstraints(max_length=30)] | None = None
    app_version: Annotated[str, StringConstraints(max_length=30)] | None = None


class BugReportOut(BaseModel):
    report_id: int
    created_at: datetime


def create_report(db: Session, user_id: int, body: BugReportIn, now: datetime | None = None) -> BugReportOut:
    now = now or datetime.now(timezone.utc)
    # 오늘(한국 시간) 0시부터 센 제보 수
    day_start = datetime.combine(now.astimezone(KST).date(), time.min, tzinfo=KST).astimezone(timezone.utc)
    sent = db.scalar(select(func.count()).select_from(BugReport)
                     .where(BugReport.user_id == user_id, BugReport.created_at >= day_start))
    if sent >= DAILY_LIMIT:
        raise AppError(429, 'RATE_LIMITED', f'버그 제보는 하루 {DAILY_LIMIT}건까지 보낼 수 있어요. 내일 다시 보내 주세요')
    report = BugReport(user_id=user_id, screen=body.screen_id, category=body.category, body=body.content,
                       app_version=body.app_version, created_at=now, updated_at=now)
    db.add(report)
    db.commit()
    return BugReportOut(report_id=report.report_id, created_at=report.created_at)


@router.post('/bug-reports', response_model=BugReportOut, status_code=201)
def post_bug_report(body: BugReportIn, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return create_report(db, user_id, body)
