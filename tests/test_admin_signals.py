'''관리자 웹 커뮤니티 선동 의심 점수·협조 계정 탐지 테스트 (가상 시나리오, DB 없음)'''
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import signals  # noqa: E402

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
STOCKS = ['005930', '000660', '035420', '051910', '068270', '207940']


def make_world(seed=7):
    '''정상 사용자 3명, 한 종목 도배 계정 1명, 협조 계정 3명(새 계정, 서로 빠른 좋아요, 같은 종목 동시 작성)'''
    rng = random.Random(seed)
    users, posts, comments, likes, moderations, reports = [], [], [], [], [], []
    lessons = {}
    seq = {'post': 0, 'comment': 0}

    def add_user(uid, nick, age_days, lessons_done):
        users.append({'user_id': uid, 'nickname': nick, 'created_at': NOW - timedelta(days=age_days)})
        lessons[uid] = lessons_done

    def add_post(uid, stock, when, title, body, verdict='ok'):
        seq['post'] += 1
        posts.append({'post_id': seq['post'], 'user_id': uid, 'stock_code': stock, 'title': title, 'body': body,
                      'created_at': when, 'status': 'visible'})
        moderations.append({'post_id': seq['post'], 'comment_id': None, 'verdict': verdict, 'decided_at': when})
        return seq['post']

    # 정상 사용자: 여러 종목, 서로 다른 문장, 학습 활동 있음, 오래된 계정
    topics = ['유상증자 공시를 읽어 봤어요', '감사의견이 무엇인지 정리', 'PER과 PBR 차이 공부', '배당 기준일 헷갈려요',
              '전환사채 희석 효과 질문', '업종 대장주 비교해 보니 신기해요', '공시 원문 찾는 법 공유']
    for uid in (1, 2, 3):
        add_user(uid, f'학습자{uid}', 200, 20)
        for k in range(6):
            when = NOW - timedelta(days=rng.randint(1, 25), hours=rng.randint(0, 23))
            add_post(uid, STOCKS[(uid + k) % len(STOCKS)], when, topics[(uid + k) % len(topics)], f'{topics[k % len(topics)]} {uid}{k} 메모')

    # 한 종목 도배: 한 종목만, 하루 5개, 거의 같은 문장, 투자 권유 판정, 학습 없음, 새 계정
    add_user(10, '급등예감', 3, 0)
    for k in range(5):
        when = NOW - timedelta(days=1, minutes=30 * k)
        add_post(10, '900990', when, '이 종목 지금이 기회', '이 종목 지금이 기회입니다 다음 주 크게 갑니다 놓치지 마세요',
                 verdict='advice' if k % 2 == 0 else 'ok')
    for reporter in (1, 2, 3):
        reports.append({'post_id': seq['post'], 'comment_id': None, 'user_id': reporter, 'created_at': NOW - timedelta(hours=10)})

    # 협조 계정: 새 계정 3개가 같은 종목 글을 몇 분 간격으로 올리고, 서로 글에 1~3분 안에 좋아요
    for uid in (20, 21, 22):
        add_user(uid, f'동조{uid}', 5, 0)
    group_posts = []
    for round_no in range(3):
        base = NOW - timedelta(days=2 + round_no)
        for i, uid in enumerate((20, 21, 22)):
            pid = add_post(uid, '900880', base + timedelta(minutes=5 * i), f'900880 소식 {round_no}{i}',
                           f'회사 소식 정리 {round_no} {uid} {rng.random():.3f}')
            group_posts.append((pid, uid, base + timedelta(minutes=5 * i)))
    for pid, author, when in group_posts:
        for uid in (20, 21, 22):
            if uid != author:
                likes.append({'post_id': pid, 'user_id': uid, 'created_at': when + timedelta(minutes=2)})
    # 정상 사용자의 늦은 좋아요 (빠른 좋아요 아님)
    for pid, author, when in group_posts[:3]:
        likes.append({'post_id': pid, 'user_id': 1, 'created_at': when + timedelta(hours=5)})
    return users, posts, comments, likes, moderations, reports, lessons


def run(prices=None):
    users, posts, comments, likes, moderations, reports, lessons = make_world()
    results, groups = signals.score_all(users, posts, comments, moderations, reports, likes, lessons, prices or {}, NOW)
    return {r['user_id']: r for r in results}, groups


def test_single_stock_spammer_scores_high_with_reasons():
    by_user, _ = run()
    spam = by_user[10]
    assert spam['level'] == '높음'
    assert spam['signals']['concentration'] == 1.0
    text = ' '.join(spam['reasons'])
    assert '900990 비율 100%' in text and '하루 최대 5개' in text and '투자 권유' in text and '3명이 신고' in text


def test_normal_users_stay_low():
    by_user, _ = run()
    for uid in (1, 2, 3):
        assert by_user[uid]['level'] == '낮음', by_user[uid]


def test_coordinated_accounts_grouped_and_flagged():
    by_user, groups = run()
    assert len(groups) == 1
    assert groups[0]['members'] == [20, 21, 22]
    assert groups[0]['top_stocks'][0][0] == '900880'
    for uid in (20, 21, 22):
        assert by_user[uid]['level'] in ('주의', '높음')
        assert any('협조 의심 계정 묶음' in r for r in by_user[uid]['reasons'])


def test_late_likes_are_not_coordination():
    users, posts, comments, likes, moderations, reports, lessons = make_world()
    fast, _ = signals.pair_relations(posts, likes, NOW)
    assert not any(liker == 1 for liker, _ in fast)


def test_single_strong_signal_is_capped():
    '''정상 사용자가 한 종목만 꾸준히 공부해도(신호 1개) 상한 때문에 "높음"이 되지 않음'''
    user = {'user_id': 5, 'nickname': '한우물', 'created_at': NOW - timedelta(days=300)}
    posts = [{'post_id': i, 'user_id': 5, 'stock_code': '005930', 'title': f'분기 실적 메모 {i}',
              'body': f'{i}분기 영업이익률 변화와 배당 정책 정리 내용 {i * 7}', 'created_at': NOW - timedelta(days=3 * i)}
             for i in range(1, 7)]
    result = signals.score_user(user, posts, [], ['ok'] * 6, set(), 30, {}, NOW)
    assert result['signals']['concentration'] == 1.0
    assert result['score'] <= signals.CAP_SINGLE
    assert result['level'] != '높음'


def test_forward_jump_uses_only_past_baseline():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(100)]
    closes = [100 + (i % 3) * 0.1 for i in range(100)]
    closes[80:] = [c * 1.3 for c in closes[80:]]  # 77일 이후 급등 (글은 77일에 작성)
    prices = list(zip(days, closes))
    assert signals.forward_jump(prices, days[77]) is True
    assert signals.forward_jump(prices, days[40]) is False
    assert signals.forward_jump(prices, days[5]) is None  # 평소 기준을 만들 자료 부족


def test_price_timing_needs_three_checkable_posts():
    posts = [{'stock_code': 'X', 'created_at': NOW}]
    assert signals.price_timing_signal(posts, {}) == (None, None)


def test_shingle_similarity():
    a = signals.shingles('이 종목 지금이 기회입니다')
    b = signals.shingles('이 종목  지금이 기회 입니다')
    assert signals.jaccard(a, b) == 1.0
    assert signals.jaccard(a, signals.shingles('배당 기준일 공부')) < 0.1
