'''ORM 모델 (docs/schema.sql의 사용자·세션·로그인 시도·LLM 사용량·스토어 테이블, 데이터 기준 시점용 시세·실행 기록 테이블, 관심 종목, 애널리스트 의견·요약본,
업종 대응표·업종 트렌드, 기업 고유번호·재무제표(필요한 열만), 용어 사전, 챕터·레슨·레슨 단어·문항·단어 학습 상태·진행 기록·수료, 수료 보상·모의 계좌, 버그 제보·문항 신고, 활동일, 사용자 점수·문항 점수, 커뮤니티 글·댓글·좋아요·작성 제한 테이블과 같은 구조)'''

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, Numeric,
                        SmallInteger, String, Text, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# SQLite는 INTEGER PRIMARY KEY만 자동 증가하므로 테스트·로컬 실행용으로 타입 대체
BigId = BigInteger().with_variant(Integer, 'sqlite')
JsonData = JSON().with_variant(JSONB, 'postgresql')
BigIntArray = JSON().with_variant(ARRAY(BigInteger), 'postgresql')  # SQLite에는 배열이 없어 JSON으로 대체


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = 'users'

    user_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    nickname: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default='active', nullable=False)  # active / suspended (관리자 정지)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # 임시 비밀번호 발급 후 TRUE
    temp_password_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# 영문 대소문자를 구분하지 않는 닉네임 중복 방지 (마이그레이션 0013)
Index('uq_users_nickname_lower', func.lower(User.nickname), unique=True)


class LoginAttempt(Base):
    '''로그인 실패 기록: 최근 실패 수로 닉네임·IP별 로그인 차단 (app/accounts.py)'''

    __tablename__ = 'login_attempts'
    __table_args__ = (Index('idx_login_attempts_nickname', 'nickname_key', 'attempted_at'),
                      Index('idx_login_attempts_ip', 'ip', 'attempted_at'))

    attempt_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    nickname_key: Mapped[str] = mapped_column(String(30), nullable=False)  # 입력한 닉네임의 소문자
    ip: Mapped[str] = mapped_column(String(45), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class ServerSession(Base):
    '''서버 세션: 로그인 상태(user_id, app/auth.py), 챗봇 대화 맥락(data.chat)과 문제 풀이 중 챗봇 잠금(data.quiz_lock_until) 보관'''

    __tablename__ = 'sessions'

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)  # 토큰의 SHA-256 해시
    user_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'))
    data: Mapped[dict] = mapped_column(JsonData, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LlmUsage(Base):
    '''사용자별 하루 LLM 요청 수 (LLM_DAILY_REQUEST_LIMIT)'''

    __tablename__ = 'llm_usage'

    usage_key: Mapped[str] = mapped_column(String(80), primary_key=True)  # user:<user_id>
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)       # 한국 시간 날짜
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class UserWallet(Base):
    '''코인 잔액: 학습 보상(무료)과 충전(유료)을 나눠 보관 (환불 시 유료분만 대상)'''

    __tablename__ = 'user_wallets'
    __table_args__ = (
        CheckConstraint('free_coins >= 0', name='ck_wallet_free_nonneg'),
        CheckConstraint('paid_coins >= 0', name='ck_wallet_paid_nonneg'),
    )

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    free_coins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    paid_coins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class CoinLedger(Base):
    '''코인 거래 원장: 적립은 양수, 사용은 음수. 같은 사유·참조의 중복 기록을 UNIQUE로 차단'''

    __tablename__ = 'coin_ledger'
    __table_args__ = (
        UniqueConstraint('user_id', 'reason', 'ref_key', 'coin_type', name='uq_coin_ledger_event'),
        CheckConstraint("coin_type IN ('free', 'paid')", name='ck_coin_ledger_type'),
    )

    ledger_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False, index=True)
    coin_type: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(30), nullable=False)
    ref_key: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class StoreItem(Base):
    '''스토어 아이템 목록 (shared/store_items.json에서 시작 시 동기화)'''

    __tablename__ = 'store_items'

    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    slot: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, default='', nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class UserItem(Base):
    '''보유 아이템: 같은 아이템은 한 번만 구매 (기본 키로 중복 차단)'''

    __tablename__ = 'user_items'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(40), ForeignKey('store_items.item_id'), primary_key=True)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class UserEquipped(Base):
    '''착용 상태: 슬롯마다 아이템 1개'''

    __tablename__ = 'user_equipped'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    slot: Mapped[str] = mapped_column(String(20), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(40), ForeignKey('store_items.item_id'), nullable=False)


class CoinOrder(Base):
    '''코인 충전 주문: 결제 승인 전 pending, 승인 후 paid. 주문 시점의 코인 수·금액을 그대로 보관'''

    __tablename__ = 'coin_orders'
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'paid', 'failed', 'canceled')", name='ck_coin_orders_status'),
    )

    order_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False, index=True)
    package_id: Mapped[str] = mapped_column(String(30), nullable=False)
    coins: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_krw: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default='pending', nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_payment_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RawPrice(Base):
    '''일별 종목 시세 (파이프라인 적재, 백엔드는 데이터 기준일 조회만)'''

    __tablename__ = 'raw_prices'

    stock_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True, index=True)
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    open: Mapped[float | None] = mapped_column(Numeric(14, 2))
    high: Mapped[float | None] = mapped_column(Numeric(14, 2))
    low: Mapped[float | None] = mapped_column(Numeric(14, 2))
    close: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    volume: Mapped[int | None] = mapped_column(BigInteger)
    trading_value: Mapped[int | None] = mapped_column(BigInteger)
    market_cap: Mapped[int | None] = mapped_column(BigInteger)
    listed_shares: Mapped[int | None] = mapped_column(BigInteger)
    market: Mapped[str | None] = mapped_column(String(10))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class PipelineRun(Base):
    '''파이프라인 단계별 실행 기록 (pipeline/run_all.py가 기록, 백엔드는 마지막 성공 시각 조회만)'''

    __tablename__ = 'pipeline_runs'
    __table_args__ = (
        CheckConstraint("schedule IN ('daily', 'weekly', 'community', 'news', 'local')", name='ck_pipeline_runs_schedule'),
        CheckConstraint("status IN ('running', 'success', 'failed')", name='ck_pipeline_runs_status'),
    )

    run_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    schedule: Mapped[str] = mapped_column(String(10), nullable=False)
    step: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(10), default='running', nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class RawAnalystOpinion(Base):
    '''애널리스트 의견 (파이프라인 적재, 백엔드는 업계 분석 조회만. 심화 F-54)'''

    __tablename__ = 'raw_analyst_opinions'

    broker: Mapped[str] = mapped_column(String(20), primary_key=True)
    post_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    published_at: Mapped[date] = mapped_column(Date, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(String(10), nullable=False)
    stock_code: Mapped[str | None] = mapped_column(String(12))
    sector: Mapped[str | None] = mapped_column(Text)
    opinion_raw: Mapped[str] = mapped_column(Text, nullable=False)
    opinion: Mapped[str] = mapped_column(String(10), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class MartAnalystSummary(Base):
    '''애널리스트 업계 분석 LLM 요약본 (파이프라인 생성, 백엔드는 조회만. 심화 F-54)'''

    __tablename__ = 'mart_analyst_summaries'

    summary_date: Mapped[date] = mapped_column(Date, primary_key=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    headline: Mapped[str | None] = mapped_column(String(60))  # 한 줄 요약. 검사 실패면 NULL
    sectors: Mapped[list] = mapped_column(JsonData, nullable=False)
    source_start: Mapped[date] = mapped_column(Date, nullable=False)
    llm_model: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class UserWatchlist(Base):
    '''관심 종목 (애널리스트 종목 의견 조회 대상 확인용. 등록은 수료 사용자만이라 관심 종목이면 수료 사용자)'''

    __tablename__ = 'user_watchlist'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    stock_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    added_on: Mapped[date] = mapped_column(Date, nullable=False)


class StockSector(Base):
    '''종목 → (시장, 업종) 대응표 (파이프라인 sector_trend 적재, 백엔드는 종목명·업종 조회만)'''

    __tablename__ = 'stock_sectors'

    base_date: Mapped[date] = mapped_column(Date, primary_key=True)
    stock_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    stock_name: Mapped[str] = mapped_column(Text, nullable=False)
    market: Mapped[str] = mapped_column(String(10), nullable=False)
    sector_name: Mapped[str] = mapped_column(Text, nullable=False)
    market_cap: Mapped[int | None] = mapped_column(Numeric(20, 0))


class MartSectorTrend(Base):
    '''업종 트렌드 지표 (파이프라인 sector_trend 적재, 백엔드는 조회만). 수익률은 비율(0.128 = 12.8%)'''

    __tablename__ = 'mart_sector_trend'

    base_date: Mapped[date] = mapped_column(Date, primary_key=True)
    market: Mapped[str] = mapped_column(String(10), primary_key=True)
    sector_name: Mapped[str] = mapped_column(Text, primary_key=True)
    sector_size: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    leader_return_1m: Mapped[float | None] = mapped_column(Float)
    market_return_1m: Mapped[float | None] = mapped_column(Float)
    excess_return_1m: Mapped[float | None] = mapped_column(Float)
    leader_return_3m: Mapped[float | None] = mapped_column(Float)
    market_return_3m: Mapped[float | None] = mapped_column(Float)
    excess_return_3m: Mapped[float | None] = mapped_column(Float)
    leader_return_6m: Mapped[float | None] = mapped_column(Float)
    market_return_6m: Mapped[float | None] = mapped_column(Float)
    excess_return_6m: Mapped[float | None] = mapped_column(Float)
    trend_1m: Mapped[str | None] = mapped_column(String(10))
    trend_3m: Mapped[str | None] = mapped_column(String(10))
    trend_6m: Mapped[str | None] = mapped_column(String(10))


class RawCorpCode(Base):
    '''DART 고유번호 ↔ 종목코드 (파이프라인 적재, 백엔드는 재무비율 조회용으로 필요한 열만 매핑)'''

    __tablename__ = 'raw_corp_codes'

    corp_code: Mapped[str] = mapped_column(String(8), primary_key=True)
    corp_name: Mapped[str] = mapped_column(Text, nullable=False)
    stock_code: Mapped[str | None] = mapped_column(String(12))


class RawFinancial(Base):
    '''DART 재무제표 계정 1행 (파이프라인 적재, 백엔드는 대장주 비교 재무비율 계산에 필요한 열만 매핑)'''

    __tablename__ = 'raw_financials'

    corp_code: Mapped[str] = mapped_column(String(8), primary_key=True)
    bsns_year: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    reprt_code: Mapped[str] = mapped_column(String(5), primary_key=True)
    fs_div: Mapped[str] = mapped_column(String(3), primary_key=True)
    sj_div: Mapped[str] = mapped_column(String(5), primary_key=True)
    row_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[str | None] = mapped_column(Text)
    account_nm: Mapped[str] = mapped_column(Text, nullable=False)
    thstrm_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    frmtrm_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    rcept_no: Mapped[str] = mapped_column(String(14), nullable=False)


class Glossary(Base):
    '''용어 사전 (load_raw.py glossary·관리자 웹이 작성, 백엔드는 조회만). 같은 용어가 분류마다 따로 있을 수 있어 (용어, 분류)가 기본 키'''

    __tablename__ = 'glossary'
    __table_args__ = (CheckConstraint("max_level IN ('하수', '중수')", name='ck_glossary_max_level'),
                      CheckConstraint("difficulty IN ('하', '중', '상')", name='ck_glossary_difficulty'))

    term: Mapped[str] = mapped_column(Text, primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
    subcategory: Mapped[str | None] = mapped_column(String(30))
    english: Mapped[str | None] = mapped_column(String(120))
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source_hint: Mapped[str | None] = mapped_column(Text)
    card: Mapped[dict | None] = mapped_column(JsonData)
    frequency: Mapped[int | None] = mapped_column(Integer)
    max_level: Mapped[str | None] = mapped_column(String(4))
    has_challenge: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # 출제 가능 도전 세트의 선수 용어 여부
    source: Mapped[str | None] = mapped_column(Text)  # 쉬운 풀이의 출처 ('; '로 병기)
    quiz_target: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # 레슨·단어 문항 출제 대상 여부
    difficulty: Mapped[str | None] = mapped_column(String(1))  # 용어 난이도 하 / 중 / 상 (docs/quiz/term_difficulty.md)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class LearnChapter(Base):
    __tablename__ = 'learn_chapters'

    chapter_no: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    required_for_completion: Mapped[bool] = mapped_column(Boolean, nullable=False)


class LearnLesson(Base):
    '''레슨 (관리자 웹·파이프라인이 작성, 백엔드는 조회만)'''

    __tablename__ = 'learn_lessons'
    __table_args__ = (UniqueConstraint('chapter_no', 'seq'),)

    lesson_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    chapter_no: Mapped[int] = mapped_column(SmallInteger, ForeignKey('learn_chapters.chapter_no'), nullable=False)
    seq: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    drafted_by: Mapped[str] = mapped_column(String(50), nullable=False)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(30))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LearnLessonWord(Base):
    '''레슨의 단어 (1레슨 최대 5개, word_no = 카드 순서). 같은 분류 안에서 한 단어는 한 레슨에서만 배움'''

    __tablename__ = 'learn_lesson_words'
    __table_args__ = (UniqueConstraint('term', 'category'),)

    lesson_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_lessons.lesson_id', ondelete='CASCADE'), primary_key=True)
    word_no: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    term: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)


class UserWord(Base):
    '''회원별 단어 학습 상태: untested(테스트 전) / retry(다시 나올 예정) / correct(맞힘)'''

    __tablename__ = 'user_words'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    term: Mapped[str] = mapped_column(Text, primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
    learned_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default='untested', nullable=False)
    correct_count: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    wrong_count: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    last_answered_on: Mapped[date | None] = mapped_column(Date)
    last_wrong_on: Mapped[date | None] = mapped_column(Date)
    retry_question_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('learn_questions.question_id'))



class UserWordAnswer(Base):
    '''단어 테스트 답안 기록 (단어장 테스트 기록). 기록에 반영된 답안만, 단어마다 하루 1행'''

    __tablename__ = 'user_word_answers'
    __table_args__ = (
        ForeignKeyConstraint(['user_id', 'term', 'category'],
                             ['user_words.user_id', 'user_words.term', 'user_words.category'], ondelete='CASCADE'),
        CheckConstraint("result IN ('correct', 'wrong', 'skipped')", name='ck_user_word_answers_result'),
    )

    user_id: Mapped[int] = mapped_column(BigId, primary_key=True)
    term: Mapped[str] = mapped_column(Text, primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
    solved_on: Mapped[date] = mapped_column(Date, primary_key=True)
    question_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('learn_questions.question_id', ondelete='SET NULL'))
    result: Mapped[str] = mapped_column(String(10), nullable=False)

class UserLearning(Base):
    '''경험치·레벨·배지·수료일 (수료일만 레슨 완료 API가 기록)'''

    __tablename__ = 'user_learning'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    xp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    level: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    streak_weeks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_achieved_week: Mapped[date | None] = mapped_column(Date)
    badges: Mapped[list] = mapped_column(JsonData, default=list, nullable=False)
    completed_on: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class UserLessonProgress(Base):
    '''레슨 진행 기록. 시작(행 생성)은 레슨 시작 API, 완료(completed_at)는 레슨 완료 API

    - 모든 레슨을 마친 뒤 반복하는 레슨은 회차(round_no)를 올린 새 행
    '''

    __tablename__ = 'user_lesson_progress'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_lessons.lesson_id', ondelete='CASCADE'),
                                           primary_key=True)
    round_no: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    session_kind: Mapped[str] = mapped_column(String(10), nullable=False)  # today / extra
    learned_on: Mapped[date] = mapped_column(Date, nullable=False)
    question_ids: Mapped[list] = mapped_column(BigIntArray, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RewardStockOption(Base):
    '''수료 보상 지급 종목 (파이프라인 reward_options가 업종별 시가총액 1위로 갱신)'''

    __tablename__ = 'reward_stock_options'

    stock_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    selection_rule: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class UserMockHolding(Base):
    '''모의 계좌: 1인 1종목, 지급 후 변경 없음'''

    __tablename__ = 'user_mock_holdings'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    stock_code: Mapped[str] = mapped_column(String(12), ForeignKey('reward_stock_options.stock_code'), nullable=False)
    granted_on: Mapped[date] = mapped_column(Date, nullable=False)
    grant_amount: Mapped[Decimal] = mapped_column(Numeric(14, 0), nullable=False)
    grant_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    shares: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)


class WithdrawalSurvey(Base):
    '''탈퇴 사유 설문 (회원탈퇴 API가 저장, 관리자 웹이 집계). 회원 ID 없이 익명 저장'''

    __tablename__ = 'withdrawal_surveys'

    survey_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    reasons: Mapped[list] = mapped_column(JSON().with_variant(ARRAY(Text), 'postgresql'), default=list, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    member_days: Mapped[int] = mapped_column(Integer, nullable=False)  # 가입 후 경과 일수
    lessons_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    course_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_chapter: Mapped[int | None] = mapped_column(SmallInteger)  # 마지막으로 완료한 레슨의 챕터
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class BugReport(Base):
    '''버그 제보 (회원 앱이 등록, 관리자 웹이 상태·메모 관리). 회원 행이 지워져도 제보는 남고 user_id만 NULL
    - assignee_id는 관리자 계정(admin_users, 관리자 웹 전용) 참조. 백엔드는 쓰지 않아 외래 키 없이 매핑
    '''

    __tablename__ = 'bug_reports'
    __table_args__ = (
        CheckConstraint("category IN ('error', 'display', 'content', 'other')", name='ck_bug_reports_category'),
        CheckConstraint("status IN ('new', 'in_progress', 'resolved', 'wontfix')", name='ck_bug_reports_status'),
    )

    report_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='SET NULL'))
    screen: Mapped[str | None] = mapped_column(String(30))
    category: Mapped[str] = mapped_column(String(10), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    app_version: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(12), default='new', nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(BigInteger)
    admin_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LearnQuestion(Base):
    '''문항 (파이프라인·관리자 웹이 적재, 백엔드는 조회만). 레슨 출제·채점과 문항 신고에 쓰는 열만 매핑
    - 단어 문항(purpose = 'word')은 term·term_category로 용어 사전(glossary)과 연결
    - 도전 문항은 reviewed = FALSE면 출제하지 않음. 단어 문항은 reviewed와 관계없이 출제하고,
      review_result가 revise·discard면 제외 (app.lessons.word_questions)
    - paused = TRUE면 검수 여부와 관계없이 출제하지 않음 (관리자 웹 출제 중지)
    '''

    __tablename__ = 'learn_questions'

    question_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    purpose: Mapped[str] = mapped_column(String(10), nullable=False)  # word / challenge / news(오늘의 문제)
    chapter_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    term: Mapped[str | None] = mapped_column(Text)
    term_category: Mapped[str | None] = mapped_column(String(20))
    set_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('learn_challenge_sets.set_id', ondelete='CASCADE'))
    set_seq: Mapped[int | None] = mapped_column(SmallInteger)  # 자료 세트 안 문항 순서
    level: Mapped[str | None] = mapped_column(String(4))
    stage: Mapped[str | None] = mapped_column(String(10))  # 인식 / 이해 / 적용 / 해석
    prereq_terms: Mapped[list | None] = mapped_column(JSON().with_variant(ARRAY(Text), 'postgresql'))  # 선수 용어
    qtype: Mapped[str] = mapped_column(String(30), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    materials: Mapped[dict | None] = mapped_column(JsonData)
    choices: Mapped[list | None] = mapped_column(JsonData)
    answer: Mapped[str] = mapped_column(Text, nullable=False)  # 정답 보기 번호('1'부터)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict | None] = mapped_column(JsonData)  # 정답 근거 (passage_quote 등)
    source_url: Mapped[str | None] = mapped_column(Text)
    case_key: Mapped[str | None] = mapped_column(String(80))  # 같은 사례 재출제 간격 관리용
    auto_check: Mapped[dict | None] = mapped_column(JsonData)  # 자동 검사 결과 {'errors', 'warnings'}
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_result: Mapped[str | None] = mapped_column(String(10))  # 관리자 웹 검수 결과: pass / revise / discard
    paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # 관리자 출제 중지
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class LearnChallengeSet(Base):
    '''도전 자료 세트 (파이프라인·관리자 웹이 적재, 백엔드는 조회만). 세트 문항은 learn_questions.set_id로 연결'''

    __tablename__ = 'learn_challenge_sets'

    set_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    chapter_no: Mapped[int] = mapped_column(SmallInteger, ForeignKey('learn_chapters.chapter_no'), nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    passage: Mapped[str] = mapped_column(Text, nullable=False)
    passage_format: Mapped[str] = mapped_column(String(10), default='text', nullable=False)  # text / list
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # disclosure / press
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_title: Mapped[str | None] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[date | None] = mapped_column(Date)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class WeeklyPoint(Base):
    '''주간 리더보드 점수 1건 (학습·도전). 같은 주 같은 참조는 기본 키로 한 번만 기록'''

    __tablename__ = 'weekly_points'
    __table_args__ = (CheckConstraint("board IN ('learn', 'challenge')", name='ck_weekly_points_board'),
                      Index('idx_weekly_points_board_week', 'board', 'week_start'))

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    board: Mapped[str] = mapped_column(String(10), primary_key=True)  # learn(학습 활동 점수) / challenge(도전)
    week_start: Mapped[date] = mapped_column(Date, primary_key=True)  # 그 주 월요일 (한국 시간)
    ref_key: Mapped[str] = mapped_column(String(40), primary_key=True)  # q:문항 ID / week7(7일 모두 오늘의 레슨 완료)
    points: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class UserChallengeAttempt(Base):
    '''도전 문항 풀이 기록. 횟수 제한이 없어 제출할 때마다 1행'''

    __tablename__ = 'user_challenge_attempts'
    __table_args__ = (Index('idx_user_challenge_attempts_user', 'user_id', 'answered_at'),)

    attempt_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    question_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_questions.question_id', ondelete='CASCADE'),
                                             nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class UserSkill(Base):
    '''사용자 점수 (app/skill.py). 첫 레슨 평가를 마치거나 답안을 처음 반영할 때 추가'''

    __tablename__ = 'user_skill'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    rating: Mapped[Decimal] = mapped_column(Numeric(7, 2), default=1000, nullable=False)
    n_answers: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 첫 레슨 평가 이후 반영 답안 수
    initialized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 첫 레슨 평가로 점수를 정한 시각
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class LearnQuestionStats(Base):
    '''문항 점수와 반영 답안 수 (app/skill.py). 반영한 답안이 없는 문항은 행이 없고 초깃값을 계산해 사용'''

    __tablename__ = 'learn_question_stats'

    question_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_questions.question_id', ondelete='CASCADE'),
                                             primary_key=True)
    rating: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    n_answers: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    n_correct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class QuestionReport(Base):
    '''문항 이의 신고 (문항 카드 "문제가 이상해요", 관리자 웹이 상태·메모 관리). 같은 회원은 같은 문항을 1번만 신고
    - assignee_id는 관리자 계정(admin_users, 관리자 웹 전용) 참조. 백엔드는 쓰지 않아 외래 키 없이 매핑
    '''

    __tablename__ = 'question_reports'
    __table_args__ = (
        UniqueConstraint('question_id', 'user_id', name='uq_question_reports_question_user'),
        CheckConstraint("reason IN ('wrong_answer', 'ambiguous_choices', 'data_mismatch', 'other')",
                        name='ck_question_reports_reason'),
        CheckConstraint("status IN ('new', 'in_progress', 'resolved', 'wontfix')", name='ck_question_reports_status'),
    )

    report_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_questions.question_id', ondelete='CASCADE'),
                                             nullable=False)
    user_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='SET NULL'))
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default='new', nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(BigInteger)
    admin_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserActivityDay(Base):
    '''회원별 활동일 (한국 시간 날짜). 로그인 상태의 API 요청마다 기록, 관리자 웹 사용자 통계(DAU·이탈 등)의 기준'''

    __tablename__ = 'user_activity_days'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    activity_date: Mapped[date] = mapped_column(Date, primary_key=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


# ---------- 커뮤니티 (F-46~F-49, 테이블은 마이그레이션 0001·0002) ----------
# 글을 지우면 댓글·좋아요·신고·판별 기록은 DB의 ON DELETE CASCADE로 함께 삭제

class CommunityPost(Base):
    '''커뮤니티 글. 종목을 지정하면 종목별 게시판에도 표시'''

    __tablename__ = 'community_posts'
    __table_args__ = (Index('idx_community_posts_list', 'status', 'created_at'),
                      Index('idx_community_posts_user', 'user_id', 'created_at'))

    post_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    stock_code: Mapped[str | None] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(50), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default='pending', nullable=False)  # visible / pending / flagged / held / hidden
    hidden_reason: Mapped[str | None] = mapped_column(String(10))  # advice / spam / abuse / privacy
    masked_spans: Mapped[list | None] = mapped_column(JsonData)  # 욕설·개인정보로 가릴 문구 (응답에서 *로 가림, 원문은 그대로)
    like_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comment_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    report_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    last_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CommunityComment(Base):
    '''커뮤니티 댓글 (1단계 댓글만)'''

    __tablename__ = 'community_comments'
    __table_args__ = (Index('idx_community_comments_post', 'post_id', 'created_at'),)

    comment_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    post_id: Mapped[int] = mapped_column(BigId, ForeignKey('community_posts.post_id', ondelete='CASCADE'), nullable=False)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default='pending', nullable=False)
    hidden_reason: Mapped[str | None] = mapped_column(String(10))
    masked_spans: Mapped[list | None] = mapped_column(JsonData)  # community_posts.masked_spans와 같음
    report_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    last_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CommunityLike(Base):
    '''좋아요: 글 1개당 회원 1회, 다시 누르면 행 삭제(취소)'''

    __tablename__ = 'community_likes'

    post_id: Mapped[int] = mapped_column(BigId, ForeignKey('community_posts.post_id', ondelete='CASCADE'),
                                         primary_key=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CommunityReport(Base):
    '''글·댓글 신고 1건. 같은 회원은 같은 대상을 1회만 (DB 부분 UNIQUE 인덱스, 마이그레이션 0001)'''

    __tablename__ = 'community_reports'

    report_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    post_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('community_posts.post_id', ondelete='CASCADE'))
    comment_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('community_comments.comment_id', ondelete='CASCADE'))
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)  # 신고자
    reason: Mapped[str] = mapped_column(String(10), nullable=False)  # advice / spam / abuse / privacy / other
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CommunityModeration(Base):
    '''글·댓글 판별 기록 1건 (등록·수정·주기 DB 스캔마다 1행)'''

    __tablename__ = 'community_moderations'

    moderation_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    post_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('community_posts.post_id', ondelete='CASCADE'))
    comment_id: Mapped[int | None] = mapped_column(BigId, ForeignKey('community_comments.comment_id', ondelete='CASCADE'))
    trigger_type: Mapped[str] = mapped_column(String(10), nullable=False)  # create / edit / scan
    method: Mapped[str] = mapped_column(String(10), nullable=False)  # llm / keyword / ml
    verdict: Mapped[str] = mapped_column(String(10), nullable=False)  # ok / advice / spam / abuse / privacy / pending
    reason: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    # 머신러닝 1차 필터 (금칙어를 통과한 등록·수정 판별만, 그 밖은 NULL)
    ml_score: Mapped[float | None] = mapped_column(Float)  # 문제 글 점수 0~1
    ml_threshold: Mapped[float | None] = mapped_column(Float)  # 이 점수 이상이면 LLM 판별
    ml_model_version: Mapped[str | None] = mapped_column(String(40))
    ml_route: Mapped[str | None] = mapped_column(String(10))  # llm / random / skip / error
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CommunityRestriction(Base):
    '''관리자가 내린 커뮤니티 조치 (경고 / 작성 횟수 제한 / 작성 금지). 백엔드는 작성 제한 확인에만 조회'''

    __tablename__ = 'community_restrictions'

    restriction_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    kind: Mapped[str] = mapped_column(String(15), nullable=False)  # warning / write_limit / write_ban
    daily_limit: Mapped[int | None] = mapped_column(SmallInteger)  # write_limit일 때 하루 작성 수
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class NewsBrief(Base):
    '''오늘의 뉴스 카드 (파이프라인 news_brief 적재, 백엔드는 조회만). 일반 시황(market)은 sector_name NULL'''

    __tablename__ = 'news_briefs'
    __table_args__ = (UniqueConstraint('brief_date', 'kind', 'sector_name', name='uq_news_briefs_day'),)

    brief_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    brief_date: Mapped[date] = mapped_column(Date, nullable=False)  # 카드 날짜 = 배치 실행일 (한국 시간)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # market / sector
    sector_name: Mapped[str | None] = mapped_column(Text)
    headline: Mapped[str] = mapped_column(String(60), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)  # 1~3줄 (줄바꿈 구분)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[list] = mapped_column(JsonData, nullable=False)  # [{title, url, publisher, published_at}]
    llm_model: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class NewsBriefQuestion(Base):
    '''카드와 오늘의 문제 연결 (seq = 카드 안 문항 순서)'''

    __tablename__ = 'news_brief_questions'

    brief_id: Mapped[int] = mapped_column(BigId, ForeignKey('news_briefs.brief_id', ondelete='CASCADE'), primary_key=True)
    seq: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    question_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_questions.question_id', ondelete='CASCADE'),
                                             nullable=False, unique=True)


class UserNewsAnswer(Base):
    '''오늘의 문제 풀이 (문항별 첫 제출만). rewarded = 그날 카드의 문제를 모두 풀어 보상을 받은 답안'''

    __tablename__ = 'user_news_answers'
    __table_args__ = (Index('idx_user_news_answers_day', 'user_id', 'answered_on'),)

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    question_id: Mapped[int] = mapped_column(BigId, ForeignKey('learn_questions.question_id', ondelete='CASCADE'),
                                             primary_key=True)
    answered_on: Mapped[date] = mapped_column(Date, nullable=False)  # 한국 시간
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    rewarded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class UserSectorPref(Base):
    '''가입 직후 고른 관심 업종 1개 (프로필 화면에서 변경)'''

    __tablename__ = 'user_sector_prefs'

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), primary_key=True)
    sector_name: Mapped[str] = mapped_column(Text, nullable=False)
    chosen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class UserSectorSignal(Base):
    '''업종 관심 신호 1건 (챗봇 답변 출처 종목, 커뮤니티 글 종목). 같은 출처·참조·업종은 한 번만'''

    __tablename__ = 'user_sector_signals'
    __table_args__ = (UniqueConstraint('user_id', 'source', 'ref_key', 'sector_name', name='uq_user_sector_signals'),
                      CheckConstraint("source IN ('chat', 'community')", name='ck_user_sector_signals_source'),
                      Index('idx_user_sector_signals_recent', 'user_id', 'created_at'))

    signal_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    sector_name: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)  # chat / community
    ref_key: Mapped[str] = mapped_column(String(80), nullable=False)  # 챗봇 답변 식별자 / 커뮤니티 글 ID
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
