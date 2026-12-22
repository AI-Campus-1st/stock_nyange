'''관리자 웹 사용자 통계·이탈 분석·매출 계산 (DB 없이 계산하는 순수 함수)

- 활동일: user_activity_days (로그인·앱 사용한 날, 한국 시간 날짜)
- DAU·WAU·MAU: 그날 / 그날 포함 최근 7일 / 최근 30일 동안 하루라도 활동한 회원 수
- 이탈: 마지막 활동일이 오늘 기준 CHURN_DAYS일보다 오래된 회원 (가입한 지 CHURN_DAYS일 이상 지난 회원만)
- 이용 기간: 첫 활동일(없으면 가입일)부터 마지막 활동일까지 일수
- 이탈 이유 추정: 탈퇴 설문이 없는 회원도 볼 수 있도록 이탈 직전 행동으로 표시. 원인 단정이 아닌 참고 지표
- 매출: coin_orders의 결제 완료(paid) 주문. 금액은 원 단위
- 데이터 갱신 지연: 파이프라인 단계의 마지막 성공이 주기별 허용 시간(STALE_HOURS)보다 오래되면 지연
'''
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from statistics import median

CHURN_DAYS = 14
LIFETIME_BUCKETS = [(1, '1일'), (7, '2~7일'), (30, '8~30일'), (90, '31~90일'), (10 ** 6, '91일 이상')]

SURVEY_REASONS = {
    'too_hard': '내용이 어려워요', 'too_easy': '내용이 너무 쉬워요', 'no_time': '시간이 없어요',
    'not_useful': '투자에 도움이 안 돼요', 'bugs': '오류·불편이 많아요', 'other_service': '다른 서비스를 써요',
    'privacy': '개인정보가 걱정돼요', 'other': '기타',
}
CHURN_FLAGS = {
    'no_lesson': '가입 후 완료한 레슨 없음',
    'short_use': f'이용 기간 3일 이하',
    'stopped_mid_lesson': '마지막 레슨을 시작만 하고 끝내지 않음',
    'low_accuracy': '단어 테스트 정답률 50% 미만 (10문제 이상)',
    'retry_pile': '다시 나올 단어 10개 이상 쌓임',
    'after_course': '수료 후 이탈',
}


def monday(d):
    return d - timedelta(days=d.weekday())


def days_between(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


# ---------------------------------------------------------------------------
# 활동 사용자 수
# ---------------------------------------------------------------------------


def active_series(activity, start, end):
    '''activity: [(user_id, date)]. 날짜별 DAU·WAU·MAU와 고착도(DAU/MAU)'''
    by_day = defaultdict(set)
    for uid, d in activity:
        by_day[d].add(uid)
    rows = []
    for d in days_between(start, end):
        week = set().union(*(by_day.get(d - timedelta(days=i), set()) for i in range(7)))
        month = set().union(*(by_day.get(d - timedelta(days=i), set()) for i in range(30)))
        dau = len(by_day.get(d, set()))
        rows.append({'date': d, 'dau': dau, 'wau': len(week), 'mau': len(month),
                     'stickiness': round(dau / len(month), 3) if month else 0.0})
    return rows


def new_users_series(users, start, end):
    counts = Counter(u['created_on'] for u in users)
    return [{'date': d, 'new_users': counts.get(d, 0)} for d in days_between(start, end)]


# ---------------------------------------------------------------------------
# 이용 기간과 잔존율
# ---------------------------------------------------------------------------


def lifetimes(users, activity, today, churn_days=CHURN_DAYS):
    '''회원별 첫·마지막 활동일, 활동 일수, 이용 기간, 이탈 여부'''
    days = defaultdict(set)
    for uid, d in activity:
        days[uid].add(d)
    rows = []
    for u in users:
        active = days.get(u['user_id'], set())
        first = min(active) if active else u['created_on']
        last = max(active) if active else u['created_on']
        eligible = (today - u['created_on']).days >= churn_days
        rows.append({'user_id': u['user_id'], 'nickname': u.get('nickname', ''), 'created_on': u['created_on'],
                     'first_active': first, 'last_active': last, 'active_days': len(active),
                     'span_days': (last - first).days + 1, 'days_since_last': (today - last).days,
                     'churned': eligible and (today - last).days > churn_days, 'status': u.get('status', 'active')})
    return rows


def bucket_of(span_days):
    return next(label for limit, label in LIFETIME_BUCKETS if span_days <= limit)


def lifetime_summary(rows):
    '''이용 기간 구간별 회원 수(이탈·활동 중 나눠서)와 중앙값'''
    order = [label for _, label in LIFETIME_BUCKETS]
    table = {label: {'구간': label, '활동 중': 0, '이탈': 0} for label in order}
    for r in rows:
        table[bucket_of(r['span_days'])]['이탈' if r['churned'] else '활동 중'] += 1
    churned = [r['span_days'] for r in rows if r['churned']]
    return [table[label] for label in order], {
        'members': len(rows), 'churned': len(churned),
        'churn_rate': round(len(churned) / len(rows), 3) if rows else 0.0,
        'median_span_churned': median(churned) if churned else None,
        'median_span_all': median([r['span_days'] for r in rows]) if rows else None,
    }


def cohort_retention(users, activity, today, weeks=8):
    '''가입 주별 잔존율: 가입 주를 0주차로 k주차에 하루라도 활동한 비율 (아직 끝나지 않은 주는 None)'''
    days = defaultdict(set)
    for uid, d in activity:
        days[uid].add(d)
    cohorts = defaultdict(list)
    for u in users:
        cohorts[monday(u['created_on'])].append(u['user_id'])
    this_week = monday(today)
    rows = []
    for start in sorted(cohorts)[-weeks:]:
        members = cohorts[start]
        row = {'가입 주': start.isoformat(), '가입자': len(members)}
        for k in range(weeks):
            wk = start + timedelta(weeks=k)
            if wk > this_week:
                row[f'{k}주차'] = None
                continue
            active = sum(1 for uid in members if any(wk <= d < wk + timedelta(days=7) for d in days.get(uid, ())))
            row[f'{k}주차'] = round(active / len(members), 2)
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 이탈 이유 추정
# ---------------------------------------------------------------------------


def lesson_order(chapter_no, seq):
    '''배우는 순서: 1·2장은 이어진 seq로 섞여 있고 3장은 그 뒤 (backend app/learn.py LESSON_ORDER)'''
    return chapter_no not in (1, 2), seq, chapter_no


def churn_flags(life, lessons, words, learning):
    '''이탈 회원 1명의 이탈 직전 행동 표시

    - lessons: 이 회원의 [{'chapter_no', 'seq', 'learned_on', 'completed_at'}]
    - words: {'correct', 'wrong', 'retry'} 합계
    - learning: {'completed_on'} (수료일)
    '''
    flags = []
    done = [x for x in lessons if x['completed_at'] is not None]
    if not done:
        flags.append('no_lesson')
    if life['span_days'] <= 3:
        flags.append('short_use')
    if lessons:
        # 앞 레슨을 마쳐야 다음 레슨을 시작하므로, 같은 날에는 마치지 않은 레슨이 마지막
        last_started = max(lessons, key=lambda x: (x['learned_on'], x['completed_at'] is None,
                                                   *lesson_order(x['chapter_no'], x['seq'])))
        if last_started['completed_at'] is None:
            flags.append('stopped_mid_lesson')
    answered = words.get('correct', 0) + words.get('wrong', 0)
    if answered >= 10 and words.get('correct', 0) / answered < 0.5:
        flags.append('low_accuracy')
    if words.get('retry', 0) >= 10:
        flags.append('retry_pile')
    if learning.get('completed_on'):
        flags.append('after_course')
    stop = max(((x['chapter_no'], x['seq']) for x in done), key=lambda s: lesson_order(*s), default=None)
    return flags, stop


def churn_analysis(life_rows, lessons_by_user, words_by_user, learning_by_user):
    '''이탈 회원 전체의 이탈 직전 행동 집계와 멈춘 지점(마지막 완료 레슨) 분포'''
    flag_counts = Counter()
    stops = Counter()
    detail = []
    churned = [r for r in life_rows if r['churned']]
    for r in churned:
        uid = r['user_id']
        flags, stop = churn_flags(r, lessons_by_user.get(uid, []), words_by_user.get(uid, {}), learning_by_user.get(uid, {}))
        flag_counts.update(flags)
        stops[stop] += 1
        detail.append({**r, 'flags': flags, 'stop': stop})
    flag_rows = [{'이탈 직전 행동': CHURN_FLAGS[k], '회원 수': flag_counts.get(k, 0),
                  '이탈 회원 중 비율': round(flag_counts.get(k, 0) / len(churned), 2) if churned else 0.0} for k in CHURN_FLAGS]
    stop_rows = sorted(({'멈춘 지점': '완료 레슨 없음' if s is None else f'{s[0]}장 {s[1]}번째 레슨', '회원 수': n,
                         '_key': (False, -1, -1) if s is None else lesson_order(*s)} for s, n in stops.items()), key=lambda x: x['_key'])
    for row in stop_rows:
        row.pop('_key')
    return flag_rows, stop_rows, detail


def survey_summary(surveys):
    '''탈퇴 설문: 사유별 응답 수(복수 선택), 이용 기간 구간별 사유'''
    reason_counts = Counter()
    by_bucket = defaultdict(Counter)
    for s in surveys:
        for code in s['reasons'] or ['other']:
            reason_counts[code] += 1
            by_bucket[bucket_of(max(1, s['member_days']))][code] += 1
    total = len(surveys)
    rows = [{'사유': SURVEY_REASONS.get(code, code), '응답 수': n, '응답자 중 비율': round(n / total, 2) if total else 0.0}
            for code, n in reason_counts.most_common()]
    order = [label for _, label in LIFETIME_BUCKETS]
    bucket_rows = [{'이용 기간': b, **{SURVEY_REASONS[c]: by_bucket[b].get(c, 0) for c in SURVEY_REASONS}}
                   for b in order if b in by_bucket]
    return rows, bucket_rows


# ---------------------------------------------------------------------------
# 매출
# ---------------------------------------------------------------------------


def revenue_summary(orders, total_users, start, end, signup_by_user=None):
    '''orders: 결제 완료 주문 [{'user_id', 'package_id', 'amount_krw', 'paid_on'}]. 기간 [start, end] 안만 집계'''
    inside = [o for o in orders if start <= o['paid_on'] <= end]
    daily = Counter()
    monthly = Counter()
    for o in inside:
        daily[o['paid_on']] += o['amount_krw']
        monthly[o['paid_on'].strftime('%Y-%m')] += o['amount_krw']
    by_package = defaultdict(lambda: {'건수': 0, '매출': 0})
    for o in inside:
        by_package[o['package_id']]['건수'] += 1
        by_package[o['package_id']]['매출'] += o['amount_krw']
    payers = {o['user_id'] for o in inside if o['user_id'] is not None}
    total = sum(o['amount_krw'] for o in inside)
    first_purchase_days = []
    if signup_by_user:
        first = {}
        for o in sorted(orders, key=lambda o: o['paid_on']):
            first.setdefault(o['user_id'], o['paid_on'])
        first_purchase_days = [(d - signup_by_user[u]).days for u, d in first.items() if u in signup_by_user and start <= d <= end]
    return {
        'total': total, 'orders': len(inside), 'payers': len(payers),
        'arppu': round(total / len(payers)) if payers else 0,
        'payer_rate': round(len(payers) / total_users, 3) if total_users else 0.0,
        'median_days_to_first_purchase': median(first_purchase_days) if first_purchase_days else None,
        'daily': [{'date': d, '매출': daily.get(d, 0)} for d in days_between(start, end)],
        'monthly': [{'월': m, '매출': monthly[m]} for m in sorted(monthly)],
        'by_package': [{'상품': k, **v} for k, v in sorted(by_package.items(), key=lambda kv: -kv[1]['매출'])],
    }


# ---------------------------------------------------------------------------
# 데이터 갱신 상태
# ---------------------------------------------------------------------------

# 실행 주기별 허용 시간: daily는 하루 1회 실패까지, weekly는 1주 + 하루. local(팀원 PC 수동 실행)은 지연 판단 안 함
STALE_HOURS = {'daily': 36, 'weekly': 24 * 8}


def refresh_state(schedule, last_status, last_success_at, now: datetime):
    '''단계 하나의 갱신 상태 문구: 정상 / 실행 중 / 최근 실행 실패 / 갱신 지연 / 수동 실행'''
    limit = STALE_HOURS.get(schedule)
    if limit is not None and (last_success_at is None or now - last_success_at > timedelta(hours=limit)):
        return '갱신 지연'
    if last_status == 'running':
        return '실행 중'
    if last_status == 'failed':
        return '최근 실행 실패'
    return '정상' if limit is not None else '수동 실행'
