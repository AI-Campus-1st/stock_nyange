'''질문 분류 결과 검증과 매매 권유 규칙 (DB·LLM 없이 계산하는 순수 함수)

- LLM 분류 결과는 형식이 어긋날 수 있어 허용값만 받아들이고, 나머지는 안전한 기본값으로 바꿈
- 매매 권유(F-18)는 LLM 판정과 정규식 규칙 중 하나라도 해당하면 권유 질문으로 처리 (한쪽 실수 보완)
'''

import re
from dataclasses import dataclass

MAX_QUESTION_CHARS = 500
MAX_KEYWORDS = 3  # 키워드 검색에 쓰는 핵심 단어 최대 수

# 매매 판단·추천·가격 전망을 묻는 표현 (예: 사도 돼?, 팔까, 매수 타이밍, 추천 종목, 오를까)
ADVICE_PATTERN = re.compile(
    r'(사도\s*(돼|될까|되나)|살까|사야\s*(해|돼|할까)|팔까|팔아야|팔아도|매수할까|매도할까|매수\s*타이밍|매도\s*타이밍'
    r'|들어가도\s*(돼|될까)|추천\s*(종목|해|좀|해줘|해\s*줘)|종목\s*추천|목표\s*주가|오를까|내릴까|떨어질까|급등할\s*종목)'
)

TOPICS = {'finance', 'app_help', 'off_topic'}
KINDS = {'concept', 'fact'}
STOCK_CODE = re.compile(r'^\d{6}$')


@dataclass(frozen=True)
class Route:
    topic: str           # finance / app_help / off_topic
    advice: bool         # 매매 판단·추천·가격 전망 질문
    kind: str            # concept(개념 설명) / fact(회사·제도 사실)
    stock: str | None    # 회사명 또는 6자리 종목코드
    search_query: str    # 대화 맥락을 반영한 검색 질문
    keywords: tuple[str, ...] = ()  # 근거 본문에 그대로 나올 핵심 단어 (키워드 검색용)


def is_advice_text(question: str) -> bool:
    return bool(ADVICE_PATTERN.search(question))


def parse_route(raw: dict, question: str) -> Route:
    '''LLM 분류 JSON을 검증해 Route로 변환

    - topic이 이상하면 finance로 둠 (차단보다 근거 검색 후 거절이 안전)
    - kind가 이상하면 fact로 둠 (근거 없는 사실 답변을 막는 쪽)
    '''
    topic = raw.get('topic') if raw.get('topic') in TOPICS else 'finance'
    kind = raw.get('kind') if raw.get('kind') in KINDS else 'fact'
    advice = raw.get('advice') is True or is_advice_text(question)
    stock = raw.get('stock')
    stock = stock.strip()[:40] if isinstance(stock, str) and stock.strip() else None
    query = raw.get('search_query')
    query = query.strip()[:MAX_QUESTION_CHARS] if isinstance(query, str) and query.strip() else question
    words = raw.get('keywords') if isinstance(raw.get('keywords'), list) else []
    keywords = tuple(dict.fromkeys(w.strip() for w in words if isinstance(w, str) and 2 <= len(w.strip()) <= 20))[:MAX_KEYWORDS]
    if advice and topic == 'off_topic':
        topic = 'finance'  # 종목 매매 질문은 금융 질문이므로 차단 대신 거절 안내
    return Route(topic=topic, advice=advice, kind=kind, stock=stock, search_query=query, keywords=keywords)


def is_stock_code(value: str) -> bool:
    return bool(STOCK_CODE.match(value))
