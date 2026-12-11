'''RAG 자료 적재: 용어 사전·학습 문항·공시 본문·보도자료를 청크로 나눠 임베딩 후 public_docs에 저장

- 실행 (저장소 루트, .env에 POSTGRES_*·OPENAI_API_KEY 필요)
  - 매일 cron: `run_all.py --schedule daily`의 마지막 단계 `embed_documents`(`run()`, 전체 종류)
  - 전체: python pipeline/llm/rag_index.py all
  - 종류별: python pipeline/llm/rag_index.py glossary questions disclosures disclosure_tables press
  - 비용 확인만(임베딩 호출 없음): --dry-run
  - 시험 적재: --limit 50 (이때는 자료에서 빠진 문서 삭제를 하지 않음)
- 바뀐 문서만 다시 임베딩: 문서 내용·임베딩 모델의 해시를 metadata.content_hash에 저장하고, 같으면 건너뜀
- 자료에서 빠진 문서는 public_docs에서도 삭제 (예: 관리자가 출제 중지한 문항, 기간이 지난 공시)
- 대상 범위 (tech_spec 6-2)
  - 학습 문항: 검수 완료(reviewed = TRUE)이고 관리자 출제 중지(paused)가 아닌 것만
  - 공시: 본문이 추출된 최근 N년 (--disclosure-years, 기본 3)
  - 보도자료: 본문이 있는 최근 N년 (--press-years, 기본 5). 수집 스크립트는 별도 작업
'''
import argparse
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
sys.path.insert(0, str(ROOT / 'pipeline' / 'llm'))

from psycopg.rows import dict_row  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

from load_raw import ENV, connect, log  # noqa: E402
from rag_docs import disclosure_doc, disclosure_table_doc, glossary_doc, press_doc, question_doc  # noqa: E402

EMBED_MODEL = ENV.get('RAG_EMBED_MODEL') or os.getenv('RAG_EMBED_MODEL') or 'text-embedding-3-small'
EMBED_DIM = 1536            # public_docs.embedding vector(1536)
EMBED_BATCH = 100           # 임베딩 API 한 번에 보내는 청크 수
KINDS = ['glossary', 'questions', 'disclosures', 'disclosure_tables', 'press']
KEY_FILTER = {  # 종류별 public_docs 행 구분 (삭제 대상 판단용)
    'glossary': "source_type = 'lesson' AND source_key LIKE 'glossary:%'",
    'questions': "source_type = 'lesson' AND source_key LIKE 'question:%'",
    'disclosures': "source_type = 'disclosure' AND source_key NOT LIKE '%:table'",
    'disclosure_tables': "source_type = 'disclosure' AND source_key LIKE '%:table'",
    'press': "source_type = 'press'",
}


def years_ago(today, years):
    '''N년 전 같은 날 (2월 29일이면 2월 28일)'''
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


def load_docs(conn, kind, args, today):
    cur = conn.cursor(row_factory=dict_row)
    limit = f' LIMIT {int(args.limit)}' if args.limit else ''
    if kind == 'glossary':
        rows = cur.execute('SELECT * FROM glossary ORDER BY category, term' + limit).fetchall()
        return [glossary_doc(r, today) for r in rows]
    if kind == 'questions':
        rows = cur.execute(
            '''SELECT q.*, s.passage, s.title AS set_title FROM learn_questions q
               LEFT JOIN learn_challenge_sets s ON s.set_id = q.set_id
               WHERE q.reviewed AND NOT q.paused ORDER BY q.question_id''' + limit).fetchall()
        return [question_doc(r, today) for r in rows]
    if kind in ('disclosures', 'disclosure_tables'):
        rows = cur.execute(
            '''SELECT d.rcept_no, d.corp_code, d.corp_name, d.corp_cls, d.stock_code, d.report_nm, d.rcept_dt, d.body,
                      l.risk_type
               FROM raw_disclosures d LEFT JOIN mart_disclosure_labels l ON l.rcept_no = d.rcept_no
               WHERE d.body IS NOT NULL AND d.body <> '' AND d.rcept_dt >= %s
               ORDER BY d.rcept_dt DESC''' + limit, (years_ago(today, args.disclosure_years),)).fetchall()
        return [doc for doc in map(disclosure_doc if kind == 'disclosures' else disclosure_table_doc, rows) if doc]
    rows = cur.execute(
        '''SELECT * FROM raw_press_releases WHERE body IS NOT NULL AND body <> '' AND published_at >= %s
           ORDER BY published_at DESC''' + limit, (years_ago(today, args.press_years),)).fetchall()
    return [doc for doc in map(press_doc, rows) if doc]


def existing_hashes(conn, kind):
    rows = conn.execute(f"SELECT source_type, source_key, metadata->>'content_hash' FROM public_docs "
                        f"WHERE chunk_index = 0 AND {KEY_FILTER[kind]}").fetchall()
    return {(t, k): h for t, k, h in rows}


def embed(client, texts):
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH):
        response = client.embeddings.create(model=EMBED_MODEL, input=texts[i:i + EMBED_BATCH])
        vectors += [item.embedding for item in response.data]
    for v in vectors:
        if len(v) != EMBED_DIM:
            raise ValueError(f'임베딩 차원 {len(v)} (public_docs는 {EMBED_DIM}차원)')
    return vectors


def save(conn, doc, vectors, content_hash):
    '''한 문서의 기존 청크를 지우고 새 청크 저장 (한 트랜잭션)'''
    with conn.transaction():
        conn.execute('DELETE FROM public_docs WHERE source_type = %s AND source_key = %s', (doc.source_type, doc.source_key))
        for i, (text, vector) in enumerate(zip(doc.chunks, vectors)):
            conn.execute(
                '''INSERT INTO public_docs (source_type, source_key, chunk_index, content, embedding, chapter_no, corp_code,
                                            published_at, title, url, publisher, metadata, embed_model)
                   VALUES (%s, %s, %s, %s, %s::vector, %s, %s, %s, %s, %s, %s, %s, %s)''',
                (doc.source_type, doc.source_key, i, text, '[' + ','.join(map(str, vector)) + ']', doc.chapter_no,
                 doc.corp_code, doc.published_at, doc.title, doc.url, doc.publisher,
                 Jsonb({**doc.metadata, 'kind': doc.kind, 'content_hash': content_hash}), EMBED_MODEL))


def run_kind(conn, client, kind, args, today):
    docs = load_docs(conn, kind, args, today)
    old = existing_hashes(conn, kind)
    todo = [d for d in docs if old.get((d.source_type, d.source_key)) != d.content_hash(EMBED_MODEL)]
    chars = sum(len(c) for d in todo for c in d.chunks)
    log(f'{kind}: 문서 {len(docs)}개 중 새로 임베딩 {len(todo)}개 (청크 {sum(len(d.chunks) for d in todo)}개, {chars:,}자)')
    stale = set(old) - {(d.source_type, d.source_key) for d in docs}
    if args.dry_run:
        log(f'{kind}: 시험 실행이라 저장하지 않음 (삭제 예정 {0 if args.limit else len(stale)}개)')
        return
    batch = []
    for n, doc in enumerate(todo, start=1):
        batch.append(doc)
        # 청크가 적은 문서(항목 표·사전)는 여러 문서를 모아 한 번에 임베딩 (API 호출 수 줄임)
        if sum(len(d.chunks) for d in batch) >= EMBED_BATCH or n == len(todo):
            vectors = embed(client, [c for d in batch for c in d.chunks])
            for d in batch:
                save(conn, d, vectors[:len(d.chunks)], d.content_hash(EMBED_MODEL))
                vectors = vectors[len(d.chunks):]
            batch = []
        if n % 200 == 0:
            log(f'{kind}: {n}/{len(todo)}')
    if stale and not args.limit:
        with conn.transaction():
            for source_type, source_key in stale:
                conn.execute('DELETE FROM public_docs WHERE source_type = %s AND source_key = %s', (source_type, source_key))
        log(f'{kind}: 자료에서 빠진 문서 {len(stale)}개 삭제')
    log(f'{kind}: 완료')


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description='RAG 자료를 임베딩해 public_docs에 적재')
    parser.add_argument('kinds', nargs='+', choices=KINDS + ['all'])
    parser.add_argument('--dry-run', action='store_true', help='임베딩·저장 없이 대상 수와 글자 수만 출력')
    parser.add_argument('--limit', type=int, help='종류별 최대 문서 수 (시험 적재)')
    parser.add_argument('--disclosure-years', type=int, default=3)
    parser.add_argument('--press-years', type=int, default=5)
    return parser.parse_args(argv)


def run():
    '''run_all.py daily 단계: 전체 종류를 기본값으로 증분 임베딩'''
    index(parse_args(['all']))


def main():
    index(parse_args())


def index(args):
    kinds = KINDS if 'all' in args.kinds else args.kinds
    client = None
    if not args.dry_run:
        api_key = ENV.get('OPENAI_API_KEY') or os.getenv('OPENAI_API_KEY')
        if not api_key:
            sys.exit('.env에 OPENAI_API_KEY가 없음')
        from openai import OpenAI
        client = OpenAI(api_key=api_key, timeout=60, max_retries=3)
    today = date.today()
    with connect() as conn:
        conn.autocommit = True  # 문서마다 transaction()으로 묶어 중간에 멈춰도 저장한 문서는 유지
        for kind in kinds:
            run_kind(conn, client, kind, args, today)


if __name__ == '__main__':
    main()
