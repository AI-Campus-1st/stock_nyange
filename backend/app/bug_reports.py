'''버그 제보·문항 신고 API (F-53, F-36). 관리자 웹 버그 제보 화면이 두 종류를 함께 처리

버그 제보 (POST /api/bug-reports, POP-09, docs/tech_spec.md 6-4)

- 계정 화면(SCR-09) [버그 제보]에서 등록. 관리자 웹이 새 제보(status = new)를 알림으로 보여 주고 상태를 관리
- 분류: error(오류) / display(화면 표시) / content(문제·단어 내용) / other(기타)
- 내용: 앞뒤 공백을 지운 뒤 1~2000자. 화면 ID·앱 버전은 화면이 자동 첨부 (없어도 됨)
- 로그인 사용자만. 회원당 하루(한국 시간) 10건, 넘으면 429 RATE_LIMITED

문항 이의 신고 (POST /api/questions/{id}/report, 문항 카드 CMP-03-E05 "문제가 이상해요")
- 사유: wrong_answer(정답이 틀림) / ambiguous_choices(보기가 헷갈림) / data_mismatch(자료가 맞지 않음) / other(기타)
- 선택 의견: 앞뒤 공백을 지운 뒤 200자 이하. 비어 있으면 저장하지 않음
- 로그인 사용자만. 같은 회원이 같은 문항을 다시 신고하면 409 ALREADY_REPORTED, 없는 문항은 404 QUESTION_NOT_FOUND
'''

from datetime import datetime, time, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.errors import AppError
from app.learn import KST
from app.models import BugReport, LearnQuestion, QuestionReport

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


# ---------- 문항 이의 신고 ----------

class QuestionReportIn(BaseModel):
    reason: Literal['wrong_answer', 'ambiguous_choices', 'data_mismatch', 'other']
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class QuestionReportOut(BaseModel):
    report_id: int
    created_at: datetime


def report_question(db: Session, user_id: int, question_id: int, body: QuestionReportIn) -> QuestionReportOut:
    if db.get(LearnQuestion, question_id) is None:
        raise AppError(404, 'QUESTION_NOT_FOUND', '문제를 찾을 수 없어요')
    already = AppError(409, 'ALREADY_REPORTED', '이미 신고한 문제예요')
    if db.scalar(select(QuestionReport.report_id)
                 .where(QuestionReport.question_id == question_id, QuestionReport.user_id == user_id)):
        raise already
    report = QuestionReport(question_id=question_id, user_id=user_id, reason=body.reason, comment=body.comment or None)
    db.add(report)
    try:
        db.commit()
    except IntegrityError:
        # 같은 신고가 동시에 들어와 (문항, 회원) UNIQUE 제약에 걸린 경우
        db.rollback()
        raise already
    return QuestionReportOut(report_id=report.report_id, created_at=report.created_at)


@router.post('/questions/{question_id}/report', response_model=QuestionReportOut, status_code=201)
def post_question_report(question_id: int, body: QuestionReportIn, user_id: int = Depends(get_current_user_id),
                         db: Session = Depends(get_db)):
    return report_question(db, user_id, question_id, body)
