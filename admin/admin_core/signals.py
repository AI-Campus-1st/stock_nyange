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
  - 도배 하한: 본인 글·댓글 중 같은 문구(COPY_SIMILARITY 이상)가 SPAM_MIN_REPEATS개 이상 한 묶음이면 점수 최소 SPAM_FLOOR
    - 종목을 지정하지 않은 도배는 반복 신호 하나만 높아 상한·가중치 때문에 '낮음'으로 묻히는 것 방지
    - COPY_MIN_CHARS보다 짧은 글은 묶음에서 제외 ("감사합니다" 같은 흔한 댓글 반복은 도배로 보지 않음)
  - 같은 문구가 SPAM_ALERT_REPEATS개 이상이면 결과에 spam=True. 관리자 화면 상단에 도배 계정으로 따로 알림 (자동 조치 없음)
- 협조 계정: 아래 관계 중 하나가 있는 계정 쌍을 이어 붙여 묶음
  - 글 등록 직후 서로 좋아요를 주고받음
  - 같은 종목 글을 짧은 간격으로 함께 올림
  - 같은 문구 복사: 여러 계정이 거의 같은 글을 정해진 시간 안에 올림 (COPY_* 기준)
    - 수집한 뉴스(raw_news)와 겹치는 부분은 빼고 비교 (기사만 퍼 온 글은 복사로 보지 않음)
    - 빼고도 묶였지만 기사를 퍼 온 글이 많은 묶음은 "뉴스 기사 포함"으로 표시하고 묶음에는 그대로 남김
      - 남은 같은 문구가 수집 범위(본문 첫 200자) 밖의 기사 본문일 수도, 기사에 덧붙인 홍보 문구일 수도 있어 관리자가 판단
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

# 같은 문구 복사 기준 (기준값은 시험 데이터 비교 결과로 정함: tests/community_sim.py)
COPY_WINDOW_HOURS = 72        # 비슷한 글 두 개를 비교하는 최대 시간 간격 (연달아 이어지면 묶음 전체 기간은 더 길 수 있음)
                              # 6·24·72시간 비교: 72시간만 하루 넘는 간격으로 올리는 묶음까지 잡고, 늘어나는 오판은 정상 약 175명 중 1명 남짓
COPY_SIMILARITY = 0.8         # 이 값 이상이면 같은 문구로 봄 (3글자 조각 자카드 유사도)
COPY_MIN_CHARS = 20           # 공백을 뺀 글자 수가 이보다 짧은 글은 비교하지 않음 ("오늘 장 좋네요" 같은 흔한 짧은 문장 제외)
COPY_MIN_ACCOUNTS = 3         # 같은 문구 묶음에 서로 다른 계정이 이 수 이상이어야 복사로 봄
COPY_TARGET_SHARE = 0.5       # 묶음 글 중 같은 종목을 지정한 글이 이 비율 이상일 때만 복사로 봄 (종목 없는 뉴스 퍼 오기 제외)
NEWS_MATCH_COVER = 0.3        # 게시글 3글자 조각 중 이 비율 이상이 한 기사에서 나오면 그 기사를 퍼 온 것으로 봄
NEWS_LIKE_SHARE = 0.5         # 같은 문구 묶음 글 중 기사를 퍼 온 글이 이 비율 이상이면 "뉴스 기사 포함" 표시
NEWS_LOOKBACK_DAYS = 7        # 분석 기간 시작일보다 이 일수만큼 앞선 뉴스까지 대조
MUTUAL_LIKE_ALONE = 6         # 다른 관계 없이 서로 빠른 좋아요만 있을 때 묶음으로 볼 합계 횟수 (친구 사이 오판 방지)
SPAM_MIN_REPEATS = 3          # 본인의 같은 문구 글·댓글이 이 수 이상이면 도배로 봄 (2개는 실수로 두 번 올린 경우일 수 있어 제외)
SPAM_FLOOR = 0.4              # 도배로 본 계정의 최소 점수 ('주의'). '높음'은 다른 신호가 함께 있어야 함
SPAM_ALERT_REPEATS = 5        # 같은 문구가 이 수 이상이면 '도배 계정'으로 관리자 화면 상단에 알림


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
    '''같은 종목 하루 최다 글 수(5개 이상이면 1)와 본인 글끼리 최대 문장 유사도 중 큰 값

    details의 similar_group: 같은 문구(COPY_SIMILARITY 이상)로 이어지는 가장 큰 글·댓글 묶음의 크기 (도배 하한 판단용)
    '''
    per_day = Counter((p['stock_code'], _day(p['created_at'])) for p in posts if p.get('stock_code'))
    max_per_day = max(per_day.values(), default=0)
    texts = [f'{p.get("title", "")} {p.get("body", "")}' for p in posts] + [c.get('body', '') for c in comments]
    texts = [t for t in texts if t.strip()]
    grams = [shingles(t) for t in texts]
    long_enough = [len(''.join(t.split())) >= COPY_MIN_CHARS for t in texts]
    parent = list(range(len(grams)))  # 같은 문구 글끼리 묶는 union-find

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    max_sim = 0.0
    for i in range(len(grams)):
        for j in range(i + 1, len(grams)):
            sim = jaccard(grams[i], grams[j])
            max_sim = max(max_sim, sim)
            if sim >= COPY_SIMILARITY and long_enough[i] and long_enough[j]:
                parent[root(i)] = root(j)
    groups = Counter(root(i) for i in range(len(grams)) if long_enough[i])
    similar_group = max((n for n in groups.values() if n >= 2), default=0)
    if max_per_day == 0 and len(grams) < 2:
        return None, None
    value = max(clip((max_per_day - 1) / 4), clip((max_sim - 0.5) / 0.4))
    return value, {'max_posts_same_stock_day': max_per_day, 'max_similarity': round(max_sim, 2),
                   'similar_group': similar_group}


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
        if r['similar_group'] >= SPAM_ALERT_REPEATS:
            out.append(f'도배: 같은 문구 글·댓글 {r["similar_group"]}개')
        elif r['similar_group'] >= SPAM_MIN_REPEATS:
            out.append(f'같은 문구 글·댓글 {r["similar_group"]}개 반복 (도배 하한 적용)')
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
    repeats = (details['repetition'] or {}).get('similar_group', 0)
    if repeats >= SPAM_MIN_REPEATS:
        score = max(score, SPAM_FLOOR)
    score = round(min(score, 1.0), 3)
    reasons = reason_texts(details)
    if in_group is not None:
        reasons.append(f'협조 의심 계정 묶음 {in_group}번에 포함')
    return {'user_id': user['user_id'], 'nickname': user.get('nickname', ''), 'score': score, 'level': level_of(score),
            'signals': {k: (None if v is None else round(v, 2)) for k, v in signals.items()}, 'details': details,
            'reasons': reasons, 'posts': len(posts), 'comments': len(comments),
            'repeats': repeats, 'spam': repeats >= SPAM_ALERT_REPEATS}


def score_all(users, posts, comments, moderations, reports, likes, lessons_completed, prices_by_stock, now, days=30, news=()):
    '''최근 days일 활동이 있는 사용자 전체의 점수 (점수 높은 순)

    - moderations: {'post_id' 또는 'comment_id', 'verdict', 'decided_at'}
    - reports: {'post_id' 또는 'comment_id', 'user_id'(신고자), 'created_at'}
    - lessons_completed: {user_id: 완료 레슨 수}
    - news: 같은 문구 복사 판단에서 대조할 뉴스 {'title', 'body_head'} 목록 (없으면 대조하지 않음)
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

    groups = find_coordinated_groups(posts, likes, now, days, news)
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


def news_index(news):
    '''뉴스별 3글자 조각 집합과 역색인(조각 -> 그 조각이 들어 있는 뉴스 번호 목록)

    - news: {'title', 'body_head'} 목록 (raw_news의 제목, 본문 첫 200자)
    - 역색인으로 게시글과 조각이 겹치는 뉴스만 골라 셈 (게시글마다 전체 뉴스와 비교하지 않음)
    '''
    sets = [shingles(f'{n.get("title") or ""} {n.get("body_head") or ""}') for n in news]
    index = defaultdict(list)
    for i, sh in enumerate(sets):
        for piece in sh:
            index[piece].append(i)
    return sets, index


def matched_news(post_shingles, index):
    '''게시글 조각 중 NEWS_MATCH_COVER 이상이 한 기사에서 나온 뉴스 번호 목록

    - 기사 하나 단위로 판단: 뉴스 전체의 조각을 합쳐서 빼면 흔한 단어 조각까지 지워져 홍보 문구도 사라지기 때문
    '''
    if not post_shingles:
        return []
    hits = Counter(i for piece in post_shingles for i in index.get(piece, ()))
    need = NEWS_MATCH_COVER * len(post_shingles)
    return sorted(i for i, n in hits.items() if n >= need)


def copy_clusters(posts, now, days=30, news=()):
    '''같은 문구 묶음: COPY_WINDOW_HOURS 안에 올라온 서로 비슷한 글을 이어 붙이고,
    서로 다른 계정이 COPY_MIN_ACCOUNTS 이상이고 같은 종목을 지정한 글이 COPY_TARGET_SHARE 이상인 묶음만 반환

    - 비교 대상: 제목 + 본문, 공백을 뺀 글자 수 COPY_MIN_CHARS 이상인 글
    - 뉴스 대조: 글이 퍼 온 기사의 조각을 빼고 남은 조각으로 비교
      - 남은 조각이 COPY_MIN_CHARS 글자 분량보다 적으면 비교하지 않음 (기사만 퍼 온 글)
      - 기사 뒤에 같은 홍보 문구를 붙인 글은 홍보 문구가 남아 계속 비교됨
    - 같은 계정의 글끼리는 비교하지 않음 (본인 반복은 repetition 신호에서 봄)
    - 시간순으로 정렬해 시간 간격 안의 글끼리만 비교 (전체 쌍 비교를 피함)
    - 반환 묶음의 news_titles: 묶음 글 중 기사를 퍼 온 글이 NEWS_LIKE_SHARE 이상이면 그 기사 제목(많은 순 최대 3개), 아니면 빈 목록
    '''
    since = now - timedelta(days=days)
    window = timedelta(hours=COPY_WINDOW_HOURS)
    news = list(news)
    news_sets, index = news_index(news)
    min_pieces = COPY_MIN_CHARS - 2   # 글자 n개는 3글자 조각 최대 n-2개
    items = []
    for p in posts:
        text = f'{p.get("title", "")} {p.get("body", "")}'
        if p['created_at'] < since or len(''.join(text.split())) < COPY_MIN_CHARS:
            continue
        pieces = shingles(text)
        found = matched_news(pieces, index)
        if found:
            pieces = pieces - set().union(*(news_sets[i] for i in found))
            if len(pieces) < min_pieces:
                continue
        items.append((p['created_at'], p['post_id'], p['user_id'], pieces, p.get('stock_code'), found))
    items.sort(key=lambda x: x[0])
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, (t_i, _, u_i, g_i, _, _) in enumerate(items):
        for j in range(i + 1, len(items)):
            t_j, _, u_j, g_j, _, _ = items[j]
            if t_j - t_i > window:
                break
            if u_i != u_j and jaccard(g_i, g_j) >= COPY_SIMILARITY:
                parent[find(i)] = find(j)
    members = defaultdict(list)
    for i in range(len(items)):
        members[find(i)].append(items[i])
    clusters = []
    for rows in members.values():
        users = sorted({r[2] for r in rows})
        codes = Counter(r[4] for r in rows if r[4])
        target, tagged = codes.most_common(1)[0] if codes else (None, 0)
        if len(users) >= COPY_MIN_ACCOUNTS and tagged / len(rows) >= COPY_TARGET_SHARE:
            with_news = [r[5] for r in rows if r[5]]
            titles = []
            if len(with_news) / len(rows) >= NEWS_LIKE_SHARE:
                counts = Counter(i for found in with_news for i in found)
                titles = [news[i].get('title') or '' for i, _ in counts.most_common(3)]
            clusters.append({'post_ids': sorted(r[1] for r in rows), 'users': users, 'target_stock': target,
                             'first_at': min(r[0] for r in rows), 'last_at': max(r[0] for r in rows),
                             'news_titles': titles})
    return clusters


def copy_pairs(clusters):
    '''같은 문구 묶음에 함께 들어간 계정 쌍 -> 함께 들어간 묶음 수'''
    pairs = Counter()
    for c in clusters:
        users = c['users']
        for i, a in enumerate(users):
            for b in users[i + 1:]:
                pairs[(a, b)] += 1
    return pairs


def suspicious_pairs(fast, co_post, copied=None, news_copied=None):
    '''묶음으로 볼 계정 쌍과 근거

    - 서로 빠른 좋아요(양방향 각 1회 이상): 다른 관계(동시 작성, 같은 문구)가 함께 있으면 합계 3회 이상,
      좋아요만 있으면 합계 MUTUAL_LIKE_ALONE회 이상 (서로 글을 챙겨 보는 친구 사이를 묶지 않도록)
    - 한쪽 방향 빠른 좋아요 4회 이상
    - 같은 종목 동시 작성 2회 이상
    - 같은 문구 묶음에 함께 들어감 1회 이상
      - news_copied: 그중 "뉴스 기사 포함" 묶음에 함께 들어간 횟수. 묶음에서 빼지 않고 사유에 표시만 함
    '''
    copied = copied or {}
    news_copied = news_copied or {}
    pairs = {}
    keys = {tuple(sorted(k)) for k in fast} | set(co_post) | set(copied)
    for a, b in keys:
        ab, ba = fast.get((a, b), 0), fast.get((b, a), 0)
        co = co_post.get((a, b), 0)
        cp = copied.get((a, b), 0)
        reasons = []
        mutual_min = 3 if (co or cp) else MUTUAL_LIKE_ALONE
        if ab and ba and ab + ba >= mutual_min:
            reasons.append(f'서로 빠른 좋아요 {ab}+{ba}회')
        elif max(ab, ba) >= 4:
            reasons.append(f'한쪽 빠른 좋아요 {max(ab, ba)}회')
        if co >= 2:
            reasons.append(f'같은 종목 {CO_POST_MINUTES}분 안 동시 작성 {co}회')
        nc = news_copied.get((a, b), 0)
        if cp >= 1:
            reasons.append(f'{COPY_WINDOW_HOURS}시간 안 같은 문구 글 {cp}회')
        if nc >= 1:
            reasons.append(f'그중 {nc}회는 뉴스 기사 포함 (같은 문구는 기사 밖 부분)')
        if reasons:
            pairs[(a, b)] = {'fast_likes': ab + ba, 'co_posts': co, 'copies': cp, 'news_like': nc, 'reasons': reasons}
    return pairs


def find_coordinated_groups(posts, likes, now, days=30, news=()):
    '''의심 쌍을 이어 붙인 계정 묶음 (서로 연결된 계정끼리 같은 묶음, 2명 이상)

    - news_titles: 묶음 안 "뉴스 기사 포함" 같은 문구 묶음이 퍼 온 기사 제목 (없으면 빈 목록)
    '''
    fast, co_post = pair_relations(posts, likes, now, days)
    clusters = copy_clusters(posts, now, days, news)
    news_clusters = [c for c in clusters if c['news_titles']]
    pairs = suspicious_pairs(fast, co_post, copy_pairs(clusters), copy_pairs(news_clusters))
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
        titles = list(dict.fromkeys(t for c in news_clusters if c['users'][0] in users for t in c['news_titles']))
        groups.append({'members': sorted(users), 'edges': edges, 'top_stocks': stocks.most_common(3), 'news_titles': titles})
    groups.sort(key=lambda g: (-len(g['members']), g['members']))
    for i, g in enumerate(groups, start=1):
        g['group_id'] = i
    return groups
