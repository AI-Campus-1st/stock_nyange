'''커뮤니티 게시판: 글·댓글·좋아요와 등록·수정 판별 (F-46, F-47, F-49, docs/tech_spec.md 6-8)

권한
- 모든 기능이 커뮤니티가 열린 회원만: 수료했거나 2주 연속 배지가 있음 (get_community_user_id: 비로그인 401, 그 밖 403 COMMUNITY_LOCKED)
- 수정·삭제는 본인 글·댓글만 (403 FORBIDDEN)
- 숨긴 글·댓글은 작성자 본인에게만 보이고, 다른 회원에게는 없는 글과 같음 (404 POST_NOT_FOUND)

목록 (GET /api/community/posts?stock=&sort=&cursor=)
- 게시 중(visible, pending)인 글을 20개씩. 다음 페이지는 응답의 next_cursor를 cursor로 보냄
  - 커서 = 마지막으로 받은 글의 정렬 값. 그 사이 새 글이 생겨도 같은 글이 두 번 나오거나 빠지지 않음
- 인기순(popular, 기본): 조회일(한국 날짜)의 1개월 전 날짜(달력 기준, 경계일 포함) 이후 글만, 좋아요 많은 순 → 최신순
- 최신순(latest): 기간 제한 없이 최신순
- stock: 종목별 게시판. 최신 업종표(stock_sectors)에 없는 종목코드면 404 STOCK_NOT_FOUND
- 내 글(GET /api/me/community/posts): 숨긴 글 포함 최신순, 숨김 사유 표시

업종 관심 신호 (F-58, app/sectors.py)
- 글을 등록할 때 지정한 종목이 있으면 그 종목의 업종 1건 적립 (참조 키 post:<글 ID>). 수정·삭제는 신호를 바꾸지 않음
- 적립이 실패해도 글 등록은 그대로 응답

작성 제한
- 제목 1~50자, 본문 1~2,000자, 댓글 1~500자 (앞뒤 공백 제외). 넘으면 422
- 글·댓글 합산 1분 1건, 하루(한국 날짜) 20건. 넘으면 429 RATE_LIMITED. 수정은 세지 않음
- 관리자 조치(community_restrictions): 작성 금지면 403 WRITE_BANNED, 작성 횟수 제한이면 하루 한도를 그 값으로 낮춤
  - shortcut: 개수를 센 뒤 저장하므로 같은 회원의 동시 요청은 한도를 1~2건 넘길 수 있음, 문제가 되면 회원 행 잠금 추가

게시 상태 (판별 규칙: app/moderation.py)
- 글·댓글을 등록·수정할 때 금칙어를 먼저 검사
  - 욕설·개인정보: 저장하지 않고 422 BANNED_WORD("부적절한 표현이 있어 올릴 수 없어요"), 작성 횟수에도 세지 않음
  - 홍보: LLM 없이 held(보류)로 저장
- 금칙어를 통과하면 머신러닝 1차 필터(app/ml_filter.py)가 LLM 판별 대상을 고름
  - 점수가 기준선 이상이거나 기준선 아래 중 무작위 5%, 머신러닝 실패면 LLM 판별
  - 그 밖(기준선 아래)은 LLM 없이 visible로 게시하고 판별 기록만 남김 (method ml). 신고되면 다음 DB 스캔에서 LLM 판별
- LLM 판별 결과
  - 정상·투자 권유면 visible. 투자 권유는 판별 기록만 남겨 관리자 이상탐지 점수와 [투자 권유 판별] 목록으로 모니터링
  - 홍보면 held, 욕설·개인정보면 flagged(게시 유지 + 관리자 알림, 관리자가 숨김·작성 금지 또는 문제없음 처리)
  - 욕설·개인정보는 LLM이 짚은 문구를 masked_spans에 저장하고, 작성자 본인을 포함한 모든 응답에서 *로 가림 (원문은 DB에 그대로)
  - 가릴 문구를 글에서 찾지 못하면 held(보류)
- held(보류): 작성자 본인 응답에는 visible로 보내 게시된 것처럼 보이고, 다른 회원 목록·상세에서는 빠짐
  - 관리자 웹에서 승인(visible) / 숨김(hidden) / 숨김과 작성 금지로 처리
  - LLM 실패 시 pending(목록에 표시, 다음 DB 스캔에서 재판별)
  - 판별마다 community_moderations에 1행 기록
  - LLM 호출은 DB에 쓰기 전에 끝내 판별을 기다리는 동안 트랜잭션을 열어 두지 않음
신고 (F-48)
- 다른 회원의 글·댓글만, 같은 대상은 1회만 (본인 글·중복 신고는 409 ALREADY_REPORTED)
- 기록만 하고 게시 상태는 바꾸지 않음. 대상의 report_count, last_reported_at을 갱신해 다음 DB 스캔에서 먼저 재판별
- 신고자는 작성자에게 보이지 않음. 응답에는 내가 신고했는지(reported)만 표시

- 집계 값(like_count, comment_count, report_count)은 행 추가·삭제와 같은 트랜잭션에서 UPDATE 한 문장으로 갱신 (동시 요청에도 값을 잃지 않음)
  - comment_count는 게시 중(숨김 제외) 댓글 수
'''

from datetime import datetime, time, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import delete, func, select, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analyst import KST, months_before
from app.db import get_db
from app.errors import AppError
from app.learn import get_community_user_id
from app.chat.llm import LLMClient
from app.models import (CommunityComment, CommunityLike, CommunityModeration, CommunityPost, CommunityReport,
                        CommunityRestriction, StockSector, User, UserEquipped, UserLearning)
from app.moderation import Verdict, get_moderation_llm, keyword_match, moderate
from app.watchlist import latest_base_date
from app.sectors import add_signals, sectors_of_stocks

PAGE_SIZE = 20
DAILY_WRITE_LIMIT = 20
WRITE_INTERVAL = timedelta(minutes=1)
SHOWN = ('visible', 'pending', 'flagged')  # 게시 중인 상태 (목록에 표시). flagged는 관리자 확인 대기
MASKED = ('held', 'flagged')  # 응답에는 visible로 보내는 상태 (held는 작성자 본인만 받음)

router = APIRouter(prefix='/api')

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
PostBody = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
CommentBody = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class PostIn(BaseModel):
    title: Title
    body: PostBody
    stock_code: str | None = None


class CommentIn(BaseModel):
    body: CommentBody


class ReportIn(BaseModel):
    '''post_id와 comment_id 중 하나만'''
    post_id: int | None = None
    comment_id: int | None = None
    reason: Literal['advice', 'spam', 'abuse', 'privacy', 'other']

    @model_validator(mode='after')
    def one_target(self):
        if (self.post_id is None) == (self.comment_id is None):
            raise ValueError('post_id와 comment_id 중 하나만 보내야 함')
        return self


class Stock(BaseModel):
    code: str
    name: str


class PostItem(BaseModel):
    post_id: int
    title: str
    body: str
    stock: Stock | None
    nickname: str
    level: int = 1              # 작성자 레벨 (app.xp)
    avatar: dict[str, str] = {}  # 작성자 착용 아이템 (슬롯 -> 아이템 ID, 닉네임 옆 캐릭터)
    created_at: datetime
    updated_at: datetime
    like_count: int
    comment_count: int
    mine: bool
    status: str                 # visible / pending / hidden (hidden은 작성자 본인에게만 표시, held는 visible로 보냄)
    hidden_reason: str | None


class PostPage(BaseModel):
    items: list[PostItem]
    next_cursor: str | None     # 다음 페이지가 없으면 null


class CommentItem(BaseModel):
    comment_id: int
    body: str
    nickname: str
    level: int = 1
    avatar: dict[str, str] = {}
    created_at: datetime
    updated_at: datetime
    mine: bool
    status: str
    hidden_reason: str | None
    reported: bool = False      # 내가 신고한 댓글


class PostDetail(PostItem):
    liked: bool
    reported: bool              # 내가 신고한 글
    comments: list[CommentItem]


class LikeOut(BaseModel):
    liked: bool
    like_count: int


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------- 조회 도우미 ----------

def stock_names(db: Session, codes: set[str]) -> dict[str, str]:
    base_date = latest_base_date(db)
    if not codes or base_date is None:
        return {}
    rows = db.execute(select(StockSector.stock_code, StockSector.stock_name)
                      .where(StockSector.base_date == base_date, StockSector.stock_code.in_(codes)))
    return dict(rows.all())


def require_stock(db: Session, code: str) -> None:
    base_date = latest_base_date(db)
    if base_date is None or db.get(StockSector, (base_date, code)) is None:
        raise AppError(404, 'STOCK_NOT_FOUND', '일치하는 종목이 없어요. 종목명이나 6자리 코드를 확인해 주세요')


def public_state(row: CommunityPost | CommunityComment) -> tuple[str, str | None]:
    '''응답에 보낼 (status, hidden_reason). 보류(held)·관리자 확인 대기(flagged)는 visible로 감춤'''
    return ('visible', None) if row.status in MASKED else (row.status, row.hidden_reason)


def mask_text(text: str, spans: list[str] | None) -> str:
    '''가릴 문구를 같은 글자 수의 *로 바꿈 (긴 문구 먼저)'''
    for span in sorted(spans or (), key=len, reverse=True):
        text = text.replace(span, '*' * len(span))
    return text


def authors(db: Session, user_ids: set[int]) -> dict[int, dict]:
    '''작성자별 레벨·착용 아이템 (닉네임 옆 캐릭터와 레벨 표시). 학습 기록이 없으면 1레벨, 착용 없음'''
    levels = dict(db.execute(select(UserLearning.user_id, UserLearning.level).where(UserLearning.user_id.in_(user_ids))).all())
    avatars: dict[int, dict] = {}
    for uid, slot, item_id in db.execute(select(UserEquipped.user_id, UserEquipped.slot, UserEquipped.item_id)
                                         .where(UserEquipped.user_id.in_(user_ids))):
        avatars.setdefault(uid, {})[slot] = item_id
    return {uid: {'level': levels.get(uid, 1), 'avatar': avatars.get(uid, {})} for uid in user_ids}


def post_items(db: Session, rows: list[tuple[CommunityPost, str]], user_id: int) -> list[PostItem]:
    names = stock_names(db, {p.stock_code for p, _ in rows if p.stock_code})
    who = authors(db, {p.user_id for p, _ in rows})
    return [PostItem(post_id=p.post_id, title=mask_text(p.title, p.masked_spans), body=mask_text(p.body, p.masked_spans),
                     stock=Stock(code=p.stock_code, name=names.get(p.stock_code, p.stock_code)) if p.stock_code else None,
                     nickname=nickname, created_at=p.created_at, updated_at=p.updated_at, like_count=p.like_count,
                     comment_count=p.comment_count, mine=p.user_id == user_id, **who[p.user_id],
                     **dict(zip(('status', 'hidden_reason'), public_state(p))))
            for p, nickname in rows]


def comment_item(c: CommunityComment, nickname: str, user_id: int, author: dict, reported: bool = False) -> CommentItem:
    return CommentItem(comment_id=c.comment_id, body=mask_text(c.body, c.masked_spans), nickname=nickname, **author,
                       created_at=c.created_at,
                       updated_at=c.updated_at, mine=c.user_id == user_id,
                       **dict(zip(('status', 'hidden_reason'), public_state(c))), reported=reported)


def find_post(db: Session, user_id: int, post_id: int) -> CommunityPost:
    '''읽을 수 있는 글. 숨긴 글은 작성자 본인만'''
    post = db.get(CommunityPost, post_id)
    if post is None or (post.status not in SHOWN and post.user_id != user_id):
        raise AppError(404, 'POST_NOT_FOUND', '글을 찾을 수 없어요')
    return post


def own_post(db: Session, user_id: int, post_id: int) -> CommunityPost:
    post = find_post(db, user_id, post_id)
    if post.user_id != user_id:
        raise AppError(403, 'FORBIDDEN', '내가 쓴 글만 고칠 수 있어요')
    return post


def own_comment(db: Session, user_id: int, comment_id: int) -> CommunityComment:
    comment = db.get(CommunityComment, comment_id)
    if comment is None or (comment.status not in SHOWN and comment.user_id != user_id):
        raise AppError(404, 'COMMENT_NOT_FOUND', '댓글을 찾을 수 없어요')
    if comment.user_id != user_id:
        raise AppError(403, 'FORBIDDEN', '내가 쓴 댓글만 고칠 수 있어요')
    return comment


# ---------- 커서 ----------
# 커서 문자열: 정렬 값을 '|'로 이은 것. 인기순 '좋아요 수|작성 시각|글 ID', 최신순 '작성 시각|글 ID'

def encode_cursor(post: CommunityPost, sort: str) -> str:
    keys = [post.created_at.isoformat(), str(post.post_id)]
    return '|'.join([str(post.like_count), *keys] if sort == 'popular' else keys)


def decode_cursor(cursor: str, sort: str) -> tuple:
    parts = cursor.split('|')
    try:
        if sort == 'popular' and len(parts) == 3:
            return int(parts[0]), datetime.fromisoformat(parts[1]), int(parts[2])
        if sort == 'latest' and len(parts) == 2:
            return datetime.fromisoformat(parts[0]), int(parts[1])
    except ValueError:
        pass
    raise AppError(422, 'INVALID_CURSOR', '목록을 처음부터 다시 불러와 주세요')


def page_of(db: Session, query, sort: str, cursor: str | None, user_id: int) -> PostPage:
    '''정렬 열 순서대로 정렬하고, 커서가 있으면 그 글 다음부터 PAGE_SIZE개'''
    columns = [CommunityPost.created_at, CommunityPost.post_id]
    if sort == 'popular':
        columns = [CommunityPost.like_count, *columns]
    if cursor:
        # (a, b, c) < (x, y, z): 정렬 값을 앞 열부터 차례로 비교 (모두 내림차순이라 '작은 값' = 커서 다음 글)
        query = query.where(tuple_(*columns) < tuple_(*decode_cursor(cursor, sort)))
    rows = db.execute(query.order_by(*[c.desc() for c in columns]).limit(PAGE_SIZE + 1)).all()
    more = len(rows) > PAGE_SIZE  # 1개 더 받아 다음 페이지가 있는지 확인
    rows = rows[:PAGE_SIZE]
    return PostPage(items=post_items(db, rows, user_id),
                    next_cursor=encode_cursor(rows[-1][0], sort) if more else None)


def popular_since(today) -> datetime:
    '''인기순 기간의 시작: 1개월 전 날짜(한국 시간) 0시'''
    return datetime.combine(months_before(today, 1), time(), KST).astimezone(timezone.utc)


def list_posts(db: Session, user_id: int, stock: str | None, sort: str, cursor: str | None) -> PostPage:
    query = (select(CommunityPost, User.nickname).join(User, User.user_id == CommunityPost.user_id)
             .where(CommunityPost.status.in_(SHOWN)))
    if stock:
        require_stock(db, stock)
        query = query.where(CommunityPost.stock_code == stock)
    if sort == 'popular':
        query = query.where(CommunityPost.created_at >= popular_since(datetime.now(KST).date()))
    return page_of(db, query, sort, cursor, user_id)


def my_posts(db: Session, user_id: int, cursor: str | None) -> PostPage:
    query = (select(CommunityPost, User.nickname).join(User, User.user_id == CommunityPost.user_id)
             .where(CommunityPost.user_id == user_id))
    return page_of(db, query, 'latest', cursor, user_id)


def post_detail(db: Session, user_id: int, post: CommunityPost) -> PostDetail:
    nickname = db.scalar(select(User.nickname).where(User.user_id == post.user_id))
    comments = db.execute(select(CommunityComment, User.nickname).join(User, User.user_id == CommunityComment.user_id)
                          .where(CommunityComment.post_id == post.post_id,
                                 CommunityComment.status.in_(SHOWN) | (CommunityComment.user_id == user_id))
                          .order_by(CommunityComment.created_at, CommunityComment.comment_id)).all()
    liked = db.get(CommunityLike, (post.post_id, user_id)) is not None
    reported = db.scalar(select(CommunityReport.report_id).where(
        CommunityReport.post_id == post.post_id, CommunityReport.user_id == user_id)) is not None
    who = authors(db, {c.user_id for c, _ in comments})
    reported_comments = set(db.scalars(select(CommunityReport.comment_id).where(
        CommunityReport.user_id == user_id, CommunityReport.comment_id.in_([c.comment_id for c, _ in comments]))))
    return PostDetail(**post_items(db, [(post, nickname)], user_id)[0].model_dump(), liked=liked, reported=reported,
                      comments=[comment_item(c, n, user_id, who[c.user_id], c.comment_id in reported_comments)
                                for c, n in comments])


# ---------- 작성 제한 ----------

def check_write_limit(db: Session, user_id: int) -> None:
    now = now_utc()
    active = db.scalars(select(CommunityRestriction).where(
        CommunityRestriction.user_id == user_id, CommunityRestriction.revoked_at.is_(None),
        CommunityRestriction.starts_at <= now,
        CommunityRestriction.ends_at.is_(None) | (CommunityRestriction.ends_at > now))).all()
    if any(r.kind == 'write_ban' for r in active):
        raise AppError(403, 'WRITE_BANNED', '운영 정책에 따라 지금은 글과 댓글을 쓸 수 없어요')
    limit = min([DAILY_WRITE_LIMIT, *[r.daily_limit for r in active if r.kind == 'write_limit' and r.daily_limit]])

    def written_since(since: datetime) -> int:
        posts = select(func.count()).select_from(CommunityPost).where(
            CommunityPost.user_id == user_id, CommunityPost.created_at >= since)
        comments = select(func.count()).select_from(CommunityComment).where(
            CommunityComment.user_id == user_id, CommunityComment.created_at >= since)
        return db.scalar(posts) + db.scalar(comments)

    if written_since(now - WRITE_INTERVAL) >= 1:
        raise AppError(429, 'RATE_LIMITED', '잠시 후 다시 써 주세요')
    today_start = datetime.combine(datetime.now(KST).date(), time(), KST).astimezone(timezone.utc)
    if written_since(today_start) >= limit:
        raise AppError(429, 'RATE_LIMITED', '오늘은 더 쓸 수 없어요')


def apply_verdict(db: Session, row: CommunityPost | CommunityComment, verdict: Verdict, trigger: str) -> None:
    '''판별 결과로 게시 상태·사유를 바꾸고 판별 기록 1행 추가 (trigger: create / edit)'''
    row.status = verdict.status
    row.hidden_reason = None if verdict.status in ('visible', 'pending') else verdict.verdict  # 숨김·보류·알림 사유
    row.masked_spans = list(verdict.mask) or None  # 수정 후 다시 판별하면 예전 가림 문구는 지움
    row.moderated_at, row.prompt_version = now_utc(), verdict.prompt_version
    db.flush()  # 새 행의 ID 확정
    target = {'post_id': row.post_id} if isinstance(row, CommunityPost) else {'comment_id': row.comment_id}
    ml = verdict.ml
    db.add(CommunityModeration(**target, trigger_type=trigger, method=verdict.method, verdict=verdict.verdict,
                               reason=verdict.reason, model=verdict.model, prompt_version=verdict.prompt_version,
                               ml_score=ml and ml.score, ml_threshold=ml and ml.threshold,
                               ml_model_version=ml and ml.model_version, ml_route=ml and ml.route,
                               decided_at=row.moderated_at))


def judge_post(db: Session, llm: LLMClient | None, body: PostIn) -> Verdict:
    name = stock_names(db, {body.stock_code}).get(body.stock_code) if body.stock_code else None
    return moderate(llm, body.body, title=body.title, stock_name=name)


# ---------- 쓰기 ----------

REJECTED_WORDS = ('abuse', 'privacy')  # 걸리면 등록 거부. 그 밖의 금칙어(홍보)는 보류


def check_banned_words(*texts: str | None) -> Verdict | None:
    '''욕설·개인정보 금칙어면 저장하지 않고 거부, 홍보 금칙어면 보류 판별을 돌려줌(LLM 호출 없음), 없으면 None'''
    hit = keyword_match(*texts)
    if hit is None:
        return None
    if hit[0] in REJECTED_WORDS:
        raise AppError(422, 'BANNED_WORD', '부적절한 표현이 있어 올릴 수 없어요')
    return Verdict(hit[0], 'keyword', f'금칙어: {hit[1]}')


def create_post(db: Session, llm: LLMClient | None, user_id: int, body: PostIn) -> CommunityPost:
    if body.stock_code:
        require_stock(db, body.stock_code)
    word = check_banned_words(body.title, body.body)
    check_write_limit(db, user_id)
    verdict = word or judge_post(db, llm, body)
    now = now_utc()
    post = CommunityPost(user_id=user_id, stock_code=body.stock_code or None, title=body.title, body=body.body,
                         created_at=now, updated_at=now)
    db.add(post)
    apply_verdict(db, post, verdict, 'create')
    db.commit()
    if post.stock_code:  # 업종 관심 신호 (F-58): 등록 때 지정한 종목의 업종 1건. 수정·삭제는 신호를 바꾸지 않음
        try:
            add_signals(db, user_id, 'community', f'post:{post.post_id}', sectors_of_stocks(db, {post.stock_code}))
        except Exception:  # noqa: BLE001 - 신호는 부가 기능이라 글 등록 응답을 막지 않게 함
            db.rollback()
    return post


def edit_post(db: Session, llm: LLMClient | None, user_id: int, post_id: int, body: PostIn) -> CommunityPost:
    post = own_post(db, user_id, post_id)
    if body.stock_code:
        require_stock(db, body.stock_code)
    verdict = check_banned_words(body.title, body.body) or judge_post(db, llm, body)
    post.title, post.body, post.stock_code = body.title, body.body, body.stock_code or None
    post.updated_at = now_utc()
    apply_verdict(db, post, verdict, 'edit')
    db.commit()
    return post


def add_comment(db: Session, llm: LLMClient | None, user_id: int, post_id: int, body: CommentIn) -> CommentItem:
    post = find_post(db, user_id, post_id)
    word = check_banned_words(body.body)
    check_write_limit(db, user_id)
    verdict = word or moderate(llm, body.body)
    now = now_utc()
    comment = CommunityComment(post_id=post.post_id, user_id=user_id, body=body.body, created_at=now, updated_at=now)
    db.add(comment)
    apply_verdict(db, comment, verdict, 'create')
    if comment.status in SHOWN:
        change_comment_count(db, post.post_id, 1)
    db.commit()
    return comment_item(comment, db.scalar(select(User.nickname).where(User.user_id == user_id)), user_id,
                        authors(db, {user_id})[user_id])


def change_comment_count(db: Session, post_id: int, delta: int) -> None:
    db.execute(update(CommunityPost).where(CommunityPost.post_id == post_id)
               .values(comment_count=CommunityPost.comment_count + delta))


def edit_comment(db: Session, llm: LLMClient | None, user_id: int, comment_id: int, body: CommentIn) -> CommentItem:
    comment = own_comment(db, user_id, comment_id)
    verdict = check_banned_words(body.body) or moderate(llm, body.body)
    was_shown = comment.status in SHOWN
    comment.body, comment.updated_at = body.body, now_utc()
    apply_verdict(db, comment, verdict, 'edit')
    # 게시 중 ↔ 숨김이 바뀐 만큼 댓글 수 조정
    change_comment_count(db, comment.post_id, (comment.status in SHOWN) - was_shown)
    db.commit()
    return comment_item(comment, db.scalar(select(User.nickname).where(User.user_id == user_id)), user_id,
                        authors(db, {user_id})[user_id])


def delete_comment(db: Session, user_id: int, comment_id: int) -> None:
    comment = own_comment(db, user_id, comment_id)
    if comment.status in SHOWN:
        change_comment_count(db, comment.post_id, -1)
    db.delete(comment)
    db.commit()


def toggle_like(db: Session, user_id: int, post_id: int) -> LikeOut:
    post = find_post(db, user_id, post_id)
    if db.get(CommunityLike, (post.post_id, user_id)) is None:
        db.add(CommunityLike(post_id=post.post_id, user_id=user_id))
        try:
            db.flush()
        except IntegrityError:  # 같은 회원의 좋아요가 동시에 들어와 먼저 저장된 경우: 이미 누른 상태로 응답
            db.rollback()
            return LikeOut(liked=True, like_count=find_post(db, user_id, post_id).like_count)
        delta = 1
    else:
        # 동시 취소 요청이 먼저 지웠으면 지운 행이 0개라 좋아요 수를 바꾸지 않음
        delta = -db.execute(delete(CommunityLike).where(CommunityLike.post_id == post.post_id,
                                                        CommunityLike.user_id == user_id)).rowcount
    db.execute(update(CommunityPost).where(CommunityPost.post_id == post.post_id)
               .values(like_count=CommunityPost.like_count + delta))
    db.commit()
    count = db.scalar(select(CommunityPost.like_count).where(CommunityPost.post_id == post.post_id))
    return LikeOut(liked=delta == 1, like_count=count)


def report(db: Session, user_id: int, body: ReportIn) -> None:
    if body.post_id is not None:
        target, model = find_post(db, user_id, body.post_id), CommunityPost
        key = {'post_id': target.post_id}
    else:
        target, model = db.get(CommunityComment, body.comment_id), CommunityComment
        if target is None or (target.status not in SHOWN and target.user_id != user_id):
            raise AppError(404, 'COMMENT_NOT_FOUND', '댓글을 찾을 수 없어요')
        find_post(db, user_id, target.post_id)  # 숨긴 글의 댓글은 신고 대상 아님
        key = {'comment_id': target.comment_id}
    if target.user_id == user_id:
        raise AppError(409, 'ALREADY_REPORTED', '내가 쓴 글·댓글은 신고할 수 없어요')
    already = AppError(409, 'ALREADY_REPORTED', '이미 신고했어요')
    if db.scalar(select(CommunityReport.report_id).filter_by(**key, user_id=user_id)) is not None:
        raise already
    db.add(CommunityReport(**key, user_id=user_id, reason=body.reason))
    try:
        db.flush()
    except IntegrityError:  # 같은 회원의 신고가 동시에 들어와 먼저 저장된 경우 (DB UNIQUE 인덱스)
        db.rollback()
        raise already
    id_column = model.post_id if model is CommunityPost else model.comment_id
    db.execute(update(model).where(id_column == next(iter(key.values())))
               .values(report_count=model.report_count + 1, last_reported_at=now_utc()))
    db.commit()


# ---------- 라우터 ----------

Member = Annotated[int, Depends(get_community_user_id)]
Db = Annotated[Session, Depends(get_db)]
Moderator = Annotated[LLMClient | None, Depends(get_moderation_llm)]


@router.get('/community/posts', response_model=PostPage)
def get_posts(user_id: Member, db: Db, stock: str | None = None,
              sort: Literal['popular', 'latest'] = 'popular', cursor: str | None = None):
    return list_posts(db, user_id, stock or None, sort, cursor)


@router.get('/me/community/posts', response_model=PostPage)
def get_my_posts(user_id: Member, db: Db, cursor: str | None = None):
    return my_posts(db, user_id, cursor)


@router.get('/community/posts/{post_id}', response_model=PostDetail)
def get_post(post_id: int, user_id: Member, db: Db):
    return post_detail(db, user_id, find_post(db, user_id, post_id))


@router.post('/community/posts', response_model=PostDetail, status_code=201)
def post_post(body: PostIn, user_id: Member, db: Db, llm: Moderator):
    return post_detail(db, user_id, create_post(db, llm, user_id, body))


@router.patch('/community/posts/{post_id}', response_model=PostDetail)
def patch_post(post_id: int, body: PostIn, user_id: Member, db: Db, llm: Moderator):
    return post_detail(db, user_id, edit_post(db, llm, user_id, post_id, body))


@router.delete('/community/posts/{post_id}', status_code=204)
def delete_post(post_id: int, user_id: Member, db: Db):
    db.delete(own_post(db, user_id, post_id))  # 댓글·좋아요 등은 DB의 ON DELETE CASCADE로 함께 삭제
    db.commit()
    return Response(status_code=204)


@router.post('/community/posts/{post_id}/comments', response_model=CommentItem, status_code=201)
def post_comment(post_id: int, body: CommentIn, user_id: Member, db: Db, llm: Moderator):
    return add_comment(db, llm, user_id, post_id, body)


@router.patch('/community/comments/{comment_id}', response_model=CommentItem)
def patch_comment(comment_id: int, body: CommentIn, user_id: Member, db: Db, llm: Moderator):
    return edit_comment(db, llm, user_id, comment_id, body)


@router.delete('/community/comments/{comment_id}', status_code=204)
def remove_comment(comment_id: int, user_id: Member, db: Db):
    delete_comment(db, user_id, comment_id)
    return Response(status_code=204)


@router.post('/community/posts/{post_id}/like', response_model=LikeOut)
def post_like(post_id: int, user_id: Member, db: Db):
    return toggle_like(db, user_id, post_id)


@router.post('/community/reports', status_code=201)
def post_report(body: ReportIn, user_id: Member, db: Db):
    report(db, user_id, body)
    return {'reported': True}
