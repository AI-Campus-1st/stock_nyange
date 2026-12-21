'''스토어·코인 지갑 테스트'''

from datetime import datetime, timezone

from app.models import LearnChapter, LearnLesson, StoreItem, UserItem, UserLessonProgress, UserWallet
from app.store import service
from tests.conftest import user_id_of


def give_coins(db_session, user_id, free=0, paid=0):
    with db_session() as db:
        wallet = db.get(UserWallet, user_id) or UserWallet(user_id=user_id, free_coins=0, paid_coins=0)
        wallet.free_coins, wallet.paid_coins = free, paid
        db.add(wallet)
        db.commit()


def test_dev_header_required(client):
    res = client.get('/api/me/wallet', headers={'X-Dev-User': ''})
    assert res.status_code == 401
    assert res.json()['error']['code'] == 'UNAUTHORIZED'


def test_dev_header_korean_nickname(client, db_session):
    '''한글 닉네임은 퍼센트 인코딩된 헤더로 와도 원래 닉네임으로 사용자 생성'''
    from urllib.parse import quote

    from sqlalchemy import select

    from app.models import User

    res = client.get('/api/me/wallet', headers={'X-Dev-User': quote('냥이')})
    assert res.status_code == 200
    with db_session() as db:
        assert db.scalar(select(User.nickname).where(User.nickname == '냥이')) == '냥이'


def test_new_wallet_is_empty(client):
    res = client.get('/api/me/wallet')
    assert res.json() == {'free_coins': 0, 'paid_coins': 0, 'total_coins': 0}


def test_award_coins_once_per_event(client, db_session):
    user_id = user_id_of(client, db_session)
    with db_session() as db:
        assert service.award_coins(db, user_id, 'lesson_complete', 'lesson:1') is True
        assert service.award_coins(db, user_id, 'lesson_complete', 'lesson:1') is False
        assert service.award_coins(db, user_id, 'lesson_complete', 'lesson:2') is True
    assert client.get('/api/me/wallet').json()['free_coins'] == 20


def test_purchase_insufficient_coins(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=10)
    res = client.post('/api/store/items/hat_crown/purchase')
    assert res.status_code == 409
    assert res.json()['error']['code'] == 'INSUFFICIENT_COINS'
    assert client.get('/api/me/wallet').json()['free_coins'] == 10


def test_purchase_uses_free_coins_first(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=50, paid=100)
    res = client.post('/api/store/items/hat_beret/purchase')  # 110코인
    assert res.status_code == 200
    body = res.json()
    assert (body['spent_free'], body['spent_paid']) == (50, 60)
    # 첫 구매라 첫 꾸미기 배지 코인 20이 무료 코인으로 들어오고, 응답 잔액에 반영됨
    assert body['wallet'] == {'free_coins': 20, 'paid_coins': 40, 'total_coins': 60}
    history = client.get('/api/me/coin-history').json()
    assert sorted(h['amount'] for h in history) == [-60, -50, 20]


def test_purchase_twice_rejected(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=500)
    assert client.post('/api/store/items/neck_medal/purchase').status_code == 200
    res = client.post('/api/store/items/neck_medal/purchase')
    assert res.status_code == 409
    assert res.json()['error']['code'] == 'ALREADY_OWNED'
    assert client.get('/api/me/wallet').json()['free_coins'] == 420  # 500 - 100 + 첫 꾸미기 배지 20


def test_unknown_item(client):
    res = client.post('/api/store/items/no_such_item/purchase')
    assert res.status_code == 404


def test_equip_requires_ownership_and_slot(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=500)
    res = client.put('/api/me/avatar/eyewear', json={'item_id': 'eye_monocle'})
    assert res.status_code == 403
    client.post('/api/store/items/eye_monocle/purchase')
    res = client.put('/api/me/avatar/hat', json={'item_id': 'eye_monocle'})
    assert res.status_code == 422
    res = client.put('/api/me/avatar/eyewear', json={'item_id': 'eye_monocle'})
    assert res.json() == {'equipped': {'eyewear': 'eye_monocle'}}
    items = {i['item_id']: i for i in client.get('/api/store/items').json()}
    assert items['eye_monocle']['owned'] and items['eye_monocle']['equipped']


def test_equip_replaces_and_unequip(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=500)
    client.post('/api/store/items/hat_beret/purchase')
    client.post('/api/store/items/hat_crown/purchase')
    client.put('/api/me/avatar/hat', json={'item_id': 'hat_beret'})
    res = client.put('/api/me/avatar/hat', json={'item_id': 'hat_crown'})
    assert res.json()['equipped'] == {'hat': 'hat_crown'}
    res = client.delete('/api/me/avatar/hat')
    assert res.json()['equipped'] == {}


def test_retired_item_stays_in_closet_only_for_owner(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=500)
    client.post('/api/store/items/eye_monocle/purchase')
    client.put('/api/me/avatar/eyewear', json={'item_id': 'eye_monocle'})
    with db_session() as db:  # 카탈로그에서 빠져 판매 중지된 상황
        for item_id in ('eye_monocle', 'hat_crown'):
            db.get(StoreItem, item_id).is_active = False
        db.commit()
    items = {i['item_id']: i for i in client.get('/api/store/items').json()}
    assert items['eye_monocle']['owned'] and items['eye_monocle']['equipped'] and not items['eye_monocle']['on_sale']
    assert 'hat_crown' not in items  # 가지지 않은 판매 중지 아이템은 목록에 없음
    assert items['hat_beret']['on_sale']
    assert client.post('/api/store/items/hat_crown/purchase').status_code == 404
    client.delete('/api/me/avatar/eyewear')
    res = client.put('/api/me/avatar/eyewear', json={'item_id': 'eye_monocle'})  # 다시 입기 가능
    assert res.json()['equipped'] == {'eyewear': 'eye_monocle'}


def test_coin_charge_with_mock_payment(client):
    order = client.post('/api/coins/orders', json={'package_id': 'coins_550'}).json()
    assert (order['coins'], order['amount_krw'], order['status']) == (550, 5000, 'pending')
    res = client.post(f'/api/coins/orders/{order["order_id"]}/confirm',
                      json={'payment_key': 'mock_abc', 'amount_krw': 5000})
    assert res.status_code == 200
    assert res.json()['wallet']['paid_coins'] == 550
    # 같은 주문을 다시 승인해도 코인은 한 번만 지급
    again = client.post(f'/api/coins/orders/{order["order_id"]}/confirm',
                        json={'payment_key': 'mock_abc', 'amount_krw': 5000})
    assert again.status_code == 200
    assert again.json()['wallet']['paid_coins'] == 550


def test_coin_charge_amount_mismatch(client):
    order = client.post('/api/coins/orders', json={'package_id': 'coins_100'}).json()
    res = client.post(f'/api/coins/orders/{order["order_id"]}/confirm',
                      json={'payment_key': 'mock_x', 'amount_krw': 1})
    assert res.status_code == 400
    assert res.json()['error']['code'] == 'AMOUNT_MISMATCH'
    assert client.get('/api/me/wallet').json()['paid_coins'] == 0


def test_coin_charge_payment_failed(client):
    order = client.post('/api/coins/orders', json={'package_id': 'coins_100'}).json()
    res = client.post(f'/api/coins/orders/{order["order_id"]}/confirm',
                      json={'payment_key': 'not_mock', 'amount_krw': 1000})
    assert res.status_code == 402
    res = client.post(f'/api/coins/orders/{order["order_id"]}/confirm',
                      json={'payment_key': 'mock_retry', 'amount_krw': 1000})
    assert res.status_code == 409  # 실패한 주문은 다시 승인하지 않음


def test_other_users_order_hidden(client):
    order = client.post('/api/coins/orders', json={'package_id': 'coins_100'}).json()
    res = client.post(f'/api/coins/orders/{order["order_id"]}/confirm',
                      json={'payment_key': 'mock_x', 'amount_krw': 1000}, headers={'X-Dev-User': 'other'})
    assert res.status_code == 404


def test_unknown_package(client):
    res = client.post('/api/coins/orders', json={'package_id': 'coins_999999'})
    assert res.status_code == 404



def test_concurrent_first_requests_create_one_user(tmp_path):
    '''첫 화면의 동시 요청(아이템·착용·지갑)이 사용자와 지갑을 하나만 만드는지 확인

    - 메모리 DB는 연결 하나를 공유해 동시 접근을 흉내 낼 수 없으므로 파일 DB 사용
    '''
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import sessionmaker

    from app.db import Base, get_db
    from app.main import app
    from app.models import User, UserWallet
    from app.store import catalog

    engine = create_engine(f'sqlite:///{tmp_path / "race.db"}', connect_args={'check_same_thread': False, 'timeout': 15})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        catalog.sync_store_items(db)

    def _get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    try:
        client = TestClient(app, headers={'X-Dev-User': 'racer'})
        paths = ['/api/store/items', '/api/me/avatar', '/api/me/wallet'] * 3
        with ThreadPoolExecutor(max_workers=9) as pool:
            codes = list(pool.map(lambda path: client.get(path).status_code, paths))
        assert codes == [200] * len(paths)
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(User).where(User.nickname == 'racer')) == 1
            assert db.scalar(select(func.count()).select_from(UserWallet)) == 1
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


# --- 장 완료 해금 아이템 ----------------------------------------------------


def finish_chapter(db_session, user_id, chapter_no):
    '''그 장 레슨 1개를 만들고 완료 기록 (레슨 완료 API를 거치지 않은 기존 회원 상황)'''
    with db_session() as db:
        if db.get(LearnChapter, chapter_no) is None:
            db.add(LearnChapter(chapter_no=chapter_no, title=f'{chapter_no}장', required_for_completion=True))
        lesson = LearnLesson(chapter_no=chapter_no, seq=1, title='레슨', drafted_by='team', reviewed=True)
        db.add(lesson)
        db.flush()
        db.add(UserLessonProgress(user_id=user_id, lesson_id=lesson.lesson_id, session_kind='today',
                                  learned_on=datetime(2026, 12, 1).date(), question_ids=[],
                                  completed_at=datetime(2026, 12, 1, tzinfo=timezone.utc)))
        db.commit()


def test_unlock_items_not_for_sale(client, db_session):
    user_id = user_id_of(client, db_session)
    give_coins(db_session, user_id, free=500)
    items = {i['item_id']: i for i in client.get('/api/store/items').json()}
    assert {k: items[k]['unlock_chapter'] for k in ('neck_scarf', 'hand_newspaper', 'eye_sunglasses')} == {
        'neck_scarf': 1, 'hand_newspaper': 2, 'eye_sunglasses': 3}
    assert items['hat_beret']['unlock_chapter'] is None
    assert not items['neck_scarf']['owned'] and items['neck_scarf']['on_sale']  # 잠금 표시로 스토어에 남음
    res = client.post('/api/store/items/neck_scarf/purchase')
    assert res.status_code == 403 and res.json()['error']['code'] == 'ITEM_NOT_FOR_SALE'
    assert client.get('/api/me/wallet').json()['free_coins'] == 500


def test_unlock_items_granted_when_store_opens(client, db_session):
    '''기능 전에 장을 끝낸 회원도 스토어 목록을 불러오면 받음. 끝내지 않은 장의 아이템은 받지 않음'''
    user_id = user_id_of(client, db_session)
    finish_chapter(db_session, user_id, 1)
    finish_chapter(db_session, user_id, 2)
    items = {i['item_id']: i for i in client.get('/api/store/items').json()}
    assert items['neck_scarf']['owned'] and items['hand_newspaper']['owned'] and not items['eye_sunglasses']['owned']
    client.get('/api/store/items')  # 다시 불러와도 중복 지급 없음
    with db_session() as db:
        assert db.query(UserItem).filter(UserItem.user_id == user_id).count() == 2
    res = client.put('/api/me/avatar/neck', json={'item_id': 'neck_scarf'})
    assert res.json() == {'equipped': {'neck': 'neck_scarf'}}
    assert client.get('/api/me/wallet').json()['total_coins'] == 0  # 코인 변화 없음
