'''관리자 웹 커뮤니티 선동 의심 점수·협조 계정 탐지 테스트 (가상 시나리오, DB 없음)'''
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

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


# ---------------------------------------------------------------------------
# 같은 문구 복사 신호
# ---------------------------------------------------------------------------

PROMO = '900770 곧 대형 계약 발표 예정이라는 이야기가 돌고 있습니다 지금 담아 두면 다음 주 두 배 갑니다'


def copy_posts(users, gap_hours, text=PROMO, stock='900770', start_days=5):
    '''users가 차례로 gap_hours 간격으로 같은 문구(끝만 조금 다르게)를 올린 글 목록'''
    tweaks = ['', ' 진짜입니다', ' 꼭 보세요', '!!', ' 확실함']
    start = NOW - timedelta(days=start_days)
    return [{'post_id': 100 + i, 'user_id': uid, 'stock_code': stock, 'title': '소식', 'body': text + tweaks[i % len(tweaks)],
             'created_at': start + timedelta(hours=gap_hours * i)} for i, uid in enumerate(users)]


def test_copy_ring_grouped_even_when_slow():
    '''하루 넘는 간격(30시간)으로 이어 올려도 72시간 기준 안이면 같은 묶음'''
    posts = copy_posts([31, 32, 33, 34], gap_hours=30)
    clusters = signals.copy_clusters(posts, NOW)
    assert len(clusters) == 1 and clusters[0]['users'] == [31, 32, 33, 34] and clusters[0]['target_stock'] == '900770'
    groups = signals.find_coordinated_groups(posts, [], NOW)
    assert groups[0]['members'] == [31, 32, 33, 34]
    assert any('같은 문구' in r for e in groups[0]['edges'].values() for r in e['reasons'])


def test_copy_needs_min_accounts_and_window():
    assert signals.copy_clusters(copy_posts([31, 32], gap_hours=1), NOW) == []          # 계정 2개
    assert signals.copy_clusters(copy_posts([31, 32, 33], gap_hours=80), NOW) == []     # 간격이 기준보다 김


def test_short_common_phrases_are_not_copies():
    posts = copy_posts([31, 32, 33, 34], gap_hours=1, text='오늘 장 좋네요')
    assert signals.copy_clusters(posts, NOW) == []


def test_untagged_news_sharing_is_not_copy():
    '''종목을 지정하지 않고 같은 기사 문단을 퍼 온 글은 주가 조작 대상이 없어 복사로 보지 않음'''
    news = '한국은행 금융통화위원회는 이번 회의에서 기준금리를 현 수준으로 유지하기로 결정했다고 발표했다'
    posts = copy_posts([41, 42, 43, 44], gap_hours=3, text=news, stock=None)
    assert signals.copy_clusters(posts, NOW) == []


def test_friends_mutual_likes_alone_not_grouped():
    '''서로 글에 빨리 좋아요를 2회씩 누른 친구 사이는 다른 관계가 없으면 묶지 않음'''
    posts, likes = [], []
    for i, (author, liker) in enumerate([(51, 52), (51, 52), (52, 51), (52, 51)]):
        when = NOW - timedelta(days=i + 1)
        posts.append({'post_id': 200 + i, 'user_id': author, 'stock_code': STOCKS[i], 'title': f'메모 {i}',
                      'body': f'공부한 내용 {i}', 'created_at': when})
        likes.append({'post_id': 200 + i, 'user_id': liker, 'created_at': when + timedelta(minutes=3)})
    assert signals.find_coordinated_groups(posts, likes, NOW) == []


def test_simulated_community_detects_all_suspects_with_few_false_alarms():
    '''가상 커뮤니티(정상 약 175명, 세력 약 26명) 3개에서 세력은 모두 검토 목록에 오르고, 정상 오판은 커뮤니티 하나당 5명 이하'''
    import community_sim
    for seed in (1, 2, 3):
        result = community_sim.evaluate(community_sim.make_world(seed))
        assert result['missed'] == 0, result
        assert result['false_alarm'] <= 5, result
