'''스토어 API 요청·응답 형식'''

from datetime import datetime

from pydantic import BaseModel, Field


class Wallet(BaseModel):
    free_coins: int
    paid_coins: int
    total_coins: int


class StoreItemOut(BaseModel):
    item_id: str
    slot: str
    name: str
    description: str
    price: int
    owned: bool
    equipped: bool
    on_sale: bool  # 판매 중지된 보유 아이템은 False (스토어 탭에서 숨기고 옷장에만 표시)
    unlock_chapter: int | None = None  # 장 완료 해금 아이템이면 받는 장 번호 (구매 불가)


class PurchaseOut(BaseModel):
    item_id: str
    spent_free: int
    spent_paid: int
    wallet: Wallet


class EquipIn(BaseModel):
    item_id: str = Field(min_length=1, max_length=40)


class Avatar(BaseModel):
    equipped: dict[str, str]  # 슬롯 -> 아이템 ID


class LedgerOut(BaseModel):
    coin_type: str
    amount: int
    reason: str
    ref_key: str
    created_at: datetime


class CoinPackage(BaseModel):
    package_id: str
    coins: int
    price_krw: int


class OrderIn(BaseModel):
    package_id: str = Field(min_length=1, max_length=30)


class OrderOut(BaseModel):
    order_id: str
    package_id: str
    coins: int
    amount_krw: int
    status: str
    provider: str


class ConfirmIn(BaseModel):
    payment_key: str = Field(min_length=1, max_length=200)
    amount_krw: int = Field(gt=0)


class ConfirmOut(BaseModel):
    order_id: str
    status: str
    coins: int
    wallet: Wallet
