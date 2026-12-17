'''단어 문항 용례 후보 추출: DB 자료(뉴스·공시·보도자료)에서 용어가 들어간 문장을 `learn_term_examples`에 쌓음

- 용도: 단어 문항(하수·중수)의 지문으로 쓸 실제 용례 후보 (docs/quiz/quiz_prod_plan.md ② 용례 후보 추출)
- 명령
  - scan: 후보 추출. 기본은 증분(새 자료만), `--full`이면 최근 자료부터 다시 검색. 대상 용어는 `--chapter`(생략 시 전체),
    `--top`(자료 빈도 상위 N개) 또는 `--terms`
  - export: 문항 작성용으로 후보(status = candidate)를 용어별 `--per-term`개 골라 JSONL로 저장
  - reject: 문항에 쓰지 않을 후보를 탈락 처리 (`--reason` 필수). 탈락 후보는 다시 내보내지 않음
- 검색 자료
  - 뉴스 `raw_news`: 분석제외가 아닌 기사의 제목·본문 첫 200자. 원문 링크가 있는 기사만
  - 공시 `raw_disclosures`: 본문을 추출한 공시. 표 행(` | ` 포함)은 제외하고 문장으로 된 줄만
  - 보도자료 `raw_press_releases`: 본문 + 첨부에서 추출한 텍스트(text_status = extracted).
    한국거래소(`krx`)는 원문 재게시 금지 조건이 있어 제외
- 증분 추출 (`learn_example_scans`)
  - (용어, 분류, 출처 종류)별로 검색한 마지막 날짜(scanned_through)를 기록하고, 다음 검색은 그 날짜 - OVERLAP_DAYS부터
  - 날짜를 겹쳐 검색하는 이유: 공시 본문처럼 목록 적재 뒤 며칠 안에 채워지는 자료를 놓치지 않기 위함. 겹친 문장은 UNIQUE로 1번만 저장
  - 기록이 없는 용어(새로 추가된 용어)와 `--full`은 최근 자료 SCAN_LIMIT건부터 검색
  - 증분 대상 용어는 출처별로 새 자료를 한 번만 읽고 용어 일치는 파이썬에서 판정 (용어 수만큼 DB를 다시 읽지 않음)
- 문장 규칙
  - 문장 끝(`다.`, `음.` 등 마침표)으로 끝나는 완결 문장만. 본문 첫 200자에서 잘린 마지막 조각은 제외
  - 길이 20~120자, 사진 설명·기자 이름·전자우편 등 기사 부속 문구가 있는 문장 제외
  - 용어가 다른 단어의 일부로만 쓰인 경우 제외 (예: '주식회사'의 '주식', '토지수용'의 '지수')
- 저장 기준: (용어, 출처 종류)별로 이미 저장한 문장과 새로 찾은 문장을 함께 최근 순으로 줄 세워 상위 POOL_TOP 안에 드는
  새 문장만 저장. 원문 1건에서 MAX_PER_DOC문장까지
  - 새 자료 없이 다시 검색하면 추가되는 후보 없음. 최신 자료가 들어오면 그 문장이 상위에 들어 추가됨
  - 이미 저장한 후보는 지우지 않음 (내보낸 후보 번호로 문항을 작성하는 중에도 유지)
- 실행: 저장소 루트에서
  - `.venv/Scripts/python pipeline/process/extract_term_examples.py scan` (전체 용어 증분)
  - `.venv/Scripts/python pipeline/process/extract_term_examples.py scan --chapter 1 --top 5 --full`
  - `.venv/Scripts/python pipeline/process/extract_term_examples.py export --chapter 1 --top 5`
  - `.venv/Scripts/python pipeline/process/extract_term_examples.py reject 12 34 --reason "다른 뜻으로 쓰임"`
'''
import argparse
import json
import re
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

OUT_DIR = ROOT / 'data' / 'processed' / 'term_examples'
CATEGORY_BY_CHAPTER = {1: '주식·시장', 2: '금융·경제', 3: '기업·공시'}
SOURCE_TYPES = ('news', 'disclosure', 'press')
DART_URL = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={}'
MIN_LEN, MAX_LEN = 20, 120
SCAN_LIMIT = 3000      # 처음 검색·--full: 용어·출처 종류별로 읽는 최근 문서 수
OVERLAP_DAYS = 7       # 증분 검색 겹침 기간
POOL_TOP = 20          # (용어, 출처 종류)별로 저장 문장과 새 문장을 함께 줄 세웠을 때 새 문장이 들어갈 수 있는 순위
MAX_PER_DOC = 2        # 원문 1건에서 저장하는 문장 수
# 용어가 다른 단어의 일부로만 쓰인 경우 (용어: 제외할 더 긴 단어)
PART_OF = {
    '주식': ['주식회사'],
    '상장': ['상장지수', '비상장'],
    '지수': ['상장지수', '토지수', '백지수'],  # 토지수용, 백지수표
    # '시'로 끝나는 말 + 조사 '가'(증시가, 실시가 등)와 시가(時價, 시장 가격)가 들어간 합성어
    '시가': ['시가총액', '시가 총액', '시가하락', '시가평가', '시가배당', '시가발행', '시가표준', '기준시가', '시가지', '증시가',
             '공시가', '고시가', '실시가', '제시가', '지시가', '표시가', '게시가', '개시가', '감시가', '도시가', '전시가', '출시가',
             '동시가', '장시가', '주시가', '서울시가', '부산시가', '시가스', *(f'{d}시가' for d in range(10))],
    # 계약·협약 체결 (주문 체결과 다른 뜻)
    '체결': ['계약체결', '계약 체결', '계약을 체결', '협약체결', '협약 체결', '협약을 체결', '협정체결', '협정 체결',
             '약정을 체결', 'MOU를 체결', '(MOU)을 체결', 'MOU 체결', 'MOU가 체결', '합의서를 체결', '파트너십을 체결',
             '체결식', '체결국'],
    # 별도 용어(순매수, 공개매수)와 주식매수청구권·주식매수선택권, 판매수수료·매매수수료·판매수요
    '매수': ['순매수', '공개매수', '매수청구', '매수선택권', '판매수', '매매수수'],
    '매도': ['순매도', '공매도', '매도청구'],
    '고가': ['최고가', '신고가'],
    '저가': ['최저가', '신저가', '저가 매수', '저가매수'],
    '수급': ['수급사업자', '수급인'],
    # 종가세·종가요금(從價, 가격 기준 과세·요금)
    '종가': ['최종가', '종가세', '종가요금'],
    # 구조조정, 분쟁조정, 정책조정회의, 채무조정, 공시의 전환가액·행사가액 조정, 전망·목표가 상향·하향 조정 (주가 조정과 다른 뜻)
    '조정': ['구조조정', '분쟁조정', '정책조정', '채무조정', '조정회의', '가액 조정', '가액조정', '조정가액', '조정위원', '조정안',
             '조정신청', '조정 신청', '미세조정', '조정후', '조정전', '조정 후', '조정일', '조정 사유', '조정사유', '조정사항',
             '조정원', '조정관세', '조정대상', '조정식', '상향 조정', '상향조정', '하향 조정', '하향조정', '비중 조정'],
}
# 기사 부속 문구 (사진 설명, 기자·전자우편, 구독 안내 등)
NOISE = re.compile(r'사진=|기자\b|기자 =|@|▶|ⓒ|구독|무단|전재|재배포|\[.*?(뉴스|경제|일보|시황)\]')
SENT_END = re.compile(r'(?<=[.?!])\s+')
COMPLETE = re.compile(r'(다|음|함|됨|임)\.$')

# 출처별 문서 조회: (key, published_at, title, publisher, text, url). {where}에 조건을 넣고 date_col로 기간을 거름
DOC_SQL = {
    'news': ('''SELECT news_id, news_date, title, press, concat_ws(E'\\n', title, body_head), url FROM raw_news
                WHERE excluded IS NULL AND url IS NOT NULL {where}''', 'news_date', "(title LIKE %(p)s OR body_head LIKE %(p)s)"),
    'disclosure': ('''SELECT rcept_no, rcept_dt, corp_name || ' ' || report_nm, 'DART', body, NULL FROM raw_disclosures
                      WHERE body <> '' {where}''', 'rcept_dt', 'body LIKE %(p)s'),
    'press': ('''SELECT * FROM (
                   SELECT source || ':' || source_key AS key, published_at, title, publisher,
                          concat_ws(E'\\n', body, (SELECT string_agg(a->>'text', E'\\n') FROM jsonb_array_elements(
                              COALESCE(attachments, '[]'::jsonb)) a WHERE a->>'text_status' = 'extracted')) AS text, url
                   FROM raw_press_releases WHERE source <> 'krx') p
                 WHERE TRUE {where}''', 'published_at', 'text LIKE %(p)s'),
}
LATEST_SQL = {'news': 'SELECT max(news_date) FROM raw_news', 'disclosure': "SELECT max(rcept_dt) FROM raw_disclosures WHERE body <> ''",
              'press': "SELECT max(published_at) FROM raw_press_releases WHERE source <> 'krx'"}


def strip_term_parts(sentence, term):
    '''용어가 다른 단어의 일부로 쓰인 부분을 지운 문장 (용어 단독 사용 여부 판정용)'''
    for longer in PART_OF.get(term, []):
        sentence = sentence.replace(longer, '')
    return sentence


def sentences(text):
    '''줄과 문장 끝 기준으로 나눈 완결 문장 목록 (표 행 제외)'''
    out = []
    for line in (text or '').splitlines():
        line = line.strip()
        if not line or ' | ' in line:
            continue
        for s in SENT_END.split(line):
            s = re.sub(r'\s+', ' ', s).strip()
            if COMPLETE.search(s):
                out.append(s)
    return out


def english_pattern(english):
    '''영문 약어는 대문자·숫자로만 된 경우만 검색에 사용 (예: KOSPI). 일반 영어 단어는 오검출이 많음'''
    return english if english and re.fullmatch(r'[A-Z0-9&]+', english) else None


def usable(sentence, term, english=None):
    if not MIN_LEN <= len(sentence) <= MAX_LEN or NOISE.search(sentence):
        return False
    rest = strip_term_parts(sentence, term)
    return term in rest or bool(english and re.search(rf'\b{re.escape(english)}\b', rest))


def doc_candidates(source_type, doc, term, english):
    '''문서 1건 → 후보 dict 목록 (문서당 MAX_PER_DOC문장까지)'''
    key, day, title, publisher, text, url = doc
    if source_type == 'disclosure':
        url = DART_URL.format(key)
    out = []
    for s in dict.fromkeys(sentences(text)):  # 같은 문서 안 중복 문장 제거, 순서 유지
        if usable(s, term, english):
            out.append({'source_type': source_type, 'source_key': key, 'source_title': title, 'publisher': publisher,
                        'published_at': day, 'url': url, 'sentence': s})
            if len(out) >= MAX_PER_DOC:
                break
    return out


def rank(c):
    '''최근 자료 우선, 같은 날짜면 40~70자 문장 우선'''
    return (-c['published_at'].toordinal(), abs(len(c['sentence']) - 55))


def fetch_docs(conn, source_type, term=None, since=None):
    '''출처 문서 조회. term이 있으면 용어 포함 문서만(최근 SCAN_LIMIT건), since가 있으면 그 날짜 이후 문서만'''
    sql, date_col, term_cond = DOC_SQL[source_type]
    where, params = '', {}
    if term:
        where += f' AND {term_cond}'
        params['p'] = f'%{term}%'
    if since:
        where += f' AND {date_col} >= %(since)s'
        params['since'] = since
    sql = sql.format(where=where) + f' ORDER BY {date_col} DESC'
    if term and not since:
        sql += f' LIMIT {SCAN_LIMIT}'
    return conn.execute(sql, params).fetchall()


def target_terms(conn, chapter=None, top=None, terms=None):
    '''(term, category, english) 목록. chapter 생략 시 전체 분류. 출제 대상(quiz_target = TRUE) 용어만'''
    categories = [CATEGORY_BY_CHAPTER[chapter]] if chapter else list(CATEGORY_BY_CHAPTER.values())
    if terms:
        rows = conn.execute('''SELECT term, category, english FROM glossary
                               WHERE category = ANY(%s) AND term = ANY(%s) AND quiz_target''', (categories, terms)).fetchall()
        missing = set(terms) - {r[0] for r in rows}
        if missing:
            raise ValueError(f'{categories} 분류에 없거나 출제 대상이 아닌 용어: {sorted(missing)}')
        order = {t: i for i, t in enumerate(terms)}
        return sorted(rows, key=lambda r: (order[r[0]], r[1]))
    sql = '''SELECT term, category, english FROM glossary WHERE category = ANY(%s) AND quiz_target
             ORDER BY category, frequency DESC NULLS LAST, term'''
    rows = conn.execute(sql, (categories,)).fetchall()
    if top:
        by_cat = {}
        for r in rows:
            by_cat.setdefault(r[1], []).append(r)
        rows = [r for cat in categories for r in by_cat.get(cat, [])[:top]]
    return rows


def new_in_top(existing, cands, top):
    '''이미 저장한 문장과 새로 찾은 문장을 함께 순위(rank)로 줄 세워 상위 top개 안에 드는 새 문장만 반환

    - 새 자료가 없으면 상위 top개가 이미 저장된 문장이라 아무것도 추가하지 않음 (겹침 검색을 반복해도 늘지 않음)
    - 더 최근 자료가 들어오면 그 문장이 상위에 들어 추가됨. 이미 저장한 후보는 지우지 않음
    '''
    seen = {(e['source_key'], e['sentence']) for e in existing}
    fresh, keys = [], set()
    for c in cands:
        k = (c['source_key'], c['sentence'])
        if k not in seen and k not in keys:
            keys.add(k)
            fresh.append(c)
    ranked = sorted([*({**e, 'new': False} for e in existing), *({**c, 'new': True} for c in fresh)], key=rank)[:top]
    return [c for c in ranked if c['new']]


def save_candidates(conn, term, category, source_type, cands):
    '''(용어, 출처 종류)별 상위 POOL_TOP 안에 드는 새 후보만 저장. 이미 있는 후보는 상태 유지'''
    existing = [{'source_key': k, 'sentence': s, 'published_at': d} for k, s, d in conn.execute(
        '''SELECT source_key, sentence, published_at FROM learn_term_examples
           WHERE term = %s AND category = %s AND source_type = %s''', (term, category, source_type)).fetchall()]
    added = 0
    for c in new_in_top(existing, cands, POOL_TOP):
        row = conn.execute(
            '''INSERT INTO learn_term_examples (term, category, source_type, source_key, sentence, url, source_title,
                                                publisher, published_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT ON CONSTRAINT uq_learn_term_examples DO NOTHING RETURNING example_id''',
            (term, category, c['source_type'], c['source_key'], c['sentence'], c['url'], c['source_title'],
             c['publisher'], c['published_at'])).fetchone()
        added += row is not None
    return added


def scan(conn, terms, full=False, log=print):
    '''용어별 후보 추출. 증분 대상은 출처별 새 문서를 한 번만 읽어 모든 용어에 적용'''
    state = {(t, c, s): d for t, c, s, d in conn.execute(
        'SELECT term, category, source_type, scanned_through FROM learn_example_scans').fetchall()}
    total = {}
    for source_type in SOURCE_TYPES:
        latest = conn.execute(LATEST_SQL[source_type]).fetchone()[0]
        if latest is None:
            log(f'{source_type}: 자료 없음, 건너뜀')
            continue
        since_of = {}
        for term, category, _ in terms:
            last = None if full else state.get((term, category, source_type))
            since_of[(term, category)] = last - timedelta(days=OVERLAP_DAYS) if last else None
        incremental = [d for d in since_of.values() if d]
        shared = fetch_docs(conn, source_type, since=min(incremental)) if incremental else []
        added_sum = 0
        for term, category, english in terms:
            eng = english_pattern(english)
            since = since_of[(term, category)]
            if since:
                docs = [d for d in shared if d[1] >= since and (term in (d[4] or '') or (eng and eng in (d[4] or '')))]
            else:
                docs = fetch_docs(conn, source_type, term=term)
            cands = [c for d in docs for c in doc_candidates(source_type, d, term, eng)]
            added_sum += save_candidates(conn, term, category, source_type, cands)
            conn.execute(
                '''INSERT INTO learn_example_scans (term, category, source_type, scanned_through) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (term, category, source_type) DO UPDATE
                   SET scanned_through = EXCLUDED.scanned_through, scanned_at = now()''',
                (term, category, source_type, latest))
            conn.commit()
        total[source_type] = added_sum
        log(f'{source_type}: 용어 {len(terms)}개 검색 (증분 {sum(1 for d in since_of.values() if d)}개), '
            f'새 후보 {added_sum:,}개, 최신 자료 {latest}')
    return total


def pick(groups, limit):
    '''출처 종류별 후보에서 번갈아 limit개 선택. 같은 원문은 1번만'''
    queues = [sorted(g, key=rank) for g in groups if g]
    chosen, seen_doc = [], set()
    while queues and len(chosen) < limit:
        for q in list(queues):
            while q:
                c = q.pop(0)
                doc = (c['source_type'], c['source_key'])
                if doc not in seen_doc:
                    seen_doc.add(doc)
                    chosen.append(c)
                    break
            if not q:
                queues.remove(q)
            if len(chosen) >= limit:
                break
    return chosen


def export(conn, chapter, terms, per_term=10):
    '''문항 작성용 후보 JSONL. 같은 용어에 이미 사용한 원문의 문장은 제외'''
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f'{chapter}_candidates.jsonl'
    keys = ['example_id', 'source_type', 'source_key', 'source_title', 'publisher', 'published_at', 'url', 'sentence']
    with open(out_path, 'w', encoding='utf-8') as f:
        for term, category, _ in terms:
            rows = conn.execute(
                f'''SELECT {', '.join(keys)} FROM learn_term_examples e
                    WHERE term = %s AND category = %s AND status = 'candidate'
                      AND NOT EXISTS (SELECT 1 FROM learn_term_examples u
                                      WHERE u.term = e.term AND u.category = e.category AND u.status = 'used'
                                        AND u.source_type = e.source_type AND u.source_key = e.source_key)''',
                (term, category)).fetchall()
            cands = [dict(zip(keys, r)) for r in rows]
            groups = [[c for c in cands if c['source_type'] == s] for s in SOURCE_TYPES]
            for c in pick(groups, per_term):
                c['published_at'] = c['published_at'].isoformat()
                f.write(json.dumps({'chapter': chapter, 'category': category, 'term': term, **c}, ensure_ascii=False) + '\n')
    return out_path


def reject(conn, example_ids, reason):
    rows = conn.execute(
        '''UPDATE learn_term_examples SET status = 'rejected', reject_reason = %s
           WHERE example_id = ANY(%s) AND status = 'candidate' RETURNING example_id''', (reason, example_ids)).fetchall()
    conn.commit()
    return [r[0] for r in rows]


def main(argv=None):
    from load_raw import connect, log
    parser = argparse.ArgumentParser(description='단어 문항 용례 후보 추출')
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('scan', 'export'):
        p = sub.add_parser(name)
        p.add_argument('--chapter', type=int, choices=sorted(CATEGORY_BY_CHAPTER), required=name == 'export')
        p.add_argument('--top', type=int, help='분류별 자료 빈도 상위 용어 수')
        p.add_argument('--terms', nargs='*', help='지정 용어')
    sub.choices['scan'].add_argument('--full', action='store_true', help='검색 기록과 관계없이 최근 자료부터 다시 검색')
    sub.choices['export'].add_argument('--per-term', type=int, default=10, help='용어당 내보낼 후보 수')
    p = sub.add_parser('reject')
    p.add_argument('example_ids', type=int, nargs='+')
    p.add_argument('--reason', required=True)
    args = parser.parse_args(argv)
    with connect() as conn:
        if args.command == 'reject':
            done = reject(conn, args.example_ids, args.reason)
            log(f'탈락 처리 {len(done)}개: {done} (후보 상태가 아닌 번호는 건너뜀)')
            return
        terms = target_terms(conn, args.chapter, args.top, args.terms)
        if args.command == 'scan':
            scan(conn, terms, args.full, log)
        else:
            path = export(conn, args.chapter, terms, args.per_term)
            log(f'저장: {path.relative_to(ROOT).as_posix()} (용어 {len(terms)}개)')


def run():
    '''run_all.py 주간 단계: 전체 용어 증분 추출'''
    main(['scan'])


if __name__ == '__main__':
    main()
