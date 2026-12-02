'''근거 검색 (F-13): public_docs 벡터 검색, 재정렬, 출처 카드

- PgVectorRetriever: PostgreSQL + pgvector 전용 (코사인 거리 연산자 <=>)
- 재정렬·출처 카드 생성은 DB 없이 계산하는 순수 함수라 테스트에서 바로 확인
- 검색 결과는 챗봇 답변으로 다시 저장하지 않음 (6-3 8번)
'''

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.chat.guard import is_stock_code

SEARCH_LIMIT = 20         # 벡터 검색 후보 수
TOP_K = 6                 # 답변 생성에 넘기는 근거 수
COMPLETED_CHAPTER_BOOST = 0.03  # 사용자가 완료한 챕터의 학습 자료 가중치
OFFICIAL_TYPES = {'disclosure', 'press'}
SOURCE_LABELS = {'lesson': '학습 자료', 'disclosure': '공시', 'press': '보도자료'}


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


class Retriever(Protocol):
    def find_corp(self, stock: str) -> str | None: ...

    def completed_chapters(self, user_id: int) -> set[int]: ...

    def search(self, query_vector: list[float], corp_code: str | None, limit: int) -> list[Chunk]: ...


def rerank(chunks: list[Chunk], completed: set[int], min_score: float, top_k: int = TOP_K) -> list[Chunk]:
    '''유사도 기준 미만 제거(F-16) 후, 완료한 챕터의 학습 자료에 가중치를 더해 상위 top_k개 선택'''
    def adjusted(c: Chunk) -> float:
        boost = COMPLETED_CHAPTER_BOOST if c.source_type == 'lesson' and c.chapter_no in completed else 0.0
        return c.score + boost

    kept = [c for c in chunks if c.score >= min_score]
    return sorted(kept, key=adjusted, reverse=True)[:top_k]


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
    '''인용한 근거의 출처 카드 (F-14). 같은 문서의 여러 청크는 카드 1장으로 합침'''
    cards, seen = [], set()
    for n in citations:
        c = chunks[n - 1]
        key = (c.source_type, c.source_key)
        if key in seen:
            continue
        seen.add(key)
        cards.append({'n': n, 'source_type': c.source_type, 'label': SOURCE_LABELS[c.source_type], 'title': c.title,
                      'publisher': c.publisher, 'published_at': c.published_at.isoformat(), 'url': c.url})
    return cards


class PgVectorRetriever:
    def __init__(self, db: Session):
        self.db = db

    def find_corp(self, stock: str) -> str | None:
        '''회사명 또는 6자리 종목코드 → corp_code. 같은 이름이 여러 개면 상장 중인 회사 우선'''
        column = 'stock_code' if is_stock_code(stock) else 'corp_name'
        return self.db.execute(text(
            f'SELECT corp_code FROM corp_master WHERE {column} = :v ORDER BY delisted_on IS NOT NULL, listed_on DESC NULLS LAST LIMIT 1'
        ), {'v': stock}).scalar()

    def completed_chapters(self, user_id: int) -> set[int]:
        '''모든 레슨을 완료한 챕터 번호'''
        rows = self.db.execute(text(
            '''SELECT l.chapter_no FROM learn_lessons l
               LEFT JOIN user_lesson_progress p
                 ON p.lesson_id = l.lesson_id AND p.user_id = :u AND p.completed_at IS NOT NULL
               GROUP BY l.chapter_no HAVING count(*) = count(p.lesson_id)'''
        ), {'u': user_id}).scalars()
        return set(rows)

    def search(self, query_vector: list[float], corp_code: str | None, limit: int = SEARCH_LIMIT) -> list[Chunk]:
        '''코사인 유사도 상위 문서. 종목이 정해지면 그 회사 문서와 학습 자료만 검색'''
        where = "WHERE corp_code = :corp OR source_type = 'lesson'" if corp_code else ''
        vector = '[' + ','.join(f'{v:.7f}' for v in query_vector) + ']'
        rows = self.db.execute(text(
            f'''SELECT doc_id, source_type, source_key, content, title, url, published_at, publisher, chapter_no,
                       1 - (embedding <=> CAST(:q AS vector)) AS score
                FROM public_docs {where}
                ORDER BY embedding <=> CAST(:q AS vector) LIMIT :limit'''
        ), {'q': vector, 'corp': corp_code, 'limit': limit}).mappings()
        return [Chunk(**{**r, 'score': float(r['score'])}) for r in rows]


def get_retriever_factory():
    '''의존성: DB 세션을 받아 Retriever를 만드는 함수 (테스트에서 가짜로 교체)'''
    return PgVectorRetriever
