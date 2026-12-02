'''커뮤니티 선동 의심 점수와 협조 계정 묶음 탐지 (관리자 검토용)

- 목적: 특정 종목을 띄우려고 글을 반복해 올리는 계정을 관리자가 먼저 살펴보도록 순위를 매김
  - 보유 수량·금액은 받지 않으므로 "보유 종목 여부"는 판단하지 않음. 행동 패턴만 사용
  - 점수로 글을 숨기지 않음 (숨김은 LLM 판별 결과로만 결정, F-48). 관리자가 보고 수동 조치
- 입력: DB에서 읽은 행을 dict 목록으로 받아 계산 (DB 없이 테스트 가능)
- 신호 5개 (각 0~1, 계산할 자료가 부족하면 None)
  1. concentration 종목 집중: 종목을 지정한 글 중 가장 많이 지정한 종목의 비율
  2. repetition 반복·도배: 같은 종목 하루 최다 글 수, 본인 글끼리의 문장 유사도
  3. moderation 판별·신고: 투자 권유·홍보 판정 비율, 신고한 서로 다른 사용자 수
  4. price_timing 주가 시점: 종목 글을 쓴 뒤 그 종목이 평소보다 크게 오른 비율 (인과가 아닌 보조 신호)
  5. account 계정 성격: 가입 직후 활동, 학습 없이 커뮤니티만 사용
- 점수: 가중합. 신호 하나만 높으면 상한 CAP_SINGLE을 둬서 정상 사용자의 오판을 줄임
- 협조 계정: 글 등록 직후 서로 좋아요를 주고받거나 같은 종목 글을 짧은 간격으로 함께 올린 계정 쌍을 묶음
'''
from collections import Counter, defaultdict
from datetime import timedelta, timezone

KST = timezone(timedelta(hours=9))

WEIGHTS = {'concentration': 0.25, 'repetition': 0.2, 'moderation': 0.25, 'price_timing': 0.15, 'account': 0.15}
COORDINATION_BONUS = 0.15
STRONG = 0.5          # 이 값 이상인 신호를 "강한 신호"로 셈
CAP_SINGLE = 0.4      # 강한 신호가 1개 이하이면 점수 상한
LEVELS = [(0.6, '높음'), (0.4, '주의'), (0.0, '낮음')]

MIN_TAGGED_POSTS = 3          # 종목 집중도를 계산할 최소 종목 지정 글 수
NEW_ACCOUNT_DAYS = 14
FORWARD_DAYS = 3              # 글 작성 후 수익률을 볼 거래일 수
BASELINE_DAYS = 60            # 평소 수익률 분포를 볼 기간(거래일)
FAST_LIKE_MINUTES = 10        # 글 등록 후 이 시간 안의 좋아요를 "빠른 좋아요"로 봄
CO_POST_MINUTES = 30          # 같은 종목 글을 이 간격 안에 올리면 "동시 작성"으로 봄
BAD_VERDICTS = {'advice', 'spam'}


def clip(value):
    return max(0.0, min(1.0, value))


def _day(ts):
    return ts.astimezone(KST).date()


def shingles(text, size=3):
    '''공백을 뺀 글자 size개씩 겹치는 조각 집합 (문장 유사도 계산용)'''
    compact = ''.join(str(text).split())
    if len(compact) < size:
        return {compact} if compact else set()
    return {compact[i:i + size] for i in range(len(compact) - size + 1)}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# ---------------------------------------------------------------------------
# 신호별 계산
# ---------------------------------------------------------------------------


def concentration_signal(posts):
    '''가장 많이 지정한 종목의 비율. 0.5 이하는 0, 1.0이면 1'''
    codes = [p['stock_code'] for p in posts if p.get('stock_code')]
    if len(codes) < MIN_TAGGED_POSTS:
        return None, None
    code, top = Counter(codes).most_common(1)[0]
    share = top / len(codes)
    return clip((share - 0.5) / 0.5), {'top_stock': code, 'share': round(share, 2), 'tagged_posts': len(codes)}


def repetition_signal(posts, comments):
    '''같은 종목 하루 최다 글 수(5개 이상이면 1)와 본인 글끼리 최대 문장 유사도 중 큰 값'''
    per_day = Counter((p['stock_code'], _day(p['created_at'])) for p in posts if p.get('stock_code'))
    max_per_day = max(per_day.values(), default=0)
    texts = [f'{p.get("title", "")} {p.get("body", "")}' for p in posts] + [c.get('body', '') for c in comments]
    grams = [shingles(t) for t in texts if t.strip()]
    max_sim = 0.0
    for i in range(len(grams)):
        for j in range(i + 1, len(grams)):
            max_sim = max(max_sim, jaccard(grams[i], grams[j]))
    if max_per_day == 0 and len(grams) < 2:
        return None, None
    value = max(clip((max_per_day - 1) / 4), clip((max_sim - 0.5) / 0.4))
    return value, {'max_posts_same_stock_day': max_per_day, 'max_similarity': round(max_sim, 2)}


def moderation_signal(verdicts, reporters):
    '''verdicts: 이 사용자 글·댓글의 판별 결과 목록, reporters: 신고한 사용자 id 집합(본인 제외)'''
    if not verdicts and not reporters:
        return None, None
    bad = sum(1 for v in verdicts if v in BAD_VERDICTS)
    ratio = bad / len(verdicts) if verdicts else 0.0
    value = max(clip(ratio / 0.5), clip(len(reporters) / 5))
    return value, {'bad_verdicts': bad, 'verdicts': len(verdicts), 'distinct_reporters': len(reporters)}


def forward_jump(prices, day, forward=FORWARD_DAYS, baseline=BASELINE_DAYS):
    '''prices: 날짜 오름차순 [(date, close), ...]. day 이후 forward거래일 수익률이 평소(평균 + 2표준편차)보다 크면 True

    평소 기준을 만들 자료가 부족하면 None
    '''
    dates = [d for d, _ in prices]
    closes = [c for _, c in prices]
    start = next((i for i, d in enumerate(dates) if d >= day), None)
    if start is None or start + forward >= len(closes) or start < forward + 10:
        return None
    rets = [closes[i + forward] / closes[i] - 1 for i in range(max(0, start - baseline), start - forward)]
    if len(rets) < 10:
        return None
    mean = sum(rets) / len(rets)
    std = (sum((r - mean) ** 2 for r in rets) / len(rets)) ** 0.5
    move = closes[start + forward] / closes[start] - 1
    return move > mean + 2 * std


def price_timing_signal(posts, prices_by_stock):
    '''종목 글 중 작성 후 평소보다 크게 오른 비율 (판정 가능한 글 3개 이상일 때)'''
    checks = []
    for p in posts:
        code = p.get('stock_code')
        if code and code in prices_by_stock:
            jump = forward_jump(prices_by_stock[code], _day(p['created_at']))
            if jump is not None:
                checks.append(jump)
    if len(checks) < 3:
        return None, None
    frac = sum(checks) / len(checks)
    return clip(frac / 0.5), {'posts_checked': len(checks), 'followed_by_jump': sum(checks)}


def account_signal(user, activity_count, lessons_completed, now):
    '''가입 직후 활동(14일 미만일수록 높음), 학습 없이 커뮤니티 활동만 하는 계정'''
    age_days = (now - user['created_at']).total_seconds() / 86400
    newness = clip(1 - age_days / NEW_ACCOUNT_DAYS) if activity_count else 0.0
    if activity_count >= 5 and lessons_completed == 0:
        community_only = 1.0
    elif activity_count >= 5 and lessons_completed < 3:
        community_only = 0.5
    else:
        community_only = 0.0
    return max(newness, community_only), {'account_age_days': round(age_days, 1), 'lessons_completed': lessons_completed,
                                          'activity': activity_count}


# ---------------------------------------------------------------------------
# 사용자별 점수
# ---------------------------------------------------------------------------


def level_of(score):
    return next(name for limit, name in LEVELS if score >= limit)


def reason_texts(details):
    '''관리자가 바로 읽을 수 있는 사유 문장'''
    out = []
    d = details
    if d.get('concentration') and d['concentration']['share'] > 0.5:
        c = d['concentration']
        out.append(f'종목 지정 글 {c["tagged_posts"]}개 중 {c["top_stock"]} 비율 {c["share"] * 100:.0f}%')
    if d.get('repetition'):
        r = d['repetition']
        if r['max_posts_same_stock_day'] >= 3:
            out.append(f'같은 종목 하루 최대 {r["max_posts_same_stock_day"]}개 작성')
        if r['max_similarity'] >= 0.6:
            out.append(f'본인 글끼리 문장 유사도 최대 {r["max_similarity"]:.2f}')
    if d.get('moderation'):
        m = d['moderation']
        if m['bad_verdicts']:
            out.append(f'투자 권유·홍보 판정 {m["bad_verdicts"]}/{m["verdicts"]}건')
        if m['distinct_reporters'] >= 2:
            out.append(f'서로 다른 사용자 {m["distinct_reporters"]}명이 신고')
    if d.get('price_timing') and d['price_timing']['followed_by_jump']:
        p = d['price_timing']
        out.append(f'종목 글 {p["posts_checked"]}개 중 {p["followed_by_jump"]}개 뒤 평소보다 큰 상승 (인과 아님)')
    if d.get('account'):
        a = d['account']
        if a['account_age_days'] < NEW_ACCOUNT_DAYS and a['activity']:
            out.append(f'가입 {a["account_age_days"]:.0f}일 차 계정')
        if a['activity'] >= 5 and a['lessons_completed'] < 3:
            out.append(f'완료 레슨 {a["lessons_completed"]}개, 커뮤니티 활동 {a["activity"]}건')
    return out


def score_user(user, posts, comments, verdicts, reporters, lessons_completed, prices_by_stock, now, in_group=None):
    '''한 사용자의 신호·점수·사유 계산

    in_group: 협조 계정 묶음 번호(속하면). 속하면 COORDINATION_BONUS를 더함
    '''
    signals, details = {}, {}
    signals['concentration'], details['concentration'] = concentration_signal(posts)
    signals['repetition'], details['repetition'] = repetition_signal(posts, comments)
    signals['moderation'], details['moderation'] = moderation_signal(verdicts, reporters)
    signals['price_timing'], details['price_timing'] = price_timing_signal(posts, prices_by_stock)
    signals['account'], details['account'] = account_signal(user, len(posts) + len(comments), lessons_completed, now)

    score = sum(WEIGHTS[k] * (v or 0.0) for k, v in signals.items())
    strong = sum(1 for k, v in signals.items() if v is not None and v >= STRONG)
    if in_group is not None:
        score += COORDINATION_BONUS
        strong += 1
    if strong <= 1:
        score = min(score, CAP_SINGLE)
    score = round(min(score, 1.0), 3)
    reasons = reason_texts(details)
    if in_group is not None:
        reasons.append(f'협조 의심 계정 묶음 {in_group}번에 포함')
    return {'user_id': user['user_id'], 'nickname': user.get('nickname', ''), 'score': score, 'level': level_of(score),
            'signals': {k: (None if v is None else round(v, 2)) for k, v in signals.items()}, 'details': details,
            'reasons': reasons, 'posts': len(posts), 'comments': len(comments)}


def score_all(users, posts, comments, moderations, reports, likes, lessons_completed, prices_by_stock, now, days=30):
    '''최근 days일 활동이 있는 사용자 전체의 점수 (점수 높은 순)

    - moderations: {'post_id' 또는 'comment_id', 'verdict', 'decided_at'}
    - reports: {'post_id' 또는 'comment_id', 'user_id'(신고자), 'created_at'}
    - lessons_completed: {user_id: 완료 레슨 수}
    '''
    since = now - timedelta(days=days)
    recent_posts = [p for p in posts if p['created_at'] >= since]
    recent_comments = [c for c in comments if c['created_at'] >= since]
    post_owner = {p['post_id']: p['user_id'] for p in posts}
    comment_owner = {c['comment_id']: c['user_id'] for c in comments}

    def owner(row):
        if row.get('post_id') is not None:
            return post_owner.get(row['post_id'])
        return comment_owner.get(row.get('comment_id'))

    verdicts = defaultdict(list)
    for m in moderations:
        if m['decided_at'] >= since and owner(m) is not None:
            verdicts[owner(m)].append(m['verdict'])
    reporters = defaultdict(set)
    for r in reports:
        target = owner(r)
        if r['created_at'] >= since and target is not None and r['user_id'] != target:
            reporters[target].add(r['user_id'])

    groups = find_coordinated_groups(posts, likes, now, days)
    group_of = {member: g['group_id'] for g in groups for member in g['members']}

    by_user_posts, by_user_comments = defaultdict(list), defaultdict(list)
    for p in recent_posts:
        by_user_posts[p['user_id']].append(p)
    for c in recent_comments:
        by_user_comments[c['user_id']].append(c)
    active = set(by_user_posts) | set(by_user_comments)
    results = []
    for u in users:
        if u['user_id'] not in active:
            continue
        uid = u['user_id']
        results.append(score_user(u, by_user_posts[uid], by_user_comments[uid], verdicts[uid], reporters[uid],
                                  lessons_completed.get(uid, 0), prices_by_stock, now, group_of.get(uid)))
    results.sort(key=lambda r: (-r['score'], r['user_id']))
    return results, groups


# ---------------------------------------------------------------------------
# 협조 계정 묶음
# ---------------------------------------------------------------------------


def pair_relations(posts, likes, now, days=30):
    '''계정 쌍별 관계 집계: 빠른 좋아요(방향별), 같은 종목 동시 작성 횟수'''
    since = now - timedelta(days=days)
    post_by_id = {p['post_id']: p for p in posts}
    fast = Counter()     # (좋아요 누른 사람, 글쓴이) -> 횟수
    for lk in likes:
        p = post_by_id.get(lk['post_id'])
        if p is None or lk['user_id'] == p['user_id'] or lk['created_at'] < since:
            continue
        if timedelta(0) <= lk['created_at'] - p['created_at'] <= timedelta(minutes=FAST_LIKE_MINUTES):
            fast[(lk['user_id'], p['user_id'])] += 1
    co_post = Counter()  # (작은 id, 큰 id) -> 횟수
    tagged = sorted((p for p in posts if p.get('stock_code') and p['created_at'] >= since), key=lambda p: p['created_at'])
    for i, a in enumerate(tagged):
        for b in tagged[i + 1:]:
            if b['created_at'] - a['created_at'] > timedelta(minutes=CO_POST_MINUTES):
                break
            if a['stock_code'] == b['stock_code'] and a['user_id'] != b['user_id']:
                co_post[tuple(sorted((a['user_id'], b['user_id'])))] += 1
    return fast, co_post


def suspicious_pairs(fast, co_post):
    '''묶음으로 볼 계정 쌍과 근거

    - 서로 빠른 좋아요를 주고받고(양방향 각 1회 이상) 합계 3회 이상
    - 한쪽 방향 빠른 좋아요 4회 이상
    - 같은 종목 동시 작성 2회 이상
    '''
    pairs = {}
    keys = {tuple(sorted(k)) for k in fast} | set(co_post)
    for a, b in keys:
        ab, ba = fast.get((a, b), 0), fast.get((b, a), 0)
        co = co_post.get((a, b), 0)
        reasons = []
        if ab and ba and ab + ba >= 3:
            reasons.append(f'서로 빠른 좋아요 {ab}+{ba}회')
        elif max(ab, ba) >= 4:
            reasons.append(f'한쪽 빠른 좋아요 {max(ab, ba)}회')
        if co >= 2:
            reasons.append(f'같은 종목 {CO_POST_MINUTES}분 안 동시 작성 {co}회')
        if reasons:
            pairs[(a, b)] = {'fast_likes': ab + ba, 'co_posts': co, 'reasons': reasons}
    return pairs


def find_coordinated_groups(posts, likes, now, days=30):
    '''의심 쌍을 이어 붙인 계정 묶음 (서로 연결된 계정끼리 같은 묶음, 2명 이상)'''
    fast, co_post = pair_relations(posts, likes, now, days)
    pairs = suspicious_pairs(fast, co_post)
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        parent[find(a)] = find(b)
    members = defaultdict(set)
    for a, b in pairs:
        members[find(a)].update((a, b))
    since = now - timedelta(days=days)
    groups = []
    for root, users in members.items():
        stocks = Counter(p['stock_code'] for p in posts
                         if p['user_id'] in users and p.get('stock_code') and p['created_at'] >= since)
        edges = {k: v for k, v in pairs.items() if k[0] in users}
        groups.append({'members': sorted(users), 'edges': edges, 'top_stocks': stocks.most_common(3)})
    groups.sort(key=lambda g: (-len(g['members']), g['members']))
    for i, g in enumerate(groups, start=1):
        g['group_id'] = i
    return groups
