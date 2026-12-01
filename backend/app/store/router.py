'''스토어·옷장·코인 API (로그인 사용자 전용)'''

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user_id
from app.db import get_db
from app.payments import PaymentProvider, get_payment_provider
from app.store import catalog, service
from app.store.schemas import (Avatar, CoinPackage, ConfirmIn, ConfirmOut, EquipIn, LedgerOut, OrderIn, OrderOut,
                               PurchaseOut, StoreItemOut, Wallet)

router = APIRouter(prefix='/api')


@router.get('/me/wallet', response_model=Wallet)
def get_wallet(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return service.wallet_view(db, user_id)


@router.get('/me/coin-history', response_model=list[LedgerOut])
def get_coin_history(limit: int = Query(50, ge=1, le=200),
                     user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return service.coin_history(db, user_id, limit)


@router.get('/store/items', response_model=list[StoreItemOut])
def get_store_items(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return service.list_items(db, user_id)


@router.post('/store/items/{item_id}/purchase', response_model=PurchaseOut)
def post_purchase(item_id: str, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return service.purchase_item(db, user_id, item_id)


@router.get('/me/avatar', response_model=Avatar)
def get_avatar(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return {'equipped': service.avatar_view(db, user_id)}


@router.put('/me/avatar/{slot}', response_model=Avatar)
def put_avatar_slot(slot: str, body: EquipIn,
                    user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return {'equipped': service.equip_item(db, user_id, slot, body.item_id)}


@router.delete('/me/avatar/{slot}', response_model=Avatar)
def delete_avatar_slot(slot: str, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return {'equipped': service.unequip_slot(db, user_id, slot)}


@router.get('/coins/packages', response_model=list[CoinPackage])
def get_coin_packages():
    return catalog.coin_packages()


@router.post('/coins/orders', response_model=OrderOut)
def post_order(body: OrderIn, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db),
               provider: PaymentProvider = Depends(get_payment_provider)):
    order = service.create_order(db, user_id, body.package_id, provider)
    return OrderOut(order_id=order.order_id, package_id=order.package_id, coins=order.coins,
                    amount_krw=order.amount_krw, status=order.status, provider=order.provider)


@router.post('/coins/orders/{order_id}/confirm', response_model=ConfirmOut)
def post_confirm(order_id: str, body: ConfirmIn, user_id: int = Depends(get_current_user_id),
                 db: Session = Depends(get_db), provider: PaymentProvider = Depends(get_payment_provider)):
    return service.confirm_order(db, user_id, order_id, body.payment_key, body.amount_krw, provider)
