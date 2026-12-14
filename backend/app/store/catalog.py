'''스토어 카탈로그: shared/store_items.json을 단일 기준으로 사용

- 아이템 그림(svg)은 화면에서만 쓰므로 DB에는 이름·슬롯·가격만 동기화
- 코인 적립 규칙(earn_rules), 배지별 코인(badge_rewards), 충전 상품도 같은 파일에서 읽음
- unlock_chapter가 있는 아이템은 그 장을 끝내면 무료로 받는 해금 아이템 (구매 불가. price는 DB 제약(price > 0)과 이전 구매 기록 때문에 남김)
'''

import json
from functools import lru_cache

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import StoreItem


@lru_cache
def load_catalog() -> dict:
    with open(get_settings().store_catalog_path, encoding='utf-8') as f:
        return json.load(f)


def slot_names() -> set[str]:
    return {s['slot'] for s in load_catalog()['slots']}


def earn_amount(reason: str) -> int:
    rules = load_catalog()['earn_rules']
    if reason not in rules:
        raise ValueError(f'정의되지 않은 적립 사유: {reason}')
    return rules[reason]


def badge_amount(code: str) -> int:
    '''배지를 받을 때 주는 코인 (badge_rewards, 배지 코드 -> 코인)'''
    rewards = load_catalog()['badge_rewards']
    if code not in rewards:
        raise ValueError(f'코인이 정의되지 않은 배지: {code}')
    return rewards[code]


def unlock_items() -> dict[str, int]:
    '''해금 아이템: 아이템 ID -> 받는 장 번호'''
    return {i['item_id']: i['unlock_chapter'] for i in load_catalog()['items'] if i.get('unlock_chapter')}


def coin_packages() -> list[dict]:
    return load_catalog()['coin_packages']


def find_package(package_id: str) -> dict | None:
    return next((p for p in coin_packages() if p['package_id'] == package_id), None)


def sync_store_items(db: Session) -> None:
    '''카탈로그의 아이템을 DB에 반영. 카탈로그에서 빠진 아이템은 판매 중지(보유자는 유지)'''
    catalog_ids = set()
    for item in load_catalog()['items']:
        catalog_ids.add(item['item_id'])
        row = db.get(StoreItem, item['item_id'])
        if row is None:
            row = StoreItem(item_id=item['item_id'])
            db.add(row)
        row.slot = item['slot']
        row.name = item['name']
        row.description = item.get('description', '')
        row.price = item['price']
        row.sort_order = item.get('sort_order', 0)
        row.is_active = True
    for row in db.query(StoreItem).filter(StoreItem.item_id.not_in(catalog_ids)):
        row.is_active = False
    db.commit()
