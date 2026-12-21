'''스토어·코인 지갑 비즈니스 로직

- 잔액 변경은 반드시 원장(coin_ledger) 기록과 같은 트랜잭션에서 수행
- 잔액 행은 SELECT ... FOR UPDATE로 잠가 동시 구매 시 잔액이 음수가 되지 않게 함
- 같은 적립·구매·충전이 두 번 처리되지 않도록 원장 UNIQUE 키와 상태 값으로 막음
- 장 완료 해금 아이템(catalog.unlock_items)은 구매 대신 지급 (grant_chapter_items)
  - 레슨 완료 API가 장을 끝낼 때 지급하고, 스토어 목록을 불러올 때도 완료한 장을 확인해 빠진 아이템 지급
  - 기능 전에 장을 끝낸 회원과 수료해 더 완료할 레슨이 없는 회원도 받음
'''

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.badges import Badge, award_badges, done_chapters
from app.errors import AppError
from app.models import CoinLedger, CoinOrder, StoreItem, UserEquipped, UserItem, UserWallet
from app.payments import PaymentProvider
from app.store import catalog


KST = timezone(timedelta(hours=9))  # 배지를 받은 날은 한국 날짜


# --- 지갑 -------------------------------------------------------------------


def _get_wallet(db: Session, user_id: int, lock: bool = False) -> UserWallet:
    '''지갑 조회. 없으면 0코인 지갑 생성'''
    stmt = select(UserWallet).where(UserWallet.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    wallet = db.scalar(stmt)
    if wallet is None:
        try:
            with db.begin_nested():  # 동시 요청이 지갑을 먼저 만들면 이 부분만 되돌림
                wallet = UserWallet(user_id=user_id, free_coins=0, paid_coins=0)
                db.add(wallet)
        except IntegrityError:
            wallet = db.scalar(stmt)
    return wallet


def wallet_view(db: Session, user_id: int) -> dict:
    wallet = _get_wallet(db, user_id)
    db.commit()
    return {'free_coins': wallet.free_coins, 'paid_coins': wallet.paid_coins,
            'total_coins': wallet.free_coins + wallet.paid_coins}


def award_coins(db: Session, user_id: int, reason: str, ref_key: str, amount: int | None = None) -> bool:
    '''학습 보상 코인 적립. 같은 사유·참조로 이미 지급했으면 False

    - 레슨 완료 API 등 서버 내부에서만 호출 (클라이언트가 직접 호출하는 API 없음)
    - amount를 주지 않으면 사유별 금액(earn_rules) 사용. 배지처럼 참조마다 금액이 다르면 직접 전달
    - 예: award_coins(db, user_id, 'lesson_complete', f'lesson:{lesson_id}')
    '''
    if amount is None:
        amount = catalog.earn_amount(reason)
    exists = db.scalar(select(CoinLedger.ledger_id).where(
        CoinLedger.user_id == user_id, CoinLedger.reason == reason,
        CoinLedger.ref_key == ref_key, CoinLedger.coin_type == 'free'))
    if exists:
        return False
    try:
        wallet = _get_wallet(db, user_id, lock=True)
        db.add(CoinLedger(user_id=user_id, coin_type='free', amount=amount, reason=reason, ref_key=ref_key))
        wallet.free_coins += amount
        db.commit()
    except IntegrityError:
        db.rollback()  # 동시에 같은 적립이 들어온 경우
        return False
    return True


def award_badge_coins(db: Session, user_id: int, codes: list[str], ref: str) -> None:
    '''새로 받은 배지마다 배지별 코인 적립 (사유 badge, 참조 badge:배지 코드:ref). 배지마다 1번만 지급

    - 배지를 지급하고 커밋한 뒤 호출 (award_coins가 배지마다 커밋)
    - ref는 배지를 받은 곳: lesson:레슨 번호 / word:문항 ID / challenge:문항 ID / news:문항 ID / item:아이템 ID / rank:주 월요일
      - 레슨 완료 응답의 코인 내역은 시각 대신 참조 키(badge:%:lesson:레슨 번호)로 찾음
    - 참조 키가 레슨마다 달라 원장 UNIQUE로는 중복을 못 막으므로, 같은 배지의 기록이 있으면 건너뜀
    - 기능 추가 전에 받은 배지는 새로 받은 배지가 아니므로 지급하지 않음
    '''
    for code in codes:
        paid = db.scalar(select(CoinLedger.ledger_id).where(
            CoinLedger.user_id == user_id, CoinLedger.reason == 'badge',
            CoinLedger.ref_key.like(f'badge:{code}:%'), CoinLedger.coin_type == 'free'))
        if paid is None:
            award_coins(db, user_id, 'badge', f'badge:{code}:{ref}', catalog.badge_amount(code))


def grant_badges(db: Session, user_id: int, today, ref: str) -> list[Badge]:
    '''레슨 완료 밖의 API(단어·도전·오늘의 문제 답안, 아이템 구매, 주간 순위 보상)가 기록을 커밋한 뒤 호출

    - 조건을 채운 새 배지를 저장·커밋(행 잠금 해제)한 뒤 배지 코인 지급. 새로 받은 배지 반환
    '''
    new = award_badges(db, user_id, today)
    db.commit()
    award_badge_coins(db, user_id, [b.code for b in new], ref)
    return new


def coin_history(db: Session, user_id: int, limit: int = 50) -> list[dict]:
    rows = db.scalars(select(CoinLedger).where(CoinLedger.user_id == user_id)
                      .order_by(CoinLedger.created_at.desc(), CoinLedger.ledger_id.desc()).limit(limit))
    return [{'coin_type': r.coin_type, 'amount': r.amount, 'reason': r.reason,
             'ref_key': r.ref_key, 'created_at': r.created_at} for r in rows]


# --- 스토어 -----------------------------------------------------------------


def grant_chapter_items(db: Session, user_id: int, chapters: set[int]) -> list[StoreItem]:
    '''완료한 장의 해금 아이템 중 아직 없는 것을 지급하고 새로 준 아이템 반환 (커밋은 호출한 쪽에서)'''
    unlocks = catalog.unlock_items()
    wanted = sorted((ch, item_id) for item_id, ch in unlocks.items() if ch in chapters)
    owned = set(db.scalars(select(UserItem.item_id).where(UserItem.user_id == user_id,
                                                          UserItem.item_id.in_([i for _, i in wanted]))))
    new = []
    for _, item_id in wanted:
        item = db.get(StoreItem, item_id)
        if item_id in owned or item is None:  # 이미 가짐 (구매했던 회원 포함) 또는 카탈로그 동기화 전
            continue
        try:
            with db.begin_nested():  # 동시 요청이 먼저 지급하면 이 부분만 되돌림
                db.add(UserItem(user_id=user_id, item_id=item_id))
        except IntegrityError:
            continue
        new.append(item)
    return new


def list_items(db: Session, user_id: int) -> list[dict]:
    '''판매 중인 아이템 + 판매 중지됐어도 이미 가진 아이템 (옷장에서 계속 착용, screen_spec SCR-12)'''
    grant_chapter_items(db, user_id, done_chapters(db, user_id))
    db.commit()
    unlocks = catalog.unlock_items()
    owned = set(db.scalars(select(UserItem.item_id).where(UserItem.user_id == user_id)))
    equipped = {e.item_id for e in db.scalars(select(UserEquipped).where(UserEquipped.user_id == user_id))}
    items = db.scalars(select(StoreItem).where(or_(StoreItem.is_active.is_(True), StoreItem.item_id.in_(owned)))
                       .order_by(StoreItem.sort_order))
    return [{'item_id': i.item_id, 'slot': i.slot, 'name': i.name, 'description': i.description,
             'price': i.price, 'owned': i.item_id in owned, 'equipped': i.item_id in equipped,
             'on_sale': i.is_active, 'unlock_chapter': unlocks.get(i.item_id)} for i in items]


def purchase_item(db: Session, user_id: int, item_id: str) -> dict:
    '''아이템 구매: 무료 코인을 먼저 쓰고 부족분을 유료 코인에서 차감'''
    item = db.get(StoreItem, item_id)
    if item is None or not item.is_active:
        raise AppError(404, 'ITEM_NOT_FOUND', '판매 중인 아이템이 아니에요')
    chapter = catalog.unlock_items().get(item_id)
    if chapter is not None:
        raise AppError(403, 'ITEM_NOT_FOR_SALE', f'{chapter}장을 마치면 받는 아이템이에요')
    if db.get(UserItem, (user_id, item_id)) is not None:
        raise AppError(409, 'ALREADY_OWNED', '이미 가지고 있는 아이템이에요')

    wallet = _get_wallet(db, user_id, lock=True)
    total = wallet.free_coins + wallet.paid_coins
    if total < item.price:
        db.rollback()
        raise AppError(409, 'INSUFFICIENT_COINS', f'코인이 {item.price - total}개 부족해요')

    use_free = min(wallet.free_coins, item.price)
    use_paid = item.price - use_free
    ref = f'item:{item_id}'
    if use_free:
        db.add(CoinLedger(user_id=user_id, coin_type='free', amount=-use_free, reason='item_purchase', ref_key=ref))
    if use_paid:
        db.add(CoinLedger(user_id=user_id, coin_type='paid', amount=-use_paid, reason='item_purchase', ref_key=ref))
    wallet.free_coins -= use_free
    wallet.paid_coins -= use_paid
    db.add(UserItem(user_id=user_id, item_id=item_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # 같은 아이템 동시 구매
        raise AppError(409, 'ALREADY_OWNED', '이미 가지고 있는 아이템이에요')
    # 첫 꾸미기 배지: 배지 코인이 지갑에 더해지므로 응답 잔액은 다시 읽음
    grant_badges(db, user_id, datetime.now(KST).date(), f'item:{item_id}')
    db.refresh(wallet)
    return {'item_id': item_id, 'spent_free': use_free, 'spent_paid': use_paid,
            'wallet': {'free_coins': wallet.free_coins, 'paid_coins': wallet.paid_coins,
                       'total_coins': wallet.free_coins + wallet.paid_coins}}


# --- 옷장(착용) ---------------------------------------------------------------


def avatar_view(db: Session, user_id: int) -> dict[str, str]:
    return {e.slot: e.item_id for e in db.scalars(select(UserEquipped).where(UserEquipped.user_id == user_id))}


def equip_item(db: Session, user_id: int, slot: str, item_id: str) -> dict[str, str]:
    if slot not in catalog.slot_names():
        raise AppError(404, 'SLOT_NOT_FOUND', '없는 착용 위치예요')
    item = db.get(StoreItem, item_id)
    if item is None or db.get(UserItem, (user_id, item_id)) is None:
        raise AppError(403, 'ITEM_NOT_OWNED', '가지고 있는 아이템만 입힐 수 있어요')
    if item.slot != slot:
        raise AppError(422, 'SLOT_MISMATCH', f'이 아이템은 "{item.slot}" 위치에만 입힐 수 있어요')
    row = db.get(UserEquipped, (user_id, slot))
    if row is None:
        db.add(UserEquipped(user_id=user_id, slot=slot, item_id=item_id))
    else:
        row.item_id = item_id
    db.commit()
    return avatar_view(db, user_id)


def unequip_slot(db: Session, user_id: int, slot: str) -> dict[str, str]:
    if slot not in catalog.slot_names():
        raise AppError(404, 'SLOT_NOT_FOUND', '없는 착용 위치예요')
    row = db.get(UserEquipped, (user_id, slot))
    if row is not None:
        db.delete(row)
        db.commit()
    return avatar_view(db, user_id)


# --- 코인 충전 ----------------------------------------------------------------


def create_order(db: Session, user_id: int, package_id: str, provider: PaymentProvider) -> CoinOrder:
    '''충전 주문 생성. 코인 수와 금액은 서버의 상품 정보로 정함 (클라이언트 값 미사용)'''
    package = catalog.find_package(package_id)
    if package is None:
        raise AppError(404, 'PACKAGE_NOT_FOUND', '없는 충전 상품이에요')
    order = CoinOrder(order_id=f'ord_{uuid.uuid4().hex}', user_id=user_id, package_id=package_id,
                      coins=package['coins'], amount_krw=package['price_krw'], status='pending', provider=provider.name)
    db.add(order)
    db.commit()
    return order


def confirm_order(db: Session, user_id: int, order_id: str, payment_key: str, amount_krw: int,
                  provider: PaymentProvider) -> dict:
    '''결제 승인 후 유료 코인 지급. 이미 승인된 주문은 다시 지급하지 않고 현재 잔액만 반환'''
    order = db.scalar(select(CoinOrder).where(CoinOrder.order_id == order_id).with_for_update())
    if order is None or order.user_id != user_id:
        raise AppError(404, 'ORDER_NOT_FOUND', '주문을 찾을 수 없어요')
    if order.status == 'paid':
        db.rollback()
        return {'order_id': order_id, 'status': 'paid', 'coins': order.coins, 'wallet': wallet_view(db, user_id)}
    if order.status != 'pending':
        raise AppError(409, 'ORDER_CLOSED', '이미 끝난 주문이에요')
    if amount_krw != order.amount_krw:
        raise AppError(400, 'AMOUNT_MISMATCH', '결제 금액이 주문 금액과 달라요')

    result = provider.confirm(order_id, payment_key, order.amount_krw)
    if not result.ok:
        order.status = 'failed'
        db.commit()
        raise AppError(402, 'PAYMENT_FAILED', '결제가 승인되지 않았어요')

    wallet = _get_wallet(db, user_id, lock=True)
    order.status = 'paid'
    order.paid_at = datetime.now(timezone.utc)
    order.provider_payment_key = result.provider_payment_key
    db.add(CoinLedger(user_id=user_id, coin_type='paid', amount=order.coins, reason='coin_charge', ref_key=order_id))
    wallet.paid_coins += order.coins
    db.commit()
    return {'order_id': order_id, 'status': 'paid', 'coins': order.coins, 'wallet': wallet_view(db, user_id)}
