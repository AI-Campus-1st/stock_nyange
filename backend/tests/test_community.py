'''커뮤니티 게시판 1차 테스트: 글·댓글·좋아요 (F-46, F-47)'''

from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.analyst import KST
from app.community import PAGE_SIZE
from app.models import CommunityComment, CommunityPost, CommunityRestriction, StockSector, User, UserLearning
from tests.conftest import user_id_of

OTHER = {'X-Dev-User': 'other'}


def uid(db_session, nickname):
    with db_session() as db:
        return db.scalar(select(User.user_id).where(User.nickname == nickname))


@pytest.fixture
def board(client, db_session):
    '''수료한 회원 2명(tester, other)과 종목 1개'''
    client.get('/api/me/wallet', headers=OTHER)
    with db_session() as db:
        for nickname in ('tester', 'other'):
            user_id = db.scalar(select(User.user_id).where(User.nickname == nickname)) or user_id_of(client, db_session)
            db.add(UserLearning(user_id=user_id, badges=[], completed_on=date(2026, 12, 1)))
        db.add(StockSector(base_date=date(2026, 12, 2), stock_code='005930', stock_name='삼성전자', market='KOSPI',
                           sector_name='반도체', market_cap=900))
        db.commit()
    return client


def age(db_session, minutes=2):
    '''작성 시각을 앞당겨 1분 1건 제한을 피함'''
    with db_session() as db:
        for model in (CommunityPost, CommunityComment):
            for row in db.scalars(select(model)):
                row.created_at = row.created_at.replace(tzinfo=None) - timedelta(minutes=minutes)
        db.commit()


def write(client, title='글', body='본문', stock=None, headers=None):
    return client.post('/api/community/posts', json={'title': title, 'body': body, 'stock_code': stock}, headers=headers)


def test_requires_graduation(client):
    assert client.get('/api/community/posts').json()['error']['code'] == 'COURSE_NOT_COMPLETED'


def test_write_read_edit_delete(board, db_session):
    r = write(board, '  PER 질문  ', '본문', stock='005930')
    post = r.json()
    assert r.status_code == 201 and post['title'] == 'PER 질문' and post['status'] == 'pending'  # 판별 전이라 대기
    assert post['stock'] == {'code': '005930', 'name': '삼성전자'} and post['mine'] and post['comments'] == []
    assert write(board, stock='999999').json()['error']['code'] == 'STOCK_NOT_FOUND'
    assert write(board, title='가' * 51).status_code == 422 and write(board, body='  ').status_code == 422

    other = board.get(f"/api/community/posts/{post['post_id']}", headers=OTHER).json()
    assert other['nickname'] == 'tester' and not other['mine']
    assert board.patch(f"/api/community/posts/{post['post_id']}", json={'title': '남', 'body': '남'},
                       headers=OTHER).json()['error']['code'] == 'FORBIDDEN'
    edited = board.patch(f"/api/community/posts/{post['post_id']}", json={'title': '수정', 'body': '새 본문'}).json()
    assert edited['title'] == '수정' and edited['stock'] is None

    assert board.delete(f"/api/community/posts/{post['post_id']}", headers=OTHER).status_code == 403
    assert board.delete(f"/api/community/posts/{post['post_id']}").status_code == 204
    assert board.get(f"/api/community/posts/{post['post_id']}").json()['error']['code'] == 'POST_NOT_FOUND'


def test_hidden_post_only_for_author(board, db_session):
    post_id = write(board).json()['post_id']
    with db_session() as db:
        db.execute(update(CommunityPost).values(status='hidden', hidden_reason='advice'))
        db.commit()
    assert board.get(f'/api/community/posts/{post_id}', headers=OTHER).json()['error']['code'] == 'POST_NOT_FOUND'
    assert board.get('/api/community/posts?sort=latest', headers=OTHER).json()['items'] == []
    mine = board.get('/api/me/community/posts').json()['items']
    assert [(p['status'], p['hidden_reason']) for p in mine] == [('hidden', 'advice')]  # 내 글에는 숨긴 글과 사유
    assert board.post(f'/api/community/posts/{post_id}/like', headers=OTHER).status_code == 404


def test_sort_window_and_cursor(board, db_session):
    tester = uid(db_session, 'tester')
    today_start = datetime.combine(datetime.now(KST).date(), time(), KST).astimezone(timezone.utc).replace(tzinfo=None)
    with db_session() as db:
        old = CommunityPost(user_id=tester, title='오래된 인기글', body='b', like_count=99, status='visible',
                            created_at=today_start - timedelta(days=40), updated_at=today_start)
        db.add(old)
        for i in range(PAGE_SIZE + 5):  # 좋아요 수가 같은 글 2개씩
            db.add(CommunityPost(user_id=tester, title=f'글{i}', body='b', like_count=i // 2, status='pending',
                                 created_at=today_start - timedelta(hours=i), updated_at=today_start))
        db.commit()

    first = board.get('/api/community/posts').json()
    assert len(first['items']) == PAGE_SIZE and first['next_cursor']
    second = board.get('/api/community/posts', params={'cursor': first['next_cursor']}).json()
    popular = [p['title'] for p in first['items'] + second['items']]
    assert '오래된 인기글' not in popular and len(popular) == PAGE_SIZE + 5 and second['next_cursor'] is None
    assert popular[:3] == ['글24', '글22', '글23']  # 좋아요 많은 순, 같으면 최신순 (판별 대기 글도 표시)
    latest = board.get('/api/community/posts', params={'sort': 'latest'}).json()
    assert latest['items'][0]['title'] == '글0'
    rest = board.get('/api/community/posts', params={'sort': 'latest', 'cursor': latest['next_cursor']}).json()
    assert rest['items'][-1]['title'] == '오래된 인기글'  # 최신순은 기간 제한 없음
    assert board.get('/api/community/posts', params={'cursor': 'x'}).json()['error']['code'] == 'INVALID_CURSOR'


def test_stock_board(board, db_session):
    write(board, '삼성 글', stock='005930')
    age(db_session)
    write(board, '전체 글')
    items = board.get('/api/community/posts', params={'stock': '005930'}).json()['items']
    assert [p['title'] for p in items] == ['삼성 글']
    assert board.get('/api/community/posts', params={'stock': '999999'}).json()['error']['code'] == 'STOCK_NOT_FOUND'


def test_comments_and_likes(board, db_session):
    post_id = write(board).json()['post_id']
    r = board.post(f'/api/community/posts/{post_id}/comments', json={'body': '좋은 글이에요'}, headers=OTHER)
    comment = r.json()
    assert r.status_code == 201 and comment['nickname'] == 'other' and comment['status'] == 'pending'
    assert board.post(f'/api/community/posts/{post_id}/comments', json={'body': '가' * 501}).status_code == 422
    assert board.patch(f"/api/community/comments/{comment['comment_id']}", json={'body': '남'}).status_code == 403
    edited = board.patch(f"/api/community/comments/{comment['comment_id']}", json={'body': '고침'}, headers=OTHER)
    assert edited.json()['body'] == '고침'
    detail = board.get(f'/api/community/posts/{post_id}').json()
    assert detail['comment_count'] == 1 and [c['body'] for c in detail['comments']] == ['고침']
    assert board.delete(f"/api/community/comments/{comment['comment_id']}", headers=OTHER).status_code == 204
    assert board.get(f'/api/community/posts/{post_id}').json()['comment_count'] == 0

    assert board.post(f'/api/community/posts/{post_id}/like', headers=OTHER).json() == {'liked': True, 'like_count': 1}
    assert board.post(f'/api/community/posts/{post_id}/like').json() == {'liked': True, 'like_count': 2}
    assert board.get(f'/api/community/posts/{post_id}').json()['liked']
    assert board.post(f'/api/community/posts/{post_id}/like').json() == {'liked': False, 'like_count': 1}  # 취소


def test_write_limits(board, db_session):
    assert write(board).status_code == 201
    second = write(board)
    assert second.status_code == 429 and second.json()['error']['message'] == '잠시 후 다시 써 주세요'
    age(db_session)
    post_id = write(board).json()['post_id']
    age(db_session)
    # 글·댓글 합산: 오늘 2건 + 댓글 18건 = 20건
    with db_session() as db:
        tester = db.scalar(select(User.user_id).where(User.nickname == 'tester'))
        start = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        for i in range(18):
            db.add(CommunityComment(post_id=post_id, user_id=tester, body='c', status='pending', created_at=start,
                                    updated_at=start))
        db.commit()
    today_start = datetime.combine(datetime.now(KST).date(), time(), KST).astimezone(timezone.utc)
    if datetime.now(timezone.utc) - today_start > timedelta(minutes=10):  # 한국 자정 직후에는 앞의 글이 어제 것이 됨
        over = write(board)
        assert over.status_code == 429 and over.json()['error']['message'] == '오늘은 더 쓸 수 없어요'
    assert write(board, headers=OTHER).status_code == 201  # 회원별로 따로 셈


def test_admin_restrictions(board, db_session):
    other = uid(db_session, 'other')
    with db_session() as db:
        db.add(CommunityRestriction(user_id=other, kind='write_ban', reason='도배'))
        db.commit()
    banned = write(board, headers=OTHER)
    assert banned.status_code == 403 and banned.json()['error']['code'] == 'WRITE_BANNED'
    with db_session() as db:
        db.execute(update(CommunityRestriction).values(revoked_at=datetime.now(timezone.utc)))  # 해제
        db.add(CommunityRestriction(user_id=other, kind='write_limit', daily_limit=1, reason='제한'))
        db.commit()
    assert write(board, headers=OTHER).status_code == 201
    age(db_session)
    assert write(board, headers=OTHER).json()['error']['message'] == '오늘은 더 쓸 수 없어요'
