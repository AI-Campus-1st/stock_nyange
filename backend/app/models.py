'''ORM 모델 (docs/schema.sql의 사용자·스토어 테이블과 같은 구조)'''

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# SQLite는 INTEGER PRIMARY KEY만 자동 증가하므로 테스트·로컬 실행용으로 타입 대체
BigId = BigInteger().with_variant(Integer, 'sqlite')


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = 'users'

    user_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    nickname: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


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
