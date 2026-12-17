'''커뮤니티 세력 탐지 시험 데이터 생성과 기준값 비교 (가상 데이터, DB 없음)

- 목적: 실제 커뮤니티 데이터가 쌓이기 전에 탐지 기준값(시간 간격, 유사도, 계정 수)을 비교해 고름
- 가상 커뮤니티 구성 (정답을 알고 있는 데이터)
  - 학습 기록: 커뮤니티 해금 후 학습한 날 수 (signals.account_signal 입력)
    - 커뮤니티는 학습(2주 연속 배지 또는 수료)으로만 열리므로 모든 계정이 해금까지는 학습했다고 가정
    - 정상 사용자도 일부(25%, 꾸준한 사용자 40%)는 해금 후 추가 학습 없이 커뮤니티만 씀
  - 정상 사용자: 여러 종목, 서로 다른 문장
  - 정상이지만 헷갈리는 경우(함정)
    - 한 종목만 꾸준히 공부하는 사용자
    - 같은 뉴스 제목·첫 문단을 각자 퍼 오는 사용자들 (서로 모르는 사이, 절반은 의견 없이 문단만 올림. 한 뉴스는 종목 지정)
    - 서로 글에 빨리 좋아요를 누르는 친구 사이
    - 빨리 수료하고 계속 학습하며 글을 쓰는 새 사용자
  - 세력(정답이 "의심"인 계정)
    - 도배 계정: 한 종목 글을 하루에 몰아서, 거의 같은 문장으로 올림
    - 좋아요 품앗이 묶음: 같은 종목 글을 몇 분 간격으로 올리고 서로 바로 좋아요
    - 문구 복사 묶음: 같은 홍보 문구를 조금씩 바꿔 여러 계정이 올림. 올리는 속도가 다른 세 종류
      (빠름: 30분 안 간격 / 느림: 12~20시간 간격 / 아주 느림: 30~40시간 간격 / 조심: 평소 글을 섞고 6~10시간 간격)
    - 뉴스 위장 묶음: 수집된 기사 문단 뒤에 같은 홍보 문구를 붙여 여러 계정이 올림 (뉴스 대조로 빠지지 않아야 함)
  - 수집 뉴스: 함정과 뉴스 위장 묶음이 퍼 오는 기사 2개가 모두 raw_news에 있다고 가정 (World.news)
- 실행 (저장소 루트): python tests/community_sim.py
  - 기준값 조합마다 여러 번(시드별) 가상 커뮤니티를 만들어 놓친 세력 계정 수, 잘못 의심한 정상 계정 수를 평균으로 출력
- 이 파일은 pytest가 수집하지 않음 (test_로 시작하지 않음). tests/test_admin_signals.py가 make_world를 불러 씀
'''
import random
import sys
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import signals  # noqa: E402

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
STOCKS = [f'{100000 + i * 37:06d}' for i in range(40)]
WORDS = ['유상증자', '감사의견', '영업이익률', '부채비율', '배당', '전환사채', '공시', '실적', '업황', '수주', '환율',
         '금리', '재고', '설비투자', '자사주', '시가총액', '거래량', '분기', '매출', '원가', '경쟁사', '신제품', '규제',
         '수출', '대장주', '변동성', '공포지수', '현금흐름', '자본잠식', '무상증자']
ENDINGS = ['정리해 봤어요', '공부 중이에요', '어떻게 보시나요', '헷갈려서 질문해요', '메모로 남겨요', '찾아본 내용이에요']
NEWS = [('반도체 수출 3개월 연속 증가', '산업통상자원부는 지난달 반도체 수출액이 전년 같은 달보다 크게 늘어 3개월 연속 증가했다고 밝혔다'),
        ('기준금리 동결 결정', '한국은행 금융통화위원회는 이번 회의에서 기준금리를 현 수준으로 유지하기로 결정했다고 발표했다')]
PROMO = ['{s} 곧 대형 계약 발표 예정이라는 이야기가 돌고 있습니다 지금 담아 두면 다음 주 두 배 갑니다 놓치지 마세요',
         '{s} 내부 소식 들었습니다 다음 달 신사업 공개되면 상한가 확실합니다 아직 모르는 사람이 많을 때 들어가세요']
TWEAKS = ['', ' 진짜입니다', ' 꼭 보세요', '!!', ' 확실함', ' 지금']
NEWS_PROMO = '{s} 이 소식 나오면 바로 상한가 갑니다 아직 안 오른 지금 들어가세요'

SUSPECT_KINDS = ('spam', 'like_ring', 'copy_fast', 'copy_slow', 'copy_careful', 'copy_very_slow', 'copy_news')
TRAP_KINDS = ('hobbyist', 'news', 'friend', 'new_learner')


class World:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.users, self.posts, self.comments, self.likes, self.moderations, self.reports = [], [], [], [], [], []
        self.learning, self.kind = {}, {}
        self.news = [{'title': title, 'body_head': lead[:200]} for title, lead in NEWS]
        self._uid, self._pid = 0, 0

    def user(self, kind, age_days, learning_days):
        self._uid += 1
        uid = self._uid
        self.users.append({'user_id': uid, 'nickname': f'{kind}{uid}', 'created_at': NOW - timedelta(days=age_days)})
        self.learning[uid] = learning_days
        self.kind[uid] = kind
        return uid

    def post(self, uid, stock, when, title, body, verdict='ok'):
        self._pid += 1
        self.posts.append({'post_id': self._pid, 'user_id': uid, 'stock_code': stock, 'title': title, 'body': body,
                           'created_at': when, 'status': 'visible'})
        self.moderations.append({'post_id': self._pid, 'comment_id': None, 'verdict': verdict, 'decided_at': when})
        return self._pid

    def like(self, pid, uid, when):
        self.likes.append({'post_id': pid, 'user_id': uid, 'created_at': when})

    def free_text(self):
        '''정상 사용자 글: 단어를 무작위로 골라 서로 겹치지 않는 문장'''
        words = self.rng.sample(WORDS, 4)
        return f'{words[0]}와 {words[1]}', f'{words[2]} 기준으로 {words[3]}를 {self.rng.choice(ENDINGS)} {self.rng.randint(1, 999)}'

    def recent(self, max_days=28):
        return NOW - timedelta(days=self.rng.uniform(0.2, max_days))


def make_world(seed=1, normals=150):
    w = World(seed)
    rng = w.rng

    def resting(share=0.25):
        '''정상 사용자의 해금 후 학습한 날 수. share 비율은 해금 후 학습하지 않음(0)'''
        return 0 if rng.random() < share else rng.randint(1, 10)
    normal_ids = []

    # 정상 사용자
    for _ in range(normals):
        uid = w.user('normal', rng.randint(30, 400), resting())
        normal_ids.append(uid)
        for _ in range(rng.randint(0, 6)):
            title, body = w.free_text()
            w.post(uid, rng.choice(STOCKS + [None]), w.recent(), title, body)

    # 함정 1: 한 종목만 꾸준히 공부 (5명)
    for _ in range(5):
        uid = w.user('hobbyist', rng.randint(100, 400), resting(0.4))
        stock = rng.choice(STOCKS)
        for _ in range(rng.randint(5, 9)):
            title, body = w.free_text()
            w.post(uid, stock, w.recent(), title, body)

    # 함정 2: 같은 뉴스를 각자 퍼 와서 의견 덧붙임 (뉴스마다 6명, 48시간 동안 흩어져 올림)
    for n, (title, lead) in enumerate(NEWS):
        start = w.recent(20)
        stock = rng.choice(STOCKS) if n == 0 else None  # 첫 뉴스는 특정 회사 소식이라 종목을 지정해 올림
        for k in range(6):
            uid = w.user('news', rng.randint(60, 400), resting())
            body = lead if k % 2 else f'{lead} {w.free_text()[1]}'  # 절반은 의견 없이 기사 문단만 그대로 올림
            w.post(uid, stock, start + timedelta(hours=rng.uniform(0, 48)), title, body)

    # 함정 3: 친구 사이 (2쌍), 서로 글에 몇 분 안에 좋아요 2회씩
    for _ in range(2):
        a, b = (w.user('friend', rng.randint(60, 300), resting()) for _ in range(2))
        for author, liker in ((a, b), (b, a)):
            for _ in range(2):
                when = w.recent()
                title, body = w.free_text()
                pid = w.post(author, rng.choice(STOCKS), when, title, body)
                w.like(pid, liker, when + timedelta(minutes=rng.uniform(1, 8)))

    # 함정 4: 가입 직후 열심히 학습하는 새 사용자 (3명)
    for _ in range(3):
        uid = w.user('new_learner', rng.randint(2, 7), rng.randint(5, 10))
        for _ in range(rng.randint(5, 8)):
            title, body = w.free_text()
            w.post(uid, rng.choice(STOCKS), NOW - timedelta(days=rng.uniform(0.1, 2)), title, body)

    # 정상 사용자 사이의 좋아요 (대부분 몇 시간 뒤, 일부는 우연히 빠름)
    everyone_normal = [u['user_id'] for u in w.users if w.kind[u['user_id']] not in SUSPECT_KINDS]
    for p in list(w.posts):
        for liker in rng.sample(everyone_normal, rng.randint(0, 4)):
            if liker != p['user_id']:
                w.like(p['post_id'], liker, p['created_at'] + timedelta(minutes=rng.expovariate(1 / 360)))

    # 세력 1: 도배 계정 (3명)
    for _ in range(3):
        uid = w.user('spam', rng.randint(1, 10), 0)
        stock = rng.choice(STOCKS)
        day = NOW - timedelta(days=rng.uniform(1, 20))
        for k in range(rng.randint(4, 6)):
            pid = w.post(uid, stock, day + timedelta(minutes=40 * k), f'{stock} 지금이 기회',
                         f'{stock} 지금이 기회입니다 다음 주 크게 갑니다 놓치지 마세요{rng.choice(TWEAKS)}',
                         verdict='advice' if k % 2 == 0 else 'ok')
        for reporter in rng.sample(normal_ids, rng.randint(1, 4)):
            w.reports.append({'post_id': pid, 'comment_id': None, 'user_id': reporter, 'created_at': day + timedelta(hours=3)})

    # 세력 2: 좋아요 품앗이 묶음 (2묶음, 3~4명)
    for _ in range(2):
        members = [w.user('like_ring', rng.randint(3, 20), rng.randint(0, 1)) for _ in range(rng.randint(3, 4))]
        stock = rng.choice(STOCKS)
        for r in range(3):
            base = NOW - timedelta(days=rng.uniform(1, 20))
            for i, uid in enumerate(members):
                when = base + timedelta(minutes=6 * i)
                title, body = w.free_text()
                pid = w.post(uid, stock, when, f'{stock} {title}', body)
                for other in members:
                    if other != uid:
                        w.like(pid, other, when + timedelta(minutes=rng.uniform(1, 5)))

    # 세력 3: 문구 복사 묶음 (속도별 1묶음씩, 3~5명). 문구 끝을 조금씩 바꿔 올림
    gaps = {'copy_fast': (0.1, 0.5), 'copy_slow': (12, 20), 'copy_careful': (6, 10), 'copy_very_slow': (30, 40)}
    for kind, (lo, hi) in gaps.items():
        careful = kind == 'copy_careful'
        members = [w.user(kind, rng.randint(30, 90) if careful else rng.randint(3, 20),
                          rng.randint(1, 3) if careful else rng.randint(0, 1)) for _ in range(rng.randint(3, 5))]
        stock = rng.choice(STOCKS)
        for r in range(2):
            text = PROMO[r].format(s=stock)
            when = NOW - timedelta(days=rng.uniform(3, 20))
            for uid in members:
                when += timedelta(hours=rng.uniform(lo, hi))
                w.post(uid, stock, when, f'{stock} 소식', text + rng.choice(TWEAKS))
            # 조심하는 묶음은 평소 글도 섞어 집중도를 낮춤
            if careful:
                for uid in members:
                    for _ in range(3):
                        title, body = w.free_text()
                        w.post(uid, rng.choice(STOCKS), w.recent(), title, body)

    # 세력 4: 뉴스 위장 묶음 (3~4명). 기사 문단 + 같은 홍보 문구, 2~8시간 간격
    members = [w.user('copy_news', rng.randint(3, 20), rng.randint(0, 2)) for _ in range(rng.randint(3, 4))]
    stock = rng.choice(STOCKS)
    title, lead = NEWS[0]
    when = NOW - timedelta(days=rng.uniform(3, 20))
    for uid in members:
        when += timedelta(hours=rng.uniform(2, 8))
        w.post(uid, stock, when, title, f'{lead} {NEWS_PROMO.format(s=stock)}{rng.choice(TWEAKS)}')
    return w


def evaluate(w, with_news=True):
    '''관리자 검토 목록 기준 성적

    - 검토 대상: 의심 점수 "주의" 이상이거나 협조 의심 묶음에 포함된 계정 (관리자 웹의 두 탭에 모두 표시됨)
    - with_news=False: 뉴스가 수집되지 않은 경우(대조할 뉴스 없음)
    '''
    results, groups = signals.score_all(w.users, w.posts, w.comments, w.moderations, w.reports, w.likes, w.learning, {}, NOW,
                                        news=w.news if with_news else ())
    flagged = {r['user_id'] for r in results if r['level'] != '낮음'}
    grouped = {m for g in groups for m in g['members']}
    out = {'missed': 0, 'false_alarm': 0, 'suspects': 0}
    per_kind = {}
    for uid, kind in w.kind.items():
        hit = uid in flagged or uid in grouped
        per_kind.setdefault(kind, [0, 0])
        per_kind[kind][0] += hit
        per_kind[kind][1] += 1
        if kind in SUSPECT_KINDS:
            out['suspects'] += 1
            out['missed'] += not hit
        elif hit:
            out['false_alarm'] += 1
    out['per_kind'] = per_kind
    out['grouped_false'] = sum(1 for uid in grouped if w.kind[uid] not in SUSPECT_KINDS)
    return out


def compare(seeds=range(1, 31), windows=(6, 24, 72), sims=(0.8, 0.9), min_accounts=(2, 3)):
    '''기준값 조합별 평균 성적 (놓친 세력 계정 수, 잘못 의심한 정상 계정 수)'''
    saved = (signals.COPY_WINDOW_HOURS, signals.COPY_SIMILARITY, signals.COPY_MIN_ACCOUNTS)
    rows = []
    try:
        worlds = [make_world(s) for s in seeds]
        for window, sim, accounts in product(windows, sims, min_accounts):
            signals.COPY_WINDOW_HOURS, signals.COPY_SIMILARITY, signals.COPY_MIN_ACCOUNTS = window, sim, accounts
            evals = [evaluate(w) for w in worlds]
            kinds = {}
            for e in evals:
                for k, (hit, n) in e['per_kind'].items():
                    kinds.setdefault(k, [0, 0])
                    kinds[k][0] += hit
                    kinds[k][1] += n
            rows.append({'window': window, 'similarity': sim, 'min_accounts': accounts,
                         'missed': sum(e['missed'] for e in evals) / len(evals),
                         'false_alarm': sum(e['false_alarm'] for e in evals) / len(evals),
                         'suspects': sum(e['suspects'] for e in evals) / len(evals),
                         'detect_rate': {k: round(h / n, 2) for k, (h, n) in kinds.items()}})
    finally:
        signals.COPY_WINDOW_HOURS, signals.COPY_SIMILARITY, signals.COPY_MIN_ACCOUNTS = saved
    return rows


if __name__ == '__main__':
    print('시간(h) 유사도 계정수 | 놓친 세력 / 세력 수 | 잘못 의심한 정상 | 종류별 탐지율')
    for r in compare():
        rates = ' '.join(f'{k}={r["detect_rate"][k]:.2f}' for k in SUSPECT_KINDS + TRAP_KINDS)
        print(f'{r["window"]:>6} {r["similarity"]:>6} {r["min_accounts"]:>5} | {r["missed"]:5.2f} / {r["suspects"]:4.1f} | '
              f'{r["false_alarm"]:5.2f} | {rates}')
