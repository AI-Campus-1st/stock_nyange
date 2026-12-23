'''근거 검색 (F-13): public_docs 벡터 검색, 재정렬, 출처 카드

- PgVectorRetriever: PostgreSQL + pgvector 전용 (코사인 거리 연산자 <=>)
- 재정렬·출처 카드 생성은 DB 없이 계산하는 순수 함수라 테스트에서 바로 확인
- 검색 결과는 챗봇 답변으로 다시 저장하지 않음 (6-3 9번)
'''

import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.chat.guard import is_stock_code

SEARCH_LIMIT = 20         # 벡터 검색 후보 수
TOP_K = 6                 # 답변 생성에 넘기는 근거 수
COMPLETED_CHAPTER_BOOST = 0.03  # 사용자가 완료한 챕터의 학습 자료 가중치
OFFICIAL_BOOST = 0.05     # 사실 질문에서 공시·보도자료·심화 문제 가중치 (학습 자료보다 DB 원문 우선)
MAX_DISCLOSURES_NO_CORP = 0  # 회사를 못 찾은 질문의 근거 중 공시 최대 수. 질문과 무관한 매매거래정지 같은 공시가 제도 보도자료 자리를 차지해 제외
MAX_PRESS_CHUNKS_PER_DOC = 2  # 같은 보도자료(같은 날짜·제목, 기관별 중복 게시 포함)의 근거 최대 청크 수
TITLE_SUFFIXES = '일|기간|시점|날짜'  # 제목 검색 전 핵심 단어 끝에서 떼는 날짜·기간 접미어
MAX_FOLLOWUPS = 1         # '예정' 근거 뒤에 더하는 실제 시행·출범 보도자료 수
MAX_TOPIC_EXTRAS = 2      # 회사 없는 질문에 더하는 같은 주제 보도자료 수 (기간·경과 질문의 시작·변경·종료 자료 보완)
MAX_MATCHED_PRESS = 3     # 질문의 회사명이 들었거나 질문 날짜에 발표한 보도자료를 근거 뒤에 더하는 최대 청크 수 (신규상장·사이드카처럼 공시에 없는 사실 보완)
MAX_CORP_KEYWORD = 3      # 회사 질문의 핵심 단어를 담은 그 회사 공시를 근거 뒤에 더하는 최대 청크 수 (제목에 없는 지정 사실처럼 의미 검색 순위가 낮은 공시 보완)
MAX_RECENT_KINDS = 2      # '최근' 질문에서 최신 공시를 찾는 공시 종류 수 (유사도 1위 종류가 '신탁계약 해지'처럼 질문과 다른 경우 대비)
MAX_RECENT_DATES = 3      # 종류를 정하지 않은 '최근 공시 알려 줘'에 넣는 최신 접수일 수
MAX_RECENT_CHUNKS = 4     # 최신 공시의 접수일마다 넣는 최대 청크 수 (공시마다 3청크까지)
DATE_BOOST = 0.1          # 질문에 적힌 날짜와 발표일이 같은 문서 가중치 (같은 회사의 비슷한 공시 중 그날 공시 우선)
RECENCY_BOOST = 0.03      # 사실 질문에서 오늘 발표한 공시·보도자료 가중치. RECENCY_DAYS에 걸쳐 0까지 줄어듦
RECENCY_DAYS = 730        # 최신 가중치가 0이 되는 경과 일수 (2년 지난 자료는 유사도로만 비교)
KEYWORD_BOOST = 0.05     # 회사 없는 질문에서 핵심 단어를 2개 이상 담은 문서 가중치 (의미 검색이 놓친 긴 보도자료 속 단어 보완)
HNSW_EF_SEARCH = 1000     # 벡터 검색 후보 탐색 폭. 200이면 정확 검색 1위(유사도 0.605)를 놓침, 1000은 정확 검색과 같고 검색 20ms 안팎
MAX_GLOSSARY_TERMS = 2   # 질문에 든 사전 단어 중 근거로 넣는 최대 단어 수
OFFICIAL_TYPES = {'disclosure', 'press'}
SOURCE_LABELS = {'lesson': '학습 자료', 'disclosure': '공시', 'press': '보도자료', 'web': '웹 검색'}


@dataclass(frozen=True)
class Chunk:
    doc_id: int
    source_type: str      # lesson / disclosure / press
    source_key: str
    content: str
    title: str
    url: str
    published_at: date
    publisher: str | None
    chapter_no: int | None
    score: float          # 코사인 유사도 (1 - 코사인 거리)
    official: bool = False  # 공시·보도자료 원문을 담은 학습 자료 (심화 문제: 실제 자료 지문 포함)


@dataclass(frozen=True)
class Filing:
    key: str              # 접수번호 (public_docs.source_key, 항목 표는 뒤에 ':table')
    kind: str             # 보고서명에서 [기재정정] 같은 머리표와 공백을 뺀 공시 종류
    filed_on: date
    corrected: bool       # 정정 공시 여부


class Retriever(Protocol):
    def find_corp(self, stock: str) -> str | None: ...

    def corp_name(self, corp_code: str) -> str | None: ...

    def completed_chapters(self, user_id: int) -> set[int]: ...

    def search(self, query_vector: list[float], corp_code: str | None, limit: int,
               dates: frozenset[date] = frozenset(), no_disclosures: bool = False) -> list[Chunk]: ...

    def keyword_search(self, query_vector: list[float], keywords: tuple[str, ...], limit: int) -> list[Chunk]: ...

    def title_search(self, query_vector: list[float], words: tuple[str, ...], limit: int) -> list[Chunk]: ...

    def followup_search(self, query_vector: list[float], words: tuple[str, ...], after: date, dates: tuple[str, ...],
                        limit: int) -> list[Chunk]: ...

    def press_search(self, query_vector: list[float], names: tuple[str, ...], dates: frozenset[date], limit: int) -> list[Chunk]: ...

    def corp_keyword_search(self, query_vector: list[float], corp_code: str, words: tuple[str, ...], limit: int) -> list[Chunk]: ...

    def filings(self, corp_code: str) -> list[Filing]: ...

    def recent_chunks(self, query_vector: list[float], corp_code: str, keys: list[str]) -> list[Chunk]: ...

    def find_term(self, candidates: list[str]) -> list[dict]: ...

    def glossary_chunks(self, text: str) -> list[Chunk]: ...

    def head_chunks(self, source_keys: list[str]) -> list[Chunk]: ...


def pick_glossary(chunks: list[Chunk], max_terms: int = MAX_GLOSSARY_TERMS) -> list[Chunk]:
    '''질문에 든 사전 단어의 문서 중 긴 단어 우선 max_terms개. 더 긴 단어에 포함된 단어는 제외 (상장예비심사가 있으면 상장 제외)'''
    by_term: dict[str, list[Chunk]] = {}
    for c in chunks:
        by_term.setdefault(c.source_key.split(':')[1], []).append(c)
    kept: list[str] = []
    for term in sorted(by_term, key=len, reverse=True):
        if len(kept) < max_terms and not any(term in k for k in kept):
            kept.append(term)
    return [c for term in kept for c in by_term[term]]


def english_in(english: str, text_: str) -> bool:
    '''영어 이름이 글에 따로 쓰였는지 (대소문자 구분). 앞뒤가 영문이면 다른 단어의 일부로 봄 (IRP 속 IR 제외)'''
    return re.search(rf'(?<![A-Za-z]){re.escape(english)}(?![A-Za-z])', text_) is not None


def merge_glossary(glossary: list[Chunk], chunks: list[Chunk], top_k: int = TOP_K) -> list[Chunk]:
    '''사전 문서를 맨 앞에 두고 검색 결과와 합쳐 top_k개 (같은 문서는 한 번)'''
    keys = {c.source_key for c in glossary}
    return (glossary + [c for c in chunks if c.source_key not in keys])[:top_k]


def is_official(c: Chunk) -> bool:
    '''사실 질문 근거로 인정하는 문서 (F-15): 공시·보도자료, 또는 그 원문을 지문으로 담은 심화 문제'''
    return c.source_type in OFFICIAL_TYPES or c.official


DATE_PATTERN = re.compile(r'(20\d{2})\s*(?:년\s*|[-./]\s*)(\d{1,2})\s*(?:월\s*|[-./]\s*)(\d{1,2})\s*일?')


def question_dates(text_: str) -> frozenset[date]:
    '''질문에 적힌 연·월·일 날짜 (2024년 4월 3일, 2024-04-03, 2024.4.3). 없는 날짜는 버림
    shortcut: 연·월만 적은 질문(2024년 4월)은 날짜로 보지 않음, 월 단위 질문이 많으면 기간 검색 추가'''
    found = set()
    for y, m, d in DATE_PATTERN.findall(text_):
        try:
            found.add(date(int(y), int(m), int(d)))
        except ValueError:
            pass
    return frozenset(found)


def merge_results(results: list[list[Chunk]]) -> list[Chunk]:
    '''여러 검색 결과를 합침. 같은 청크는 높은 유사도 하나만'''
    best: dict[int, Chunk] = {}
    for chunks in results:
        for c in chunks:
            if c.doc_id not in best or c.score > best[c.doc_id].score:
                best[c.doc_id] = c
    return list(best.values())


def with_heads(chunks: list[Chunk], heads: list[Chunk]) -> list[Chunk]:
    '''공시 청크 앞에 같은 공시의 머리 청크(결정 요약 표)를 넣음. 이미 있으면 넣지 않음

    - 비슷한 공시가 많으면 반복되는 부속 조항 청크가 유사도에서 앞서 머리 청크가 근거에 못 들어가는 경우 대비
    - 머리 청크의 유사도는 함께 뽑힌 청크의 값으로 둠
    '''
    by_key = {h.source_key: h for h in heads}
    added, out = {c.doc_id for c in chunks}, []
    for c in chunks:
        head = by_key.get(c.source_key) if c.source_type == 'disclosure' else None
        if head and head.doc_id not in added:
            out.append(replace(head, score=c.score))
            added.add(head.doc_id)
        out.append(c)
    return out


def press_key(c: Chunk) -> tuple[date, str]:
    '''같은 보도자료 판별 키: 발표일 + 제목의 한글·숫자 앞 12자 (금융위·금감원이 같은 보도를 따로 게시해도 같은 키)'''
    return c.published_at, re.sub(r'\[.*?\]|[^가-힣0-9]', '', c.title)[:12]


def title_words(keywords: tuple[str, ...]) -> tuple[str, ...]:
    '''핵심 단어를 띄어쓰기 단위로 나누고 날짜·기간 접미어를 뗌 ('공매도 재개일' → 공매도, 재개). 2글자 이상 단어만
    - 분류 LLM이 '재개일'처럼 만들면 제목 '공매도를 전면 재개합니다'와 맞지 않아 같은 주제 보도자료를 놓침'''
    words = (re.sub(rf'(?<=..)(?:{TITLE_SUFFIXES})$', '', w) for k in keywords for w in k.split())
    return tuple(dict.fromkeys(w for w in words if len(w) >= 2))


def keyword_anchor(chunks: list[Chunk], by_keyword: list[Chunk], keywords: tuple[str, ...]) -> list[Chunk]:
    '''키워드 검색 최상위 청크가 근거의 어느 청크보다 핵심 단어를 많이 담으면 그 1건을 근거 뒤에 붙임
    - by_keyword는 담은 단어 수, 유사도 순 (keyword_search)
    - '개인투자자' 같은 단어에 끌린 관계없는 자료가 상위를 채워 실제 주제 자료가 빠지는 경우 보완
    - '2개 이상 담은 청크가 없을 때'로 하면 단어가 3개일 때 '개인투자자·공매도'만 담은 자료로 조건이 채워져 놓침'''
    hits = lambda c: sum(k in c.content for k in keywords)
    ids = {c.doc_id for c in chunks}
    top = next((c for c in by_keyword if c.doc_id not in ids), None)
    if not top or hits(top) <= max(map(hits, chunks), default=0):
        return chunks
    return chunks + [top]


def topic_extras(chunks: list[Chunk], related: list[Chunk], limit: int = MAX_TOPIC_EXTRAS) -> list[Chunk]:
    '''근거에 없는 같은 주제 보도자료를 문서당 1청크, limit개까지 근거 뒤에 붙임 (related는 유사도 순)'''
    seen, out = {press_key(c) for c in chunks if c.source_type == 'press'}, list(chunks)
    for c in related:
        if len(out) - len(chunks) >= limit:
            break
        if press_key(c) not in seen:
            seen.add(press_key(c))
            out.append(c)
    return out


def append_new(chunks: list[Chunk], extras: list[Chunk], limit: int | None = None) -> list[Chunk]:
    '''근거에 없는 청크만 뒤에 붙임. limit을 주면 그 수까지'''
    ids = {c.doc_id for c in chunks}
    return chunks + [c for c in extras if c.doc_id not in ids][:limit]


RECENT_PATTERN = re.compile(r'최근|최신|요즘|마지막')
ANY_KIND = re.compile(r'(?:최근|최신|주요|공시|내용|목록|자료|소식)+')


# 공시 종류를 담지 않은 질문 단어: ANY_KIND 단어와 조사, 묻는 말
ANY_KIND_TOKEN = re.compile(
    r'(?:최근|최신|요즘|마지막|가장|제일|주요|공시|내용|목록|자료|소식)+'
    r'(?:에|의|은|는|이|가|을|를|들|로|으로|엔|에는|한|했어|된|야|이야|좀)?'
    r'|(?:알려|말해|보여|정리해|요약해|설명해)(?:줘|줄래|주세요)?|주세요|에서|에서는'
    r'|무슨|어떤|뭐가|뭐야|뭐니|뭐지|뭔지|뭐였어|뭐였지|뭐있어|무엇|무엇이야|있어|있니|있나|있었어|나온|나왔어|올라온|올린')


def asks_any_kind(question: str, words: tuple[str, ...], names: tuple[str, ...]) -> bool:
    '''공시 종류를 정하지 않은 질문인지 ('최근 공시 알려 줘'). 질문 문장과 핵심 단어 중 하나라도 회사명을 빼고 종류가 없으면 True
    - 분류 LLM이 질문에 없는 '전자공시', '주요사항보고서'를 핵심 단어로 덧붙일 때가 있어 질문 문장도 직접 확인'''
    for name in sorted(names, key=len, reverse=True):
        question = question.replace(name, ' ')
    tokens = [t for t in re.findall(r'[0-9A-Za-z가-힣]+', question) if len(t) >= 2]
    return (all(ANY_KIND_TOKEN.fullmatch(t) for t in tokens)
            or all(ANY_KIND.fullmatch(w) for w in words if w not in names))


def recent_filings(filings: list[Filing], found: list[Chunk], any_kind: bool) -> list[str]:
    '''최신 공시의 접수번호. 비슷한 공시끼리는 유사도 차이가 작아 최신 공시가 근거에서 밀려나는 경우 보완
    - 유사도가 높은 공시의 종류 MAX_RECENT_KINDS개마다 가장 늦은 접수일의 공시. any_kind면 종류와 관계없이 늦은 접수일 MAX_RECENT_DATES일
    - 질문 단어로 종류를 고르지 않는 이유: '인수'한 회사가 '타법인주식및출자증권양수결정'에 있는 것처럼 공시 용어가 질문과 다름
    - 가장 늦은 공시가 정정이면 정정이 아닌 최신 공시도 넣음 (몇 년 전 결정을 고친 정정 공시를 새 결정으로 답하지 않게)'''
    if any_kind:
        days = sorted({f.filed_on for f in filings}, reverse=True)[:MAX_RECENT_DATES]
        return [f.key for day in days for f in filings if f.filed_on == day]
    kind_of = {f.key: f.kind for f in filings}
    ranked = sorted((c for c in found if c.source_type == 'disclosure'), key=lambda c: c.score, reverse=True)
    kinds = dict.fromkeys(kind_of[k] for k in (c.source_key.split(':')[0] for c in ranked) if k in kind_of)
    keys = []
    for kind in list(kinds)[:MAX_RECENT_KINDS]:
        same = [f for f in filings if f.kind == kind]
        days = {max(f.filed_on for f in same), max((f.filed_on for f in same if not f.corrected), default=None)} - {None}
        keys += [f.key for day in sorted(days, reverse=True) for f in same if f.filed_on == day]
    return keys


def cap_per_date(chunks: list[Chunk], limit: int = MAX_RECENT_CHUNKS) -> list[Chunk]:
    '''접수일마다 앞에서부터 limit개만 남김'''
    count: dict[date, int] = {}
    out = []
    for c in chunks:
        count[c.published_at] = count.get(c.published_at, 0) + 1
        if count[c.published_at] <= limit:
            out.append(c)
    return out


def scheduled_followup(chunks: list[Chunk]) -> tuple[date, tuple[str, ...]] | None:
    ''''예정' 보도자료가 근거에 있으면 그 뒤 실제 시행 자료를 찾을 기준 (기준일, 본문에 있어야 할 예정일 표기)
    - 제목에 '3월 4일 … 예정'처럼 예정일이 있으면 기준일은 예정일, 표기는 '3.4일'·'3월 4일'
    - 제목에 예정일이 없으면 본문에 '예정'이 있는 보도자료 중 가장 이른 발표일, 표기 조건 없음
      (관계없는 최근 보도자료에도 '예정'이 흔해 첫 건을 쓰면 기준일이 너무 늦어짐)'''
    press = [c for c in chunks if c.source_type == 'press']
    for c in press:
        m = re.search(r'(\d{1,2})월\s?(\d{1,2})일', c.title) if '예정' in c.title else None
        if m:
            month, day = int(m[1]), int(m[2])
            try:
                due = date(c.published_at.year, month, day)
            except ValueError:
                continue
            due = due if due >= c.published_at else due.replace(year=due.year + 1)  # 12월 발표의 1월 예정일
            return due, (f'{month}.{day}일', f'{month}월 {day}일')
    planned = [c.published_at for c in press if '예정' in c.content]
    return (min(planned), ()) if planned else None


def recency(published_at: date, today: date) -> float:
    '''최신 가중치: 오늘 RECENCY_BOOST, RECENCY_DAYS 지나면 0 (그 사이는 직선으로 줄어듦)'''
    age = max((today - published_at).days, 0)
    return RECENCY_BOOST * max(0.0, 1 - age / RECENCY_DAYS)


def rerank(chunks: list[Chunk], completed: set[int], min_score: float, top_k: int = TOP_K,
           fact: bool = False, dates: frozenset[date] = frozenset(), max_disclosures: int | None = None,
           today: date | None = None, keyword_ids: frozenset[int] = frozenset()) -> list[Chunk]:
    '''유사도 기준 미만 제거(F-16) 후 가중치를 더해 상위 top_k개 선택
    - 완료한 챕터의 학습 자료: +COMPLETED_CHAPTER_BOOST
    - 사실 질문이면 공시·보도자료·심화 문제(우리 DB 원문): +OFFICIAL_BOOST
    - 사실 질문이면 공시·보도자료의 최신 가중치(recency) 추가: 내용이 비슷하면 개정·시행 같은 최근 자료 우선
    - 발표일이 질문에 적힌 날짜(dates)와 같은 문서: +DATE_BOOST
    - 키워드 검색으로 찾은 문서(keyword_ids): +KEYWORD_BOOST
    - max_disclosures를 주면 공시는 그 수까지만 넣고 나머지 자리는 다음 순위 문서로 채움
    - 같은 보도자료는 MAX_PRESS_CHUNKS_PER_DOC청크까지 (한 보도가 근거 자리를 독점하는 것 방지)'''
    today = today or date.today()

    def adjusted(c: Chunk) -> float:
        boost = COMPLETED_CHAPTER_BOOST if c.source_type == 'lesson' and c.chapter_no in completed else 0.0
        if fact and is_official(c):
            boost += OFFICIAL_BOOST
        if fact and c.source_type in OFFICIAL_TYPES:
            boost += recency(c.published_at, today)
        if c.published_at in dates:
            boost += DATE_BOOST
        if c.doc_id in keyword_ids:
            boost += KEYWORD_BOOST
        return c.score + boost

    ranked = sorted((c for c in chunks if c.score >= min_score), key=adjusted, reverse=True)
    capped, disclosures, press = [], 0, {}
    for c in ranked:
        if c.source_type == 'disclosure' and max_disclosures is not None:
            disclosures += 1
            if disclosures > max_disclosures:
                continue
        if c.source_type == 'press':
            press[press_key(c)] = press.get(press_key(c), 0) + 1
            if press[press_key(c)] > MAX_PRESS_CHUNKS_PER_DOC:
                continue
        capped.append(c)
    return capped[:top_k]


def context_block(chunks: list[Chunk]) -> str:
    '''LLM에 넘기는 [근거] 목록. 번호는 1부터, 출처 유형·제목·날짜를 머리에 표시'''
    lines = []
    for n, c in enumerate(chunks, start=1):
        lines.append(f'[{n}] ({SOURCE_LABELS[c.source_type]}) {c.title} · {c.published_at.isoformat()}\n{c.content}')
    return '\n\n'.join(lines)


def valid_citations(raw, chunk_count: int) -> list[int]:
    '''LLM이 돌려준 근거 번호 중 실제로 있는 번호만 순서대로, 중복 없이'''
    if not isinstance(raw, list):
        return []
    seen = []
    for n in raw:
        if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= chunk_count and n not in seen:
            seen.append(n)
    return seen


def source_cards(chunks: list[Chunk], citations: list[int]) -> list[dict]:
    '''인용한 근거의 출처 카드 (F-14). 원문 주소가 같으면 카드 1장으로 합침
    - source_key로 비교하면 같은 공시의 본문(접수번호)과 항목 표(접수번호:table)가 카드 2장이 됨'''
    cards, seen = [], set()
    for n in citations:
        c = chunks[n - 1]
        if c.url in seen:
            continue
        seen.add(c.url)
        cards.append({'n': n, 'source_type': c.source_type, 'label': SOURCE_LABELS[c.source_type], 'title': c.title,
                      'publisher': c.publisher, 'published_at': c.published_at.isoformat(), 'url': c.url})
    return cards


class PgVectorRetriever:
    def __init__(self, db: Session):
        self.db = db

    def find_corp(self, stock: str) -> str | None:
        '''회사명 또는 6자리 종목코드 → corp_code. 같은 이름이 여러 개면 상장 중인 회사 우선

        - corp_master에 없으면 공시 원문(raw_disclosures)에서 가장 최근 공시한 회사로 찾음
          (corp_master 적재 전에도 공시 근거를 그 회사로 좁히기 위함. 근거 문서가 공시라 범위가 같음)
        '''
        column = 'stock_code' if is_stock_code(stock) else 'corp_name'
        found = self.db.execute(text(
            f'SELECT corp_code FROM corp_master WHERE {column} = :v ORDER BY delisted_on IS NOT NULL, listed_on DESC NULLS LAST LIMIT 1'
        ), {'v': stock}).scalar()
        return found or self.db.execute(text(
            f'SELECT corp_code FROM raw_disclosures WHERE {column} = :v ORDER BY rcept_dt DESC LIMIT 1'
        ), {'v': stock}).scalar()

    def corp_name(self, corp_code: str) -> str | None:
        '''가장 최근 공시에 적힌 회사명'''
        return self.db.execute(text(
            'SELECT corp_name FROM raw_disclosures WHERE corp_code = :c ORDER BY rcept_dt DESC LIMIT 1'
        ), {'c': corp_code}).scalar()

    def completed_chapters(self, user_id: int) -> set[int]:
        '''모든 레슨을 완료한 챕터 번호'''
        rows = self.db.execute(text(
            '''SELECT l.chapter_no FROM learn_lessons l
               LEFT JOIN user_lesson_progress p
                 ON p.lesson_id = l.lesson_id AND p.user_id = :u AND p.completed_at IS NOT NULL
               GROUP BY l.chapter_no HAVING count(*) = count(p.lesson_id)'''
        ), {'u': user_id}).scalars()
        return set(rows)

    def search(self, query_vector: list[float], corp_code: str | None, limit: int = SEARCH_LIMIT,
               dates: frozenset[date] = frozenset(), no_disclosures: bool = False) -> list[Chunk]:
        '''코사인 유사도 상위 문서. 종목이 정해지면 그 회사 문서와 학습 자료만 검색
        - dates를 주면 그 회사의 해당 날짜 문서만 (질문에 날짜가 있을 때 추가 검색용)
        - no_disclosures면 공시를 뺀 보도자료·학습 자료만 (회사 없는 질문에서 공시 청크가 후보를 독점하는 것 방지)'''
        where = "WHERE corp_code = :corp OR source_type = 'lesson'" if corp_code else ''
        if corp_code and dates:
            where = 'WHERE corp_code = :corp AND published_at = ANY(:dates)'
        elif no_disclosures:
            where = "WHERE source_type <> 'disclosure'"
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        # HNSW 기본 후보 수(40)로는 유사도가 높은 문서를 놓침 (HNSW_EF_SEARCH 참고). 현재 트랜잭션에만 적용
        self.db.execute(text(f'SET LOCAL hnsw.ef_search = {HNSW_EF_SEARCH}'))
        if no_disclosures:
            # 청크의 86%가 공시라 거르면 후보가 limit보다 적어짐. 모자라면 인덱스를 더 탐색 (pgvector 0.8 이상)
            self.db.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
        rows = self.db.execute(text(
            f'''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                       1 - (embedding <=> CAST(:q AS vector)) AS score,
                       metadata->>'purpose' IS NOT DISTINCT FROM 'challenge' AS official
                FROM public_docs {where}
                ORDER BY embedding <=> CAST(:q AS vector) LIMIT :limit'''
        ), {'q': vector, 'corp': corp_code, 'limit': limit, 'dates': sorted(dates)}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]

    def keyword_search(self, query_vector: list[float], keywords: tuple[str, ...], limit: int = SEARCH_LIMIT) -> list[Chunk]:
        '''핵심 단어를 2개 이상(1개뿐이면 그 단어) 본문에 담은 보도자료·학습 자료. 담은 단어 수, 유사도 순 (공시 제외)
        - 분류 LLM이 자료에 없는 단어를 섞어도 찾도록 모든 단어를 요구하지 않음
        shortcut: 인덱스 없이 본문을 훑음 (보도자료 4만 청크에 0.2초 안팎), 보도자료가 크게 늘면 pg_trgm GIN 인덱스 추가'''
        if not keywords:
            return []
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            '''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                      1 - (embedding <=> CAST(:q AS vector)) AS score,
                      metadata->>'purpose' IS NOT DISTINCT FROM 'challenge' AS official
               FROM public_docs
               CROSS JOIN LATERAL (SELECT count(*) AS hits FROM unnest(CAST(:k AS text[])) k WHERE strpos(content, k) > 0) m
               WHERE source_type <> 'disclosure' AND m.hits >= :need
               ORDER BY m.hits DESC, embedding <=> CAST(:q AS vector) LIMIT :limit'''
        ), {'q': vector, 'k': list(keywords), 'need': min(2, len(keywords)), 'limit': limit}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]

    def title_search(self, query_vector: list[float], words: tuple[str, ...], limit: int = SEARCH_LIMIT) -> list[Chunk]:
        '''단어를 2개 이상 제목에 담은 보도자료 청크, 유사도 순 (같은 주제의 시작·변경·종료 보도 찾기용)'''
        if len(words) < 2:
            return []
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            '''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                      1 - (embedding <=> CAST(:q AS vector)) AS score, FALSE AS official
               FROM public_docs
               CROSS JOIN LATERAL (SELECT count(*) AS hits FROM unnest(CAST(:w AS text[])) w WHERE strpos(title, w) > 0) m
               WHERE source_type = 'press' AND m.hits >= 2
               ORDER BY embedding <=> CAST(:q AS vector) LIMIT :limit'''
        ), {'q': vector, 'w': list(words), 'limit': limit}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]

    def followup_search(self, query_vector: list[float], words: tuple[str, ...], after: date, dates: tuple[str, ...] = (),
                        limit: int = SEARCH_LIMIT) -> list[Chunk]:
        '''after 뒤에 발표한 보도자료 중 단어를 본문에 담은 청크, 유사도 순 (예정 뒤 실제 시행·출범 확인용)
        - dates(예정일 표기)를 주면 그 표기를 본문에 담은 청크만, 단어는 1개 이상. 없으면 단어 2개 이상
        - 유사도 정렬에 + 0을 붙여 HNSW 인덱스를 쓰지 않음 (인덱스 후보 안에서만 걸러 결과가 비는 것 방지)
        shortcut: 보도자료 본문을 훑음 (keyword_search와 같은 비용), 보도자료가 크게 늘면 pg_trgm GIN 인덱스 추가'''
        if not words:
            return []
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            '''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                      1 - (embedding <=> CAST(:q AS vector)) AS score, FALSE AS official
               FROM public_docs
               CROSS JOIN LATERAL (SELECT count(*) AS hits FROM unnest(CAST(:w AS text[])) w WHERE strpos(content, w) > 0) m
               WHERE source_type = 'press' AND published_at > :after AND m.hits >= :need
                 AND (cardinality(CAST(:d AS text[])) = 0 OR EXISTS (SELECT 1 FROM unnest(CAST(:d AS text[])) d WHERE strpos(content, d) > 0))
               ORDER BY (embedding <=> CAST(:q AS vector)) + 0 LIMIT :limit'''
        ), {'q': vector, 'w': list(words), 'after': after, 'd': list(dates), 'need': 1 if dates else min(2, len(words)),
            'limit': limit}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]

    def press_search(self, query_vector: list[float], names: tuple[str, ...], dates: frozenset[date] = frozenset(),
                     limit: int = SEARCH_LIMIT) -> list[Chunk]:
        '''회사명(names 중 하나)을 제목이나 본문에 담은 보도자료 청크. 회사명이 없으면 발표일이 dates인 보도자료 청크 (유사도 순)
        - 보도자료는 corp_code가 없어 회사로 좁힌 search에서 빠지고, 거래소 발표는 제목이 같은 다른 날짜 자료가 많아 그날 자료가 밀려남
        - 회사명과 날짜가 모두 있으면 그날 자료를 앞에 둠
        - 유사도 정렬에 + 0을 붙여 HNSW 인덱스를 쓰지 않음 (인덱스 후보 안에서만 걸러 결과가 비는 것 방지)
        shortcut: 회사명은 보도자료 본문을 훑음 (keyword_search와 같은 비용), 보도자료가 크게 늘면 pg_trgm GIN 인덱스 추가'''
        if not names and not dates:
            return []
        where = ('EXISTS (SELECT 1 FROM unnest(CAST(:names AS text[])) n WHERE strpos(title, n) > 0 OR strpos(content, n) > 0)'
                 if names else 'published_at = ANY(:dates)')
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            f'''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                       1 - (embedding <=> CAST(:q AS vector)) AS score, FALSE AS official
                FROM public_docs WHERE source_type = 'press' AND {where}
                ORDER BY published_at = ANY(CAST(:dates AS date[])) DESC, (embedding <=> CAST(:q AS vector)) + 0 LIMIT :limit'''
        ), {'q': vector, 'names': list(names), 'dates': sorted(dates), 'limit': limit}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]

    def corp_keyword_search(self, query_vector: list[float], corp_code: str, words: tuple[str, ...],
                            limit: int = SEARCH_LIMIT) -> list[Chunk]:
        '''그 회사 공시 중 단어를 1개 이상 본문에 담은 청크. 담은 단어 수, 유사도 순
        - '관리종목으로 지정되었습니다'가 '상장폐지 우려 관련 안내' 공시 본문에만 있어 의미 검색이 지정 전 예고 공시를 앞에 두는 경우 보완
        - 회사명은 모든 청크의 제목 맨 앞에 있어 단어로 세지 않음
        - 회사 하나의 청크(가장 많은 회사 2,667개)만 훑고, 유사도 정렬에 + 0을 붙여 HNSW 인덱스를 쓰지 않음'''
        if not words:
            return []
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            '''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                      1 - (embedding <=> CAST(:q AS vector)) AS score, FALSE AS official
               FROM public_docs
               CROSS JOIN LATERAL (SELECT count(*) AS hits FROM unnest(CAST(:w AS text[])) w
                                   WHERE strpos(content, w) > 0 AND NOT starts_with(title, w)) m
               WHERE source_type = 'disclosure' AND corp_code = :corp AND m.hits > 0
               ORDER BY m.hits DESC, (embedding <=> CAST(:q AS vector)) + 0 LIMIT :limit'''
        ), {'q': vector, 'w': list(words), 'corp': corp_code, 'limit': limit}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]

    def filings(self, corp_code: str) -> list[Filing]:
        '''그 회사 공시 중 근거로 적재된 공시의 종류와 접수일'''
        rows = self.db.execute(text(
            '''SELECT r.rcept_no AS key, r.report_nm, r.rcept_dt AS filed_on FROM raw_disclosures r
               WHERE r.corp_code = :corp AND r.rcept_no IN
                     (SELECT source_key FROM public_docs WHERE source_type = 'disclosure' AND corp_code = :corp)'''
        ), {'corp': corp_code}).mappings()
        return [Filing(r['key'], re.sub(r'\[[^\]]*\]|\s', '', r['report_nm']), r['filed_on'], '정정]' in r['report_nm']) for r in rows]

    def recent_chunks(self, query_vector: list[float], corp_code: str, keys: list[str]) -> list[Chunk]:
        '''접수번호가 keys인 공시마다 본문과 항목 표의 첫 청크, 유사도가 가장 높은 청크. 늦은 접수일 순, 같은 날은 공시마다 1청크씩 먼저
        - 금액·목적은 첫 청크에 있는데 유사도로만 고르면 '전환가액 조정' 같은 부속 조항이 뽑힘'''
        if not keys:
            return []
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            '''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no, 1 - dist AS score, FALSE AS official
               FROM (SELECT *, row_number() OVER (PARTITION BY split_part(source_key, ':', 1) ORDER BY chunk_index = 0 DESC, dist) AS rn
                     FROM (SELECT *, embedding <=> CAST(:q AS vector) AS dist FROM public_docs
                           WHERE source_type = 'disclosure' AND corp_code = :corp AND split_part(source_key, ':', 1) = ANY(:keys)) d) r
               WHERE rn <= 3 ORDER BY published_at DESC, rn, dist'''
        ), {'q': vector, 'corp': corp_code, 'keys': keys}).mappings()
        return cap_per_date([Chunk(**{**r, 'score': float(r['score'])}) for r in rows])

    def head_chunks(self, source_keys: list[str]) -> list[Chunk]:
        '''공시들의 머리 청크(chunk_index 0). 유사도는 with_heads가 채움'''
        if not source_keys:
            return []
        rows = self.db.execute(text(
            '''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no
               FROM public_docs WHERE source_type = 'disclosure' AND chunk_index = 0 AND source_key = ANY(:k)'''
        ), {'k': list(set(source_keys))}).mappings()
        return [Chunk(**r, score=0.0) for r in rows]

    def find_term(self, candidates: list[str]) -> list[dict]:
        '''후보 중 사전 단어 또는 영어 이름(대소문자 무시)과 공백 무시하고 같은 단어의 분류별 행.
        단어 일치를 영어 이름 일치보다, 긴 단어를 짧은 단어보다 우선'''
        rows = self.db.execute(text(
            '''SELECT term, category, subcategory, english, explanation, updated_at FROM glossary
               WHERE replace(term, ' ', '') = ANY(:c) OR lower(replace(english, ' ', '')) = ANY(:lc)
               ORDER BY replace(term, ' ', '') = ANY(:c) DESC, char_length(term) DESC, category'''
        ), {'c': candidates, 'lc': [c.lower() for c in candidates]}).mappings().all()
        return [dict(r) for r in rows if r['term'] == rows[0]['term']]

    def glossary_chunks(self, text_: str) -> list[Chunk]:
        '''글에 들어 있는 사전 단어 또는 영어 이름(2글자 이상, 대소문자 구분)의 사전 문서. 정확히 일치한 단어라 유사도 1로 둠'''
        rows = self.db.execute(text(
            '''SELECT d.doc_id, d.source_type, d.source_key, d.content, d.title, d.url, d.published_at, d.publisher,
                      d.chapter_no, 1.0 AS score, strpos(:t, g.term) > 0 AS by_term, g.english
               FROM glossary g JOIN public_docs d ON d.source_key = 'glossary:' || g.term || ':' || g.category
               WHERE (char_length(g.term) >= 2 AND strpos(:t, g.term) > 0)
                  OR (char_length(g.english) >= 2 AND strpos(:t, g.english) > 0)'''
        ), {'t': text_}).mappings()
        chunks = []
        for r in rows:
            r = dict(r)
            by_term, english = r.pop('by_term'), r.pop('english')
            if by_term or english_in(english, text_):
                chunks.append(Chunk(**{**r, 'score': float(r['score'])}))
        return pick_glossary(chunks)


def get_retriever_factory():
    '''의존성: DB 세션을 받아 Retriever를 만드는 함수 (테스트에서 가짜로 교체)'''
    return PgVectorRetriever
