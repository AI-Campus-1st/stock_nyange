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

# 오늘 배운 내용 전체를 묻는 표현 (공백을 지운 질문과 비교). 예: 오늘 배운 내용 요약해 줘, 오늘 뭐 배웠어?
# shortcut: 정해 둔 표현만 인식, 놓치는 표현이 많아지면 분류 LLM의 topic으로 옮김
TODAY_PATTERN = re.compile(
    r'(내가|나)?오늘(내가|나)?('
    r'(배운|공부한|학습한|한)?(레슨|내용|단어|용어|거|것|걸|게)(들)?(에서배운(내용|단어|용어|거|것|걸))?(을|를|은|이|만|좀|다|전부|모두)*(요약|정리|복습|알려|설명|뭐|무엇)'
    r'|(뭐|뭘|무엇을|무슨(내용|단어|용어)를?)(배웠|공부했|학습했))'
)

TOPICS = {'finance', 'app_help', 'off_topic'}
KINDS = {'concept', 'fact'}
STOCK_CODE = re.compile(r'^\d{4}[0-9A-Z]\d$')  # 새 종목코드는 다섯째 자리에 영문자가 들어감 (예: 0001A0)
NAME_WITH_CODE = re.compile(r'^(.+?)\s*[(\[]?\s*(\d{4}[0-9A-Z]\d)\s*[)\]]?$')  # '드래곤플라이(030350)'처럼 붙여 쓴 회사명과 코드

COMPANY_MARK = re.compile(r'㈜|\(주\)|주식회사')  # 공시 회사명에는 없는 법인 표시

# 공시 회사명과 다르고 분류 LLM이 종목코드를 빠뜨리는 별칭 → 종목코드. 영문은 대문자로 적음
# '신한', 'KB'처럼 여러 회사를 뜻할 수 있는 이름은 넣지 않음
STOCK_ALIASES = {
    '포스코': '005490',      # POSCO홀딩스
    'POSCO': '005490',
    '엔씨': '036570',        # NC (옛 엔씨소프트)
    'NC소프트': '036570',
    '삼성바이오': '207940',  # 삼성바이오로직스
    '에코프로BM': '247540',  # 에코프로비엠
    'YG': '122870',          # 와이지엔터테인먼트. 'YG PLUS'는 공시 회사명으로 먼저 찾음
}


@dataclass(frozen=True)
class Route:
    topic: str           # finance / app_help / off_topic
    advice: bool         # 매매 판단·추천·가격 전망 질문
    kind: str            # concept(개념 설명) / fact(회사·제도 사실)
    stock: str | None    # 회사명 또는 6자리 종목코드
    search_query: str    # 대화 맥락을 반영한 검색 질문
    stock_code: str | None = None   # LLM이 아는 종목코드. 회사명으로 못 찾을 때만 씀 (별칭 '네이버' 등)
    keywords: tuple[str, ...] = ()  # 근거 본문에 그대로 나올 핵심 단어 (키워드 검색용)


def is_advice_text(question: str) -> bool:
    return bool(ADVICE_PATTERN.search(question))


def is_today_summary(question: str) -> bool:
    '''오늘 배운 내용 전체를 묻는 질문인지. 특정 단어를 묻는 질문('오늘 배운 PER이 뭐야')과 매매 권유는 제외'''
    return bool(TODAY_PATTERN.match(re.sub(r'\s+', '', question))) and not is_advice_text(question)


def parse_route(raw: dict, question: str) -> Route:
    '''LLM 분류 JSON을 검증해 Route로 변환

    - topic이 이상하면 finance로 둠 (차단보다 근거 검색 후 거절이 안전)
    - kind가 이상하면 fact로 둠 (근거 없는 사실 답변을 막는 쪽)
    '''
    topic = raw.get('topic') if raw.get('topic') in TOPICS else 'finance'
    kind = raw.get('kind') if raw.get('kind') in KINDS else 'fact'
    advice = raw.get('advice') is True or is_advice_text(question)
    stock = raw.get('stock')
    stock = COMPANY_MARK.sub('', stock).strip()[:40] or None if isinstance(stock, str) else None
    code = raw.get('stock_code')
    code = code.strip() if isinstance(code, str) and is_stock_code(code.strip()) else None
    joined = NAME_WITH_CODE.match(stock) if stock else None
    if joined:
        stock, code = joined[1], code or joined[2]
    query = raw.get('search_query')
    query = query.strip()[:MAX_QUESTION_CHARS] if isinstance(query, str) and query.strip() else question
    words = raw.get('keywords') if isinstance(raw.get('keywords'), list) else []
    keywords = tuple(dict.fromkeys(w.strip() for w in words if isinstance(w, str) and 2 <= len(w.strip()) <= 20))[:MAX_KEYWORDS]
    if advice and topic == 'off_topic':
        topic = 'finance'  # 종목 매매 질문은 금융 질문이므로 차단 대신 거절 안내
    return Route(topic=topic, advice=advice, kind=kind, stock=stock, stock_code=code, search_query=query, keywords=keywords)


def alias_code(name: str | None) -> str | None:
    '''회사 별칭의 종목코드 (대소문자 무시). 표에 없으면 None'''
    return STOCK_ALIASES.get(name.upper()) if name else None


def is_stock_code(value: str) -> bool:
    return bool(STOCK_CODE.match(value))
