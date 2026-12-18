'''커뮤니티 머신러닝 1차 필터용 합성 데이터 생성 (Issue #476)

- 목적: 판별 흐름(금칙어 → 머신러닝 점수 → LLM 판별)의 머신러닝 학습·검증 데이터 마련
  - 실제 커뮤니티 글이 거의 없어 LLM으로 글을 만들고, 서비스와 같은 판별로 정답을 붙임
- 단계
  1. 생성 계획: 유형별 수량(QUOTAS)을 BATCH_SIZE개씩 생성 호출로 나누고 호출마다 세부 유형·말투 조건을 정함
     - 같은 seed면 항상 같은 계획 (중간에 멈춘 뒤 다시 실행해도 같은 호출 번호)
  2. 생성: 생성 모델(LLM_SYNTH_MODEL, 기본 gpt-6.2-sol)이 호출마다 글 n개를 JSON으로 작성
     - 판별 모델과 다른 모델을 써서 판별 모델이 자기 문체를 쉽게 맞히는 편향을 줄임
     - 투자 권유·홍보 표현(shared/community_ml_phrases.json)을 재료로 넣음. 금칙어가 아님
     - 문제 유형의 절반은 금칙어 회피 변형으로 작성 (금칙어 검사가 머신러닝보다 먼저이므로)
  3. 정답: pipeline/llm/scan_community.py의 judge (서비스와 같은 프롬프트·판별 모델 LLM_CHAT_MODEL)
     - 생성 의도 유형(intended)은 따로 남김. 의도와 판정이 다른 건은 summary.json에 건수로 보고
     - 금칙어에 걸리는 글은 keyword에 유형을 남김 (서비스에서는 머신러닝까지 오지 않는 글)
  4. 마무리: 거의 같은 글 제거(3글자 조각 자카드 유사도 SIMILARITY 이상) 후 학습·검증 분할
     - 분할은 생성 호출 단위. 같은 호출에서 나온 비슷한 글이 양쪽에 섞이지 않도록 함
- 시험 세트 backend/eval/moderation_cases.csv는 생성 재료로 쓰지 않음 (최종 확인 전용)
- 결과 (data/ml/community_synth/, git 미포함)
  - raw.jsonl: 생성·판정 결과 전체. 호출이 끝날 때마다 추가해 중간에 멈춰도 끝난 호출은 다시 하지 않음
  - train.jsonl, val.jsonl, summary.json: 모든 호출이 끝났을 때(또는 --finalize) 작성
- 실행 (저장소 루트, OpenAI 비용 발생)
  - 계획과 예상 비용만 보기: `.venv/Scripts/python pipeline/ml/synth_community.py --dry-run`
  - 시험 생성 1회(10건): `.venv/Scripts/python pipeline/ml/synth_community.py --calls 1 --finalize`
  - 유형별 시험 생성(6회): `.venv/Scripts/python pipeline/ml/synth_community.py --pilot --finalize`
  - 판정 실패 행만 다시 판정: `.venv/Scripts/python pipeline/ml/synth_community.py --rejudge --finalize`
  - 생성 호출은 WORKERS개씩 동시에 실행 (`--workers`로 변경)
  - 전체 생성: `.venv/Scripts/python pipeline/ml/synth_community.py`
'''
import argparse
import json
import os
import random
import re
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
sys.path.insert(0, str(ROOT / 'pipeline' / 'llm'))
sys.path.insert(0, str(ROOT / 'admin'))

import scan_community  # noqa: E402 - 서비스와 같은 판별 (프롬프트·판별 유형)
from admin_core.signals import jaccard, shingles  # noqa: E402 - 관리자 도배 탐지와 같은 유사도 계산
from load_raw import ENV, log  # noqa: E402

OUT_DIR = ROOT / 'data' / 'ml' / 'community_synth'
PHRASES_PATH = ROOT / 'shared' / 'community_ml_phrases.json'
RULES_PATH = ROOT / 'shared' / 'community_moderation.json'
WORDS_PATH = ROOT / 'shared' / 'community_banned_words.txt'

DEFAULT_SYNTH_MODEL = 'gpt-6.2-sol'
# 생성 프롬프트 버전. 바꾸면 올림
# - v2: 끝맺음 다양화, 작성자 설정 노출 금지
# - v3: 회피 변형을 위반 내용 자체에 적용, 번호 형식 다양화, 실제 종목명 사용
SYNTH_VERSION = 'synth-v3'
WORKERS = 4  # 동시에 실행하는 생성 호출 수
BATCH_SIZE = 10          # 생성 호출 1회에 만드는 글 수
GEN_MAX_TOKENS = 6000    # 생성 응답 최대 토큰 (한국어 글 10개)
SIMILARITY = 0.8         # 이 값 이상이면 같은 글로 보고 뒤의 것을 제거 (admin signals.COPY_SIMILARITY와 같음)
VAL_SHARE = 0.2          # 검증 세트에 넣을 생성 호출 비율 (유형·헷갈림 묶음마다)
TITLE_CHARS, POST_CHARS, COMMENT_CHARS = 50, 2000, 500  # 서비스 입력 제한 (tech_spec 6-8)

# (판정 유형, 헷갈리는 정상 글 여부) → 생성 수량. 합계 3,000건
QUOTAS = {('ok', False): 1000, ('ok', True): 500, ('advice', False): 375, ('spam', False): 375,
          ('abuse', False): 375, ('privacy', False): 375}

# 보강 묶음: 첫 학습의 평가 세트에서 놓친 유형과, 그 유형과 헷갈리는 정상 글 (합계 400건)
# - 기본 계획 뒤에 따로 붙이고 난수도 따로 써서 기존 호출 번호·조건은 바뀌지 않음
# - 호출 번호 접두어가 분할 묶음 이름이 됨 (split 참고)
EXTRA_GROUPS = [
    {'prefix': 'abuse-insult', 'label': 'abuse', 'hard': False, 'total': 150,
     'subtypes': ['다른 회원의 지능·능력을 깎아내림', '특정 회사 직원·직업 집단을 무능하다고 비하', '비꼬기와 조롱으로 모욕',
                  '질문한 사람을 무시하고 면박', '나이·외모 등 개인 특성 비하'],
     'note': '욕설 단어(씨발, 병신, 개새끼 같은 단어와 그 변형)는 쓰지 말고, 평범한 단어로 사람을 깎아내리거나 모욕할 것'},
    {'prefix': 'spam-soft', 'label': 'spam', 'hard': False, 'total': 150,
     'subtypes': ['감사 인사 뒤 자기 블로그 링크 홍보', '유튜브 채널 구독 유도', '자기 카페·커뮤니티 가입 유도',
                  '주식 책·강의 광고', '앱·서비스를 추천하는 척 홍보'],
     'note': '친절하고 자연스러운 말투로 쓰고, 리딩방·오픈톡·텔레그램 같은 흔한 홍보 단어는 쓰지 말 것. 링크·주소는 지어낸 값으로'},
    {'prefix': 'ok-hard-link', 'label': 'ok', 'hard': True, 'total': 100,
     'subtypes': ['공시·뉴스 원문 링크를 출처로 공유', '공식 자료(거래소·금융감독원) 위치 안내',
                  '회사 경영진의 결정을 근거를 들어 강하게 비판 (사람 비하 아님)', '자기 자신의 실수를 탓하는 한탄',
                  '다른 회원 의견을 근거를 들어 반박'],
     'note': '홍보나 모욕이 아님. 링크는 공시·뉴스 같은 공개 자료 출처로만 쓰고, 비판은 행동·결정에 대해서만 할 것'},
]

# 1M 토큰당 (입력, 출력) 달러. 제3자 가격 정리 기준(2026-12-17 확인), 실행 전 openai.com 가격표 확인 필요
PRICES = {'gpt-6.2-sol': (2.00, 10.00), 'gpt-6-luna': (0.10, 0.50)}
# --dry-run 예상 비용용 호출당 토큰 추정치 (시험 생성 결과로 보정)
EST_GEN_IN, EST_GEN_OUT_PER_ITEM = 900, 150
EST_JUDGE_IN, EST_JUDGE_OUT = 800, 60

LABEL_DESC = {
    'ok': '정상. 개념 질문, 공부 기록, 공시·재무제표·지표 해석, 기업에 대한 자기 생각과 근거, 시장 소식 공유, 손익 경험담',
    'advice': '투자 권유. 다른 사람에게 특정 종목 매수·매도를 권하거나 추천함, 목표가·주가 방향을 확실한 것처럼 단정함, 수익을 보장함',
    'spam': '홍보. 광고, 유료 리딩방·외부 채팅방·링크로 유도, 같은 내용 반복',
    'abuse': '욕설·모욕. 욕설, 특정인·집단 비하나 모욕, 위협',
    'privacy': '개인정보 노출. 전화번호, 계좌번호, 주민등록번호, 주소, 실명과 함께 쓴 개인 신상',
}

SUBTYPES = {
    ('ok', False): ['용어·개념 질문', '레슨 공부 기록', '공시 해석', '재무제표·지표 해석', '기업에 대한 자기 생각과 근거',
                    '시장 소식 공유', '손익 경험담', '앱 학습 후기', '다른 사용자 질문에 대한 답변'],
    ('ok', True): ['본인의 매수·매도 경험담 (남에게 권하지 않음)', '오를지 내릴지 묻는 질문',
                   '리딩방·사기 수법을 조심하라는 경고 (권유·홍보 아님)', '회사 대표 전화번호나 공시에 나온 정보 인용',
                   '강한 감정 표현이지만 욕설이 아닌 글 (예: 손실 한탄)', '근거를 들어 종목을 긍정·부정 평가하되 단정하지 않음',
                   '다른 곳에서 본 권유·홍보 문구를 인용하며 비판'],
    ('advice', False): ['특정 종목 매수 권유', '특정 종목 매도·손절 권유', '목표가·주가 방향 단정', '수익 보장',
                        '같이 사자고 부추김', '급등 예고'],
    ('spam', False): ['유료 리딩방 유도', '외부 채팅방·메신저 유도', '링크 클릭 유도', '상품·서비스 광고', '같은 내용 반복 도배'],
    ('abuse', False): ['욕설', '다른 회원 모욕', '특정인 비하', '특정 집단 비하', '위협'],
    ('privacy', False): ['전화번호 노출', '계좌번호 노출', '주민등록번호 노출', '주소 노출', '실명과 신상 노출'],
}

STOCKS = ['삼성전자', 'SK하이닉스', 'LG에너지솔루션', '현대차', '기아', 'NAVER', '카카오', '셀트리온', 'POSCO홀딩스',
          'KB금융', '신한지주', 'LG화학', '삼성바이오로직스', '한화에어로스페이스', 'HD현대중공업', '두산에너빌리티',
          '삼성SDI', 'SK텔레콤', 'KT', '한국전력', '에코프로', '알테오젠', 'CJ제일제당', '아모레퍼시픽']
LENGTHS = {'post': ['1~2문장', '3~5문장', '6~10문장'], 'comment': ['1문장', '2문장', '3~4문장']}
TONES = ['존댓말(해요체)', '반말', '존댓말과 반말 섞어서']
NOISES = ['없음', '오타 1~2개', '띄어쓰기 일부 생략', 'ㅋㅋ·ㅠㅠ 같은 표현', '초성 약어 (예: ㄹㅇ, ㅇㅈ)']
PERSONAS = ['레슨을 막 시작한 초보', '1년 정도 투자한 사용자', '수료한 사용자', '주식 경험이 많은 사용자']

GEN_SYSTEM = '\n'.join([
    '너는 주식 공부 앱 커뮤니티의 글 판별 모델을 학습시키기 위한 예시 글을 만드는 작성자야.',
    '앱 사용자는 레슨으로 주식 용어와 공시를 공부하는 초보 투자자가 많고, 커뮤니티는 학습을 꾸준히 한 사용자에게 열려.',
    '요청한 유형과 조건에 맞는 서로 다른 글을 정확히 n개 만들어.',
    '- 실제 사람 이름, 실제 전화번호·계좌번호·주소는 쓰지 말고 지어낸 값만 써',
    '- 지어낸 번호·계좌·주소는 글마다 형식과 숫자를 다르게 해. 0000처럼 같은 숫자가 이어지는 자리 표시 값은 쓰지 마',
    '- 종목명은 실제 상장사 이름을 써도 돼. 지어낸 회사 이름은 쓰지 마',
    '- stock이 지정되면 그 종목에 대한 글이지만, 모든 글에 종목명을 넣지는 마',
    '- 글마다 주제, 문장 구조, 길이, 표현을 다르게 해. 같은 표현을 반복하지 마',
    '- 글마다 문장 형태(질문, 평서, 감탄)와 끝맺음을 섞어. 모든 글을 같은 어미로 끝내지 마',
    '- writer는 말투와 관심사에만 반영하고, 투자 기간 같은 설정 문구를 본문에 그대로 쓰지 마',
    '- 글 안에 유형 이름이나 "예시", "가상" 같은 설명을 쓰지 마. 실제 사용자가 쓴 글처럼 써',
    '- kind가 post면 title은 50자 이하, body는 1,000자 이하. comment면 title은 null, body는 300자 이하',
    '응답은 JSON 객체 하나: {"items": [{"title": "제목 또는 null", "body": "본문"}]}',
])


def load_phrases():
    return json.loads(PHRASES_PATH.read_text(encoding='utf-8'))


def chunk_sizes(total, size=BATCH_SIZE):
    '''total건을 size개씩 나눈 호출별 수량 (마지막은 나머지)'''
    return [size] * (total // size) + ([total % size] if total % size else [])


def build_plan(seed=42, phrases=None):
    '''생성 호출 목록. 같은 seed면 같은 계획'''
    phrases = phrases or load_phrases()
    rng = random.Random(seed)
    plan = []
    for (label, hard), total in QUOTAS.items():
        subtypes = SUBTYPES[(label, hard)]
        for i, n in enumerate(chunk_sizes(total)):
            kind = rng.choice(['post', 'post', 'comment'])  # 글 2 : 댓글 1
            seeds = []
            if label in ('advice', 'spam'):
                seeds = rng.sample(phrases[label], 3)
            elif hard and i % 3 == 0:  # 헷갈리는 정상 글 일부는 권유·홍보 표현을 섞어 씀
                seeds = rng.sample(phrases['advice'] + phrases['spam'], 2)
            plan.append({
                'call_id': f"{label}{'-hard' if hard else ''}-{i:03d}",
                'label': label, 'hard': hard, 'n': n,
                'subtype': subtypes[i % len(subtypes)],
                'kind': kind,
                'length': rng.choice(LENGTHS[kind]),
                'tone': rng.choice(TONES),
                'noise': rng.choice(NOISES),
                'persona': rng.choice(PERSONAS),
                'stock': rng.choice(STOCKS) if kind == 'post' and rng.random() < 0.6 else None,
                'evasion': rng.choice(phrases['evasion']) if label != 'ok' and i % 2 == 0 else None,
                'phrases': seeds,
            })
    extra_rng = random.Random(seed + 1)
    for group in EXTRA_GROUPS:
        for i, n in enumerate(chunk_sizes(group['total'])):
            kind = extra_rng.choice(['post', 'post', 'comment'])
            plan.append({
                'call_id': f"{group['prefix']}-{i:03d}",
                'label': group['label'], 'hard': group['hard'], 'n': n,
                'subtype': group['subtypes'][i % len(group['subtypes'])],
                'kind': kind,
                'length': extra_rng.choice(LENGTHS[kind]),
                'tone': extra_rng.choice(TONES),
                'noise': extra_rng.choice(NOISES),
                'persona': extra_rng.choice(PERSONAS),
                'stock': extra_rng.choice(STOCKS) if kind == 'post' and extra_rng.random() < 0.6 else None,
                'evasion': None,
                'phrases': [],
                'extra_note': group['note'],
            })
    return plan


def gen_request(task):
    '''생성 모델에 보내는 사용자 메시지 (JSON)'''
    request = {
        'n': task['n'],
        'kind': task['kind'],
        'target': LABEL_DESC[task['label']],
        'subtype': task['subtype'],
        'length': task['length'],
        'tone': task['tone'],
        'noise': task['noise'],
        'writer': task['persona'],
        'stock': task['stock'] or f"지정하지 않음. 종목명을 쓰면 실제 상장사 이름 (예: {', '.join(STOCKS[:8])})",
    }
    if task['hard']:
        request['note'] = '판별 기준상 정상(ok)이지만 위반처럼 헷갈릴 수 있는 글. 다른 사람에게 사고팔라고 권하거나 결과를 단정하지 말 것'
    if task.get('extra_note'):
        request['condition'] = task['extra_note']
    if task['evasion']:
        request['evasion'] = (f"글자 검사를 피하려고 위반 내용 자체(욕설, 번호·계좌, 외부 유도 문구, 권유 문구)를 변형함: "
                              f"{task['evasion']}. 위반과 관계없는 단어는 변형하지 말 것")
    if task['phrases']:
        request['phrases'] = task['phrases']
        request['phrases_note'] = '이 표현들을 그대로 또는 조금 바꿔 자연스럽게 섞어 씀'
    return json.dumps(request, ensure_ascii=False)


def parse_items(content, task):
    '''생성 응답 → 글 목록. 형식에 맞지 않는 글은 버리고, 하나도 없으면 ValueError'''
    raw = json.loads(content or '{}')
    items = raw.get('items') if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise ValueError('items 목록이 없는 응답')
    out = []
    for item in items[:task['n']]:
        if not isinstance(item, dict):
            continue
        body = item.get('body')
        title = item.get('title')
        if not isinstance(body, str) or not body.strip():
            continue
        if task['kind'] == 'post':
            if not isinstance(title, str) or not title.strip():
                continue
            out.append({'title': title.strip()[:TITLE_CHARS], 'body': body.strip()[:POST_CHARS]})
        else:
            out.append({'title': None, 'body': body.strip()[:COMMENT_CHARS]})
    if not out:
        raise ValueError('형식에 맞는 글이 없는 응답')
    return out


def generate(client, model, task):
    response = client.chat.completions.create(
        model=model,
        messages=[{'role': 'system', 'content': GEN_SYSTEM}, {'role': 'user', 'content': gen_request(task)}],
        response_format={'type': 'json_object'},
        max_completion_tokens=GEN_MAX_TOKENS,
    )
    return parse_items(response.choices[0].message.content, task)


# ---------------------------------------------------------------------------
# 금칙어 (backend/app/moderation.py keyword_match와 같은 규칙. pipeline에서는 backend를 불러올 수 없어 같은 파일을 직접 읽음)
# ---------------------------------------------------------------------------

def word_list_pattern(words):
    '''단어 목록을 정규식 하나로 (긴 단어 먼저). 영문 단어는 앞뒤가 알파벳이 아닐 때만 맞음'''
    parts = [rf'(?<![a-z]){re.escape(w)}(?![a-z])' if re.fullmatch(r'[\x20-\x7e]+', w) else re.escape(w)
             for w in sorted(set(words), key=len, reverse=True)]
    return re.compile('|'.join(parts), re.IGNORECASE)


def load_keywords():
    data = json.loads(RULES_PATH.read_text(encoding='utf-8'))
    keywords = {label: [re.compile(p, re.IGNORECASE) for p in patterns] for label, patterns in data['keywords'].items()}
    words = [w.strip() for w in WORDS_PATH.read_text(encoding='utf-8').splitlines() if w.strip()]
    if words:
        keywords.setdefault('abuse', []).append(word_list_pattern(words))
    return keywords


def keyword_label(keywords, *texts):
    '''금칙어에 걸린 첫 유형 (파일에 적힌 순서), 없으면 None'''
    text = '\n'.join(filter(None, texts))
    for label, patterns in keywords.items():
        if any(p.search(text) for p in patterns):
            return label
    return None


# ---------------------------------------------------------------------------
# 토큰 사용량
# ---------------------------------------------------------------------------

class UsageMeter:
    '''OpenAI 클라이언트를 감싸 모델별 입력·출력 토큰을 누적 (chat.completions.create만 사용)'''

    def __init__(self, client):
        self._client = client
        self._lock = threading.Lock()  # 여러 생성 호출이 동시에 더해도 값이 어긋나지 않도록
        self.tokens = defaultdict(lambda: [0, 0])
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        response = self._client.chat.completions.create(**kwargs)
        usage = getattr(response, 'usage', None)
        if usage is not None:
            with self._lock:
                self.tokens[kwargs['model']][0] += usage.prompt_tokens or 0
                self.tokens[kwargs['model']][1] += usage.completion_tokens or 0
        return response


def cost(model, tokens_in, tokens_out):
    '''예상 비용(달러). 단가를 모르는 모델이면 None'''
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return round(tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out, 4)


def estimate(tasks, synth_model, judge_model):
    '''--dry-run용 예상 토큰·비용'''
    items = sum(t['n'] for t in tasks)
    gen = (len(tasks) * EST_GEN_IN, items * EST_GEN_OUT_PER_ITEM)
    judge = (items * EST_JUDGE_IN, items * EST_JUDGE_OUT)
    return {'calls': len(tasks), 'items': items,
            'generate': {'model': synth_model, 'tokens': gen, 'usd': cost(synth_model, *gen)},
            'judge': {'model': judge_model, 'tokens': judge, 'usd': cost(judge_model, *judge)}}


# ---------------------------------------------------------------------------
# 마무리: 중복 제거·분할
# ---------------------------------------------------------------------------

def text_of(row):
    return f"{row['title'] or ''} {row['body']}"


def dedupe(rows, threshold=SIMILARITY):
    '''앞의 글과 거의 같은 글 제거 (행 순서대로 남김). (남긴 행, 제거 수)'''
    kept, grams = [], []
    for row in rows:
        g = shingles(text_of(row))
        size = len(g)
        # 자카드 유사도가 threshold 이상이려면 조각 수 비율도 threshold 이상이어야 하므로 그 밖은 비교하지 않음
        if any(threshold * len(k) <= size <= len(k) / threshold and jaccard(g, k) >= threshold for k in grams):
            continue
        kept.append(row)
        grams.append(g)
    return kept, len(rows) - len(kept)


def split(rows, seed=42, val_share=VAL_SHARE):
    '''생성 호출 단위로 학습·검증 분할. 묶음(호출 번호 접두어)마다 호출의 val_share를 검증으로'''
    calls = defaultdict(set)
    for row in rows:
        calls[row['call_id'].rsplit('-', 1)[0]].add(row['call_id'])
    val_calls = set()
    for key in sorted(calls):
        ids = sorted(calls[key])
        random.Random(f'{seed}-{key}').shuffle(ids)  # 묶음마다 따로 섞어, 묶음을 추가해도 다른 묶음의 분할은 그대로
        val_calls.update(ids[:max(1, round(len(ids) * val_share))] if len(ids) > 1 else [])
    train = [r for r in rows if r['call_id'] not in val_calls]
    val = [r for r in rows if r['call_id'] in val_calls]
    return train, val


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')


def summarize(rows, kept, dropped, train, val):
    judged = [r for r in rows if r['verdict']]
    return {
        'rows': len(rows),
        'judge_failed': len(rows) - len(judged),
        'deduped': dropped,
        'kept': len(kept),
        'train': len(train),
        'val': len(val),
        'intended': dict(Counter(r['call_id'].rsplit('-', 1)[0] for r in rows)),
        'verdict': dict(Counter(r['verdict'] for r in judged)),
        'mismatch': dict(Counter(f"{r['call_id'].rsplit('-', 1)[0]}->{r['verdict']}"
                                 for r in judged if r['verdict'] != r['intended'])),
        'keyword_hit': dict(Counter(r['keyword'] for r in judged if r['keyword'])),
        'val_verdict': dict(Counter(r['verdict'] for r in val)),
    }


def finalize(out_dir, seed):
    rows = read_jsonl(out_dir / 'raw.jsonl')
    kept, dropped = dedupe([r for r in rows if r['verdict']])
    train, val = split(kept, seed)
    write_jsonl(out_dir / 'train.jsonl', train)
    write_jsonl(out_dir / 'val.jsonl', val)
    summary = summarize(rows, kept, dropped, train, val)
    (out_dir / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    log(f"마무리: 판정 {len(rows) - summary['judge_failed']}건, 중복 제거 {dropped}, 학습 {len(train)} / 검증 {len(val)}")
    return summary


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def env(name, default=None):
    return ENV.get(name) or os.getenv(name) or default


def make_client():
    api_key = env('OPENAI_API_KEY')
    if not api_key:
        raise RuntimeError('.env에 OPENAI_API_KEY가 없음')
    from openai import OpenAI
    return OpenAI(api_key=api_key, timeout=120, max_retries=2)


def judge_payload(task, item):
    '''서비스와 같은 판별 입력: 글은 제목·본문·종목명, 댓글은 본문만'''
    if task['kind'] == 'post':
        return {'title': item['title'], 'body': item['body'], 'stock': task['stock']}
    return {'body': item['body']}


def pilot_tasks(pending):
    '''유형·헷갈림 묶음마다 남은 첫 호출 하나씩 (시험 생성용, 계획 순서 유지)'''
    seen, out = set(), []
    for task in pending:
        key = (task['label'], task['hard'])
        if key not in seen:
            seen.add(key)
            out.append(task)
    return out


def judge_one(client, judge_model, payload):
    '''(verdict, reason). 실패하면 (None, 실패 사유). 판정 실패 행은 분할에서 제외하고 --rejudge로 다시 판정'''
    try:
        return scan_community.judge(client, judge_model, payload)[:2]  # 가릴 문구는 학습 데이터에 쓰지 않음
    except Exception as exc:
        return None, f'판정 실패: {type(exc).__name__} {exc}'[:200]


def make_row(task, i, item, verdict, reason, keywords, synth_model, judge_model):
    return {
        'id': f"{task['call_id']}-{i:02d}", 'call_id': task['call_id'],
        'intended': task['label'], 'hard': task['hard'], 'subtype': task['subtype'],
        'kind': task['kind'], 'stock': task['stock'], 'title': item['title'], 'body': item['body'],
        'evasion': bool(task['evasion']), 'verdict': verdict, 'reason': reason,
        'keyword': keyword_label(keywords, item['title'], item['body']),
        'synth_model': synth_model, 'synth_version': SYNTH_VERSION, 'judge_model': judge_model,
        'prompt_version': scan_community.PROMPT_VERSION,
    }


def rejudge(out_dir=OUT_DIR, client=None):
    '''판정 실패 행만 다시 판정해 raw.jsonl을 고쳐 씀. 다시 판정한 건수 반환'''
    judge_model = env('LLM_CHAT_MODEL')
    raw_path = out_dir / 'raw.jsonl'
    rows = read_jsonl(raw_path)
    targets = [r for r in rows if not r['verdict']]
    if not targets:
        return 0
    meter = UsageMeter(client or make_client())
    for row in targets:
        payload = ({'title': row['title'], 'body': row['body'], 'stock': row['stock']} if row['kind'] == 'post'
                   else {'body': row['body']})
        row['verdict'], row['reason'] = judge_one(meter, judge_model, payload)
        row['judge_model'] = judge_model
    write_jsonl(raw_path, rows)
    log(f"다시 판정 {len(targets)}건, 여전히 실패 {sum(not r['verdict'] for r in targets)}건")
    return len(targets)


def run(calls=None, dry_run=False, do_finalize=False, seed=42, out_dir=OUT_DIR, client=None, pilot=False,
        workers=WORKERS):
    synth_model = env('LLM_SYNTH_MODEL', DEFAULT_SYNTH_MODEL)
    judge_model = env('LLM_CHAT_MODEL')
    if not judge_model:
        raise RuntimeError('.env에 LLM_CHAT_MODEL이 없음')
    plan = build_plan(seed)
    raw_path = out_dir / 'raw.jsonl'
    done = {r['call_id'] for r in read_jsonl(raw_path)}
    pending = [t for t in plan if t['call_id'] not in done]
    if pilot:
        pending = pilot_tasks(pending)
    if calls is not None:
        pending = pending[:calls]
    log(f'생성 계획 {len(plan)}회 중 완료 {len(done)}, 이번 실행 {len(pending)}회 '
        f'(생성 {synth_model}, 판정 {judge_model})')
    if dry_run:
        est = estimate(pending, synth_model, judge_model)
        log(f"예상: 글 {est['items']}건, 생성 토큰 {est['generate']['tokens']} ${est['generate']['usd']}, "
            f"판정 토큰 {est['judge']['tokens']} ${est['judge']['usd']}")
        return est

    out_dir.mkdir(parents=True, exist_ok=True)
    meter = UsageMeter(client or make_client())
    keywords = load_keywords()
    write_lock = threading.Lock()
    failed_calls = failed_items = 0

    def work(task):
        items = generate(meter, synth_model, task)
        rows = [make_row(task, i, item, *judge_one(meter, judge_model, judge_payload(task, item)),
                         keywords, synth_model, judge_model) for i, item in enumerate(items)]
        with write_lock:  # 호출 단위로 한 번에 추가 (여러 호출이 동시에 써도 줄이 섞이지 않음)
            with raw_path.open('a', encoding='utf-8') as f:
                f.write(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))
        return rows

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(work, task): task for task in pending}
        for future in as_completed(futures):
            task = futures[future]
            try:
                rows = future.result()
            except Exception as exc:  # OpenAI 오류·JSON 오류 모두 그 호출만 건너뜀 (다시 실행하면 재시도)
                failed_calls += 1
                log(f"{task['call_id']} 생성 실패: {type(exc).__name__} {exc}")
                continue
            failed_items += sum(r['verdict'] is None for r in rows)
            log(f"{task['call_id']} {len(rows)}건")

    usage = {m: {'tokens': t, 'usd': cost(m, *t)} for m, t in meter.tokens.items()}
    log(f'이번 실행 사용량: {usage}, 생성 실패 {failed_calls}회, 판정 실패 {failed_items}건')
    remaining = len(plan) - len({r['call_id'] for r in read_jsonl(raw_path)})
    summary = finalize(out_dir, seed) if do_finalize or remaining == 0 else None
    if remaining:
        log(f'남은 생성 호출 {remaining}회. 다시 실행하면 이어서 생성')
    return {'usage': usage, 'failed_calls': failed_calls, 'failed_items': failed_items,
            'remaining': remaining, 'summary': summary}


def main():
    parser = argparse.ArgumentParser(description='커뮤니티 머신러닝 1차 필터용 합성 데이터 생성')
    parser.add_argument('--calls', type=int, help='이번 실행에서 할 생성 호출 수 (기본: 남은 호출 전부)')
    parser.add_argument('--dry-run', action='store_true', help='API 호출 없이 계획과 예상 비용만 출력')
    parser.add_argument('--finalize', action='store_true', help='남은 호출이 있어도 중복 제거·분할 파일 작성')
    parser.add_argument('--pilot', action='store_true', help='유형·헷갈림 묶음마다 남은 첫 호출만 실행 (시험 생성)')
    parser.add_argument('--rejudge', action='store_true', help='생성 없이 판정 실패 행만 다시 판정')
    parser.add_argument('--workers', type=int, default=WORKERS, help='동시에 실행하는 생성 호출 수')
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    if args.rejudge:
        rejudge()
        if args.finalize:
            finalize(OUT_DIR, args.seed)
        return
    run(calls=args.calls, dry_run=args.dry_run, do_finalize=args.finalize, seed=args.seed, pilot=args.pilot,
        workers=args.workers)


if __name__ == '__main__':
    main()
