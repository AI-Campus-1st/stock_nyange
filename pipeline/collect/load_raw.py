"""수집 원본 파일을 DB raw 테이블에 적재 (DART 고유번호·재무제표·감사의견·공시 목록, 빅카인즈 뉴스)

- 대상 테이블과 원본
  - `raw_corp_codes`: `data/raw/dart/corp_codes.csv`
  - `raw_financials`: `data/raw/dart/full/financials.jsonl` (status 000인 보고서의 계정 행)
  - `raw_audit_opinions`: `data/raw/dart/full/audit_opinions.jsonl` (status 000인 보고서의 응답 행 전체)
  - `raw_disclosures`: `data/raw/dart/disclosures/list.jsonl` + 원문 ZIP 존재 여부, `doc_status.jsonl`
  - `raw_news`: `data/raw/bigkinds/*.xlsx` (검색어 `코스피`)
  - `glossary`: `shared/glossary_terms.csv` (1~3장 용어 사전, 키는 (용어, 분류))
    - 옛 구조(기본 키가 용어 하나)의 DB는 `migrate_glossary_pk.py`를 먼저 1회 실행
    - `최고 수준` 칼럼(하수 / 중수 / 고수)이 있으면 `max_level`에 적재. 비어 있으면 DB 값 유지, DB 값이 고수면 유지
    - `출처` 칼럼은 `source`, `출제 대상` 칼럼(T / F)은 `quiz_target`에 적재. `출제 대상` 칼럼이 없으면 T
  - `learn_chapters`: `shared/glossary_terms.csv`의 `챕터` 칼럼(예: `1장 주식`)에서 챕터 번호와 이름 추출
  - `raw_press_releases`: `data/raw/fss/press/list.jsonl` + 첨부 PDF 본문 `.txt` (금감원 보도자료, source `fss`)
  - `raw_indicators`: `data/raw/ecos/ktb_daily.csv` (국고채 금리, source `ecos`)
  - `raw_corp_info`: `data/raw/fsc/corp_outline.jsonl` (금융위 기업개요, 회사별 최신 이력 행)
  - `raw_prices`: `data/raw/krx/daily/*.csv` (한국거래소 일별 시세, KRX Open API 열 형식, source `krx`)
    - 2026-12-02까지 KRX Open API, 이후 공공데이터포털 금융위원회_주식시세정보 (`krx_daily_prices.py`)
    - 증분 적재: DB에 있는 마지막 거래일 파일부터 다시 읽음 (첫 적재는 전체)
  - `raw_prices`: `data/raw/pykrx/adjusted/*.csv` (pykrx 과거 수정주가, source `pykrx`, 시장은 `adjusted_targets.csv`)
    - 분할·병합으로 과거 수정주가가 바뀌므로 증분 없이 전체 파일 upsert
  - `raw_indicators`: `data/raw/pykrx/index/kospi_fundamental.csv` (KOSPI 투자지표 `KOSPI_PER`·`KOSPI_PBR`·`KOSPI_DY`, source `pykrx`)
  - `raw_indicators`: `data/raw/fsc/index/*.csv` (금융위 KOSPI·KOSDAQ 지수 `KS11`·`KQ11`, source `fsc`, 대상 `market_index`)
  - `raw_analyst_opinions`: `data/raw/mirae/report_list.jsonl` (미래에셋증권 리서치 게시판 목록, 심화 F-54)
    - 제목에서 의견을 꺼내 매핑된 글만 적재 (`mirae_analyst.parse_opinion`). 매핑이 바뀌면 다시 적재
- 방식: 임시 테이블에 COPY로 대량 입력 후 `INSERT ... ON CONFLICT DO UPDATE`(upsert). 재실행해도 중복 없음
- 접속: `.env`의 POSTGRES_* 값 사용. 호스트에서 실행할 때 POSTGRES_HOST가 `db`(찾지 못할 때)나 `localhost`이면 127.0.0.1로 접속
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/load_raw.py [대상 ...]`
  - 대상: corp_codes, financials, audit, disclosures, news, chapters, glossary, press, indicators, corp_info, prices, pykrx_prices, pykrx_indicators, market_index, analyst (생략 시 전체)
"""
import argparse
import csv
import html
import json
import re
import socket
import sys
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parent))  # 테스트처럼 파일 경로로 불러와도 같은 폴더 모듈을 찾도록
import fss_press  # noqa: E402 - 보도자료 본문 정리 규칙 (같은 collect 폴더)
import mirae_analyst  # noqa: E402 - 애널리스트 의견 제목 해석·매핑 규칙

ROOT = Path(__file__).resolve().parents[2]
ENV = dotenv_values(ROOT / '.env')
DART_DIR = ROOT / 'data' / 'raw' / 'dart'
DISC_DIR = DART_DIR / 'disclosures'
NEWS_DIR = ROOT / 'data' / 'raw' / 'bigkinds'
GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
ECOS_PATH = ROOT / 'data' / 'raw' / 'ecos' / 'ktb_daily.csv'
CORP_INFO_PATH = ROOT / 'data' / 'raw' / 'fsc' / 'corp_outline.jsonl'
KRX_PRICE_DIR = ROOT / 'data' / 'raw' / 'krx' / 'daily'
PYKRX_DIR = ROOT / 'data' / 'raw' / 'pykrx'
FSC_INDEX_DIR = ROOT / 'data' / 'raw' / 'fsc' / 'index'
GLOSSARY_CATEGORIES = {'주식·시장', '금융·경제', '기업·공시'}  # docs/quiz/quiz.md 출제 분류
GLOSSARY_LEVELS = {'하수', '중수', '고수'}  # 최고 수준. 고수는 도전 자료 세트 적재 시 지정되며 관리자 웹 CSV 내보내기에 포함될 수 있음
GLOSSARY_QUIZ_TARGET = {'T': True, 'F': False}  # 출제 대상 칼럼 값
GLOSSARY_DIFFICULTIES = {'하', '중', '상'}  # 용어 난이도 (docs/quiz/term_difficulty.md 3-1)
CHAPTER_PATTERN = re.compile(r'^(\d+)장\s+(\S.*)$')  # 예: 1장 주식
BATCH = 200_000  # COPY 한 번에 넣는 행 수


def resolvable(host):
    try:
        socket.gethostbyname(host)
        return True
    except OSError:
        return False


def db_host(host):
    '''접속할 DB 호스트 (migrations/env.py와 같은 규칙)

    - Compose 내부 이름 `db`를 호스트에서 찾지 못하면 127.0.0.1
    - `localhost`도 127.0.0.1. Windows에서 localhost는 IPv6(::1)를 먼저 시도하는데,
      compose가 DB 포트를 127.0.0.1에만 열어 두어 접속이 오래 멈춤
    '''
    host = host or 'localhost'
    if host == 'localhost' or (host == 'db' and not resolvable(host)):
        return '127.0.0.1'
    return host


def connect():
    return psycopg.connect(
        host=db_host(ENV.get('POSTGRES_HOST')), port=ENV.get('POSTGRES_PORT') or 5432,
        dbname=ENV['POSTGRES_DB'], user=ENV['POSTGRES_USER'], password=ENV['POSTGRES_PASSWORD'],
        connect_timeout=10,  # 접속이 안 될 때 무한 대기하지 않도록 10초 제한
    )


def log(message):
    print(f'[{datetime.now():%H:%M:%S}] {message}', flush=True)


def blank(value):
    """빈 문자열·'-'·None을 None으로 통일"""
    if value is None:
        return None
    value = str(value).strip()
    return None if value in ('', '-') else value


def to_date(value, fmt):
    value = blank(value)
    try:
        return datetime.strptime(value, fmt).date() if value else None
    except ValueError:
        return None


def to_amount(value):
    """'1,234' 형식 문자열을 Decimal로. 숫자가 아니면 None"""
    value = blank(value)
    if value is None:
        return None
    try:
        return Decimal(value.replace(',', ''))
    except InvalidOperation:
        return None


def upsert(conn, table, columns, key, rows):
    """rows(튜플 목록)를 임시 테이블에 COPY 후 기본 키 기준 upsert. 처리 행 수 반환"""
    if not rows:
        return 0
    cols = ', '.join(columns)
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in columns if c not in key) + ', collected_at = now()'
    with conn.cursor() as cur:
        cur.execute(f'CREATE TEMP TABLE IF NOT EXISTS tmp_{table} (LIKE {table} INCLUDING DEFAULTS) ON COMMIT DELETE ROWS')
        with cur.copy(f'COPY tmp_{table} ({cols}) FROM STDIN') as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute(
            f'INSERT INTO {table} ({cols}) SELECT DISTINCT ON ({", ".join(key)}) {cols} FROM tmp_{table} '
            f'ON CONFLICT ({", ".join(key)}) DO UPDATE SET {updates}'
        )
        count = cur.rowcount
    conn.commit()
    return count


def load_batches(conn, table, columns, key, row_iter):
    """행 생성기를 BATCH 단위로 나눠 적재"""
    total, rows, start = 0, [], time.time()
    for row in row_iter:
        rows.append(row)
        if len(rows) >= BATCH:
            total += upsert(conn, table, columns, key, rows)
            rows = []
            log(f'{table} {total:,}행')
    total += upsert(conn, table, columns, key, rows)
    log(f'{table} 완료: {total:,}행 ({time.time() - start:.0f}초)')


def read_jsonl(path):
    """한 줄씩 읽음. 수집 중인 파일의 마지막 줄이 덜 써졌으면 건너뜀"""
    with open(path, encoding='utf-8') as f:
        for line in f:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def load_corp_codes(conn):
    def rows():
        with open(DART_DIR / 'corp_codes.csv', encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                yield (r['corp_code'], r['corp_name'], blank(r['stock_code']), to_date(r['modify_date'], '%Y%m%d'))
    load_batches(conn, 'raw_corp_codes', ['corp_code', 'corp_name', 'stock_code', 'modify_date'], ['corp_code'], rows())


def load_financials(conn):
    columns = ['corp_code', 'bsns_year', 'reprt_code', 'fs_div', 'sj_div', 'row_no', 'ord', 'account_id',
               'account_nm', 'account_detail', 'thstrm_amount', 'frmtrm_amount', 'bfefrmtrm_amount', 'currency', 'rcept_no']

    def rows():
        for rec in read_jsonl(DART_DIR / 'full' / 'financials.jsonl'):
            if rec['status'] != '000':
                continue
            for i, it in enumerate(rec['list'], start=1):
                ord_ = blank(it.get('ord'))
                yield (
                    rec['corp_code'], rec['bsns_year'], it.get('reprt_code') or '11011', rec['fs_div'], it['sj_div'], i,
                    int(ord_) if ord_ and ord_.isdigit() else None, blank(it.get('account_id')),
                    it.get('account_nm') or '', blank(it.get('account_detail')),
                    to_amount(it.get('thstrm_amount')), to_amount(it.get('frmtrm_amount')),
                    to_amount(it.get('bfefrmtrm_amount')), blank(it.get('currency')), it['rcept_no'],
                )
    load_batches(conn, 'raw_financials', columns, ['corp_code', 'bsns_year', 'reprt_code', 'fs_div', 'sj_div', 'row_no'], rows())


def term_of(text):
    """'제56기(당기)' → 당기. 전전기를 먼저 확인 (전기가 전전기 안에 포함되므로)"""
    for term in ('전전기', '당기', '전기'):
        if text and term in text:
            return term
    return None


def opinion_group(text):
    """공백을 지운 원문에서 가장 심각한 의견 단어로 분류"""
    text = re.sub(r'\s', '', text or '')
    if not text or text == '-':
        return '확인 불가'
    # '공정하게 표시'는 적정의견의 옛 표기
    for word, group in (('거절', '의견거절'), ('부적정', '부적정'), ('한정', '한정'), ('적정', '적정'), ('공정', '적정')):
        if word in text:
            return group
    return '확인 불가'


def load_audit(conn):
    columns = ['corp_code', 'bsns_year', 'reprt_code', 'row_no', 'term_raw', 'term', 'auditor', 'opinion_raw',
               'opinion_group', 'emphasis', 'key_audit_matters', 'special_matters', 'settlement_date', 'rcept_no']

    def rows():
        for rec in read_jsonl(DART_DIR / 'full' / 'audit_opinions.jsonl'):
            if rec['status'] != '000':
                continue
            for i, it in enumerate(rec['list'], start=1):
                yield (
                    rec['corp_code'], rec['bsns_year'], '11011', i, blank(it.get('bsns_year')), term_of(it.get('bsns_year')),
                    blank(it.get('adtor')), it.get('adt_opinion'), opinion_group(it.get('adt_opinion')),
                    blank(it.get('emphs_matter')), blank(it.get('core_adt_matter')), blank(it.get('adt_reprt_spcmnt_matter')),
                    to_date(it.get('stlm_dt'), '%Y-%m-%d'), blank(it.get('rcept_no')),
                )
    load_batches(conn, 'raw_audit_opinions', columns, ['corp_code', 'bsns_year', 'reprt_code', 'row_no'], rows())


def load_disclosures(conn):
    columns = ['rcept_no', 'corp_code', 'corp_name', 'corp_cls', 'stock_code', 'report_nm', 'rcept_dt',
               'pblntf_ty', 'flr_nm', 'rm', 'doc_status', 'doc_path']
    saved = {p.stem: p.relative_to(ROOT).as_posix() for p in (DISC_DIR / 'documents').glob('*/*.zip')}
    status = {r['rcept_no']: r['status'] for r in read_jsonl(DISC_DIR / 'doc_status.jsonl')} \
        if (DISC_DIR / 'doc_status.jsonl').exists() else {}

    def rows():
        for it in read_jsonl(DISC_DIR / 'list.jsonl'):
            no = it['rcept_no']
            yield (
                no, it['corp_code'], it['corp_name'], blank(it.get('corp_cls')), blank(it.get('stock_code')),
                it['report_nm'].strip(), to_date(it['rcept_dt'], '%Y%m%d'), it['pblntf_ty'], blank(it.get('flr_nm')),
                blank(it.get('rm')), 'saved' if no in saved else status.get(no), saved.get(no),
            )
    load_batches(conn, 'raw_disclosures', columns, ['rcept_no'], rows())


def split(value):
    value = blank(value)
    return [v.strip() for v in value.split(',') if v.strip()] if value else None


def load_news(conn):
    columns = ['news_id', 'news_date', 'press', 'title', 'body_head', 'categories', 'orgs', 'keywords',
               'url', 'excluded', 'query', 'source_file']

    def rows():
        for path in sorted(NEWS_DIR.glob('NewsResult_*.xlsx')):
            df = pd.read_excel(path, dtype=str)  # 뉴스 식별자는 숫자로 읽으면 자릿수가 깨지므로 문자열
            df = df.astype(object).where(df.notna(), None)
            log(f'{path.name} {len(df):,}건')
            for r in df.to_dict('records'):
                cats = [c for c in (r['통합 분류1'], r['통합 분류2'], r['통합 분류3']) if blank(c)]
                yield (
                    r['뉴스 식별자'], to_date(r['일자'], '%Y%m%d'), r['언론사'] or '', r['제목'] or '', blank(r['본문']),
                    cats or None, split(r['기관']), split(r['키워드']), blank(r['URL']),
                    blank(r['분석제외 여부']), '코스피', path.name,
                )
    load_batches(conn, 'raw_news', columns, ['news_id'], rows())


def glossary_rows(path=GLOSSARY_PATH):
    '''용어 CSV를 (term, category, subcategory, english, explanation, source_hint, frequency, max_level, source, quiz_target,
    difficulty) 튜플로 변환

    - 같은 (용어, 분류)가 두 번 나오면 오류 (CSV를 고쳐야 함)
    - 분류는 docs/quiz/quiz.md의 3개 분류만 허용
    - 자료 빈도가 비어 있으면 None (DB에 이미 계산된 빈도가 있으면 유지)
    - 최고 수준은 `최고 수준` 칼럼이 없거나 비어 있으면 None, 값은 하수 / 중수 / 고수만 허용
    - 출처는 `출처` 칼럼이 없거나 비어 있으면 None
    - 출제 대상은 `출제 대상` 칼럼이 없으면 True, 칼럼이 있으면 T / F만 허용 (빈 값 불가)
    - 용어 난이도는 `용어 난이도` 칼럼이 없거나 비어 있으면 None, 값은 하 / 중 / 상만 허용
      - 같은 용어가 여러 분류에 있으면 난이도가 모두 같아야 함 (docs/quiz/term_difficulty.md 3-4)
    '''
    rows, seen, difficulty_of = [], set(), {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        for line_no, r in enumerate(csv.DictReader(f), start=2):
            term, category = blank(r['용어']), blank(r['분류'])
            if not term or not blank(r['쉬운 풀이']):
                raise ValueError(f'{path.name} {line_no}행: 용어 또는 쉬운 풀이가 비어 있음')
            if category not in GLOSSARY_CATEGORIES:
                raise ValueError(f'{path.name} {line_no}행: 분류 "{category}"는 {sorted(GLOSSARY_CATEGORIES)} 중 하나여야 함')
            if (term, category) in seen:
                raise ValueError(f'{path.name} {line_no}행: ({term}, {category}) 중복')
            seen.add((term, category))
            freq = blank(r.get('자료 빈도'))
            level = blank(r.get('최고 수준'))
            if level and level not in GLOSSARY_LEVELS:
                raise ValueError(f'{path.name} {line_no}행: 최고 수준 "{level}"은 {sorted(GLOSSARY_LEVELS)} 중 하나여야 함')
            if '출제 대상' in r:
                target = (r['출제 대상'] or '').strip()
                if target not in GLOSSARY_QUIZ_TARGET:
                    raise ValueError(f'{path.name} {line_no}행: 출제 대상 "{target}"은 T 또는 F여야 함')
                quiz_target = GLOSSARY_QUIZ_TARGET[target]
            else:
                quiz_target = True
            difficulty = blank(r.get('용어 난이도'))
            if difficulty and difficulty not in GLOSSARY_DIFFICULTIES:
                raise ValueError(f'{path.name} {line_no}행: 용어 난이도 "{difficulty}"는 하 / 중 / 상 중 하나여야 함')
            if difficulty_of.setdefault(term, difficulty) != difficulty:
                raise ValueError(f'{path.name} {line_no}행: {term}의 용어 난이도가 분류마다 다름 '
                                 f'("{difficulty_of[term] or ""}"와 "{difficulty or ""}")')
            rows.append((term, category, blank(r['하위 분류']), blank(r['영문/약어']), r['쉬운 풀이'].strip(),
                         blank(r['주로 나오는 자료 (예시)']), int(freq) if freq else None, level,
                         blank(r.get('출처')), quiz_target, difficulty))
    return rows


def chapter_rows(path=GLOSSARY_PATH):
    '''용어 CSV의 `챕터` 칼럼에서 (chapter_no, title) 목록 추출 (번호 순)

    - 형식: `<번호>장 <이름>` (예: 1장 주식)
    - 한 챕터는 이름 1개, 분류 1개에만 대응 (다르면 CSV 오류)
    '''
    titles, categories = {}, {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        for line_no, r in enumerate(csv.DictReader(f), start=2):
            m = CHAPTER_PATTERN.match((r['챕터'] or '').strip())
            if not m:
                raise ValueError(f'{path.name} {line_no}행: 챕터 "{r["챕터"]}"는 "<번호>장 <이름>" 형식이어야 함')
            no, title, category = int(m.group(1)), m.group(2).strip(), blank(r['분류'])
            if titles.setdefault(no, title) != title:
                raise ValueError(f'{path.name} {line_no}행: {no}장 이름이 "{titles[no]}"와 "{title}"로 다름')
            if categories.setdefault(no, category) != category:
                raise ValueError(f'{path.name} {line_no}행: {no}장 분류가 "{categories[no]}"와 "{category}"로 다름')
    return sorted(titles.items())


def load_chapters(conn):
    '''챕터 적재. 수료 조건 포함 여부는 현재 모든 챕터 TRUE (docs/tech_spec.md 학습 구조)'''
    rows = chapter_rows()
    sql = '''
        INSERT INTO learn_chapters (chapter_no, title, required_for_completion) VALUES (%s, %s, TRUE)
        ON CONFLICT (chapter_no) DO UPDATE SET title = EXCLUDED.title
    '''
    with conn.cursor() as cur:
        cur.executemany(sql, rows)
    conn.commit()
    log(f'learn_chapters 완료: {len(rows)}행 ({", ".join(f"{n}장 {t}" for n, t in rows)})')


def load_glossary(conn):
    rows = glossary_rows()
    sql = '''
        INSERT INTO glossary (term, category, subcategory, english, explanation, source_hint, frequency, max_level,
                              source, quiz_target, difficulty)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (term, category) DO UPDATE SET
            subcategory = EXCLUDED.subcategory, english = EXCLUDED.english, explanation = EXCLUDED.explanation,
            source_hint = EXCLUDED.source_hint, frequency = COALESCE(EXCLUDED.frequency, glossary.frequency),
            max_level = CASE WHEN glossary.max_level = '고수' THEN '고수'
                             ELSE COALESCE(EXCLUDED.max_level, glossary.max_level) END,
            source = EXCLUDED.source, quiz_target = EXCLUDED.quiz_target, difficulty = EXCLUDED.difficulty,
            updated_at = now()
    '''
    with conn.cursor() as cur:
        cur.executemany(sql, rows)
    conn.commit()
    log(f'glossary 완료: {len(rows):,}행 (CSV에서 빠진 용어는 지우지 않음)')


def press_row(item, pdf_text=None):
    '''금감원 보도자료 API 항목 1건을 raw_press_releases 행으로. 본문은 PDF 본문 우선, 없으면 API 요약'''
    body = fss_press.clean_pdf_text(pdf_text) if pdf_text else ''
    body = body or fss_press.clean_summary(item.get('contentKor') or item.get('contentsKor'))
    files = [{'name': html.unescape(n), 'url': u} for n, u in fss_press.attachments(item)]
    return (
        'fss', str(item['contentId']), html.unescape(item['subject']).strip(), to_date(item['regDate'][:10], '%Y-%m-%d'),
        blank(item.get('publishOrg')), body or None, item['originUrl'], json.dumps(files, ensure_ascii=False) if files else None,
    )


def load_press(conn):
    columns = ['source', 'source_key', 'title', 'published_at', 'publisher', 'body', 'url', 'attachments']
    items = {r['contentId']: r for r in read_jsonl(fss_press.LIST_PATH)}  # 같은 contentId는 마지막 줄 사용

    def rows():
        for it in items.values():
            txt = fss_press.pdf_path(it).with_suffix('.txt')
            yield press_row(it, txt.read_text(encoding='utf-8') if txt.exists() else None)
    load_batches(conn, 'raw_press_releases', columns, ['source', 'source_key'], rows())


def load_indicators(conn):
    columns = ['indicator_code', 'obs_date', 'value', 'unit', 'frequency', 'source']

    def rows():
        with open(ECOS_PATH, encoding='utf-8', newline='') as f:
            for r in csv.DictReader(f):
                yield (r['indicator_code'], to_date(r['obs_date'], '%Y%m%d'), Decimal(r['value']), blank(r['unit']), 'D', 'ecos')
    load_batches(conn, 'raw_indicators', columns, ['indicator_code', 'obs_date'], rows())


MARKETS = {'유가': 'KOSPI', '코스닥': 'KOSDAQ', '코넥스': 'KONEX'}  # 그 밖(기타)은 NULL


def corp_info_rows(items, stock_codes):
    '''회사별로 lastOpegDt가 가장 늦은 이력 행을 raw_corp_info 행으로'''
    latest = {}
    for it in items:
        code = it['fssCorpUnqNo']
        if code not in latest or (it.get('lastOpegDt') or '') > (latest[code].get('lastOpegDt') or ''):
            latest[code] = it
    for code, it in sorted(latest.items()):
        month = blank(it.get('enpStacMm'))
        yield (code, stock_codes.get(code), MARKETS.get(blank(it.get('corpRegMrktDcdNm'))), None,
               blank(it.get('sicNm')), int(month) if month and month.isdigit() else None)


def load_corp_info(conn):
    with open(DART_DIR / 'corp_codes.csv', encoding='utf-8-sig', newline='') as f:
        stock_codes = {r['corp_code']: r['stock_code'].strip() for r in csv.DictReader(f) if r['stock_code'].strip()}
    columns = ['corp_code', 'stock_code', 'market', 'sector_code', 'sector_name', 'fiscal_month']
    load_batches(conn, 'raw_corp_info', columns, ['corp_code'], corp_info_rows(read_jsonl(CORP_INFO_PATH), stock_codes))


def to_int(value):
    '''정수 문자열을 int로. 빈 값·'-'는 None'''
    amount = to_amount(value)
    return int(amount) if amount is not None else None


def price_rows(path):
    '''KRX 일별 시세 CSV 1개를 raw_prices 행으로. 거래정지일은 원본대로 시가·고가·저가·거래량 0 (금융위 시세와 같은 규칙)'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            close = to_amount(r['TDD_CLSPRC'])
            if close is None:
                continue
            yield (r['ISU_CD'].strip(), to_date(r['BAS_DD'], '%Y%m%d'), 'krx', to_amount(r['TDD_OPNPRC']),
                   to_amount(r['TDD_HGPRC']), to_amount(r['TDD_LWPRC']), close, to_int(r['ACC_TRDVOL']),
                   to_int(r['ACC_TRDVAL']), to_int(r['MKTCAP']), to_int(r['LIST_SHRS']), blank(r['MKT_NM']))


def load_prices(conn, price_dir=KRX_PRICE_DIR):
    with conn.cursor() as cur:
        cur.execute('SELECT max(trade_date) FROM raw_prices WHERE source = %s', ('krx',))
        last = cur.fetchone()[0]
    since = last.strftime('%Y%m%d') if last else ''
    paths = sorted(p for p in Path(price_dir).glob('*.csv') if p.stem >= since)
    log(f'raw_prices 대상 파일 {len(paths)}개 (기준 {since or "전체"})')
    columns = ['stock_code', 'trade_date', 'source', 'open', 'high', 'low', 'close', 'volume',
               'trading_value', 'market_cap', 'listed_shares', 'market']

    def rows():
        for path in paths:
            yield from price_rows(path)
    load_batches(conn, 'raw_prices', columns, ['stock_code', 'trade_date', 'source'], rows())


def pykrx_price_rows(path, market):
    '''pykrx 수정주가 CSV 1개(한 종목)를 raw_prices 행으로. 거래대금·시가총액·상장주식수는 원본에 없어 NULL'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            close = to_amount(r['close'])
            if close is None:
                continue
            yield (r['stock_code'].strip(), to_date(r['trade_date'], '%Y-%m-%d'), 'pykrx', to_amount(r['open']),
                   to_amount(r['high']), to_amount(r['low']), close, to_int(r['volume']), None, None, None, market)


def load_pykrx_prices(conn, pykrx_dir=PYKRX_DIR):
    pykrx_dir = Path(pykrx_dir)
    with open(pykrx_dir / 'adjusted_targets.csv', encoding='utf-8-sig', newline='') as f:
        markets = {r['stock_code']: blank(r['market']) for r in csv.DictReader(f)}
    paths = sorted((pykrx_dir / 'adjusted').glob('*.csv'))
    log(f'raw_prices(pykrx) 대상 파일 {len(paths)}개')
    columns = ['stock_code', 'trade_date', 'source', 'open', 'high', 'low', 'close', 'volume',
               'trading_value', 'market_cap', 'listed_shares', 'market']

    def rows():
        for path in paths:
            yield from pykrx_price_rows(path, markets.get(path.stem))
    load_batches(conn, 'raw_prices', columns, ['stock_code', 'trade_date', 'source'], rows())


PYKRX_INDICATORS = [  # (파일, 칼럼, 지표 코드, 단위). 지수 KS11·KQ11은 금융위 지수시세(FSC_INDEX_INDICATORS)로 이전
    ('kospi_fundamental.csv', 'per', 'KOSPI_PER', '배'),
    ('kospi_fundamental.csv', 'pbr', 'KOSPI_PBR', '배'),
    ('kospi_fundamental.csv', 'dividend_yield', 'KOSPI_DY', '%'),
]
FSC_INDEX_INDICATORS = [  # 금융위원회_지수시세정보 (fsc_index.py)
    ('kospi_ohlcv.csv', 'close', 'KS11', 'pt'),
    ('kosdaq_ohlcv.csv', 'close', 'KQ11', 'pt'),
]


def index_indicator_rows(specs, index_dir, source):
    '''지수·투자지표 CSV(trade_date 열)를 raw_indicators 행으로. 빈 값은 건너뛰고 0은 그대로, 파일이 없으면 건너뜀'''
    for name, column, code, unit in specs:
        path = Path(index_dir) / name
        if not path.exists():
            continue
        with open(path, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                value = to_amount(r[column])
                if value is None:
                    continue
                yield (code, to_date(r['trade_date'], '%Y-%m-%d'), value, unit, 'D', source)


def pykrx_indicator_rows(index_dir=PYKRX_DIR / 'index'):
    '''pykrx KOSPI 투자지표(PER·PBR·배당수익률) CSV를 raw_indicators 행으로'''
    return index_indicator_rows(PYKRX_INDICATORS, index_dir, 'pykrx')


def market_index_rows(index_dir=FSC_INDEX_DIR):
    '''금융위 KOSPI·KOSDAQ 지수 CSV를 raw_indicators 행으로 (종가)'''
    return index_indicator_rows(FSC_INDEX_INDICATORS, index_dir, 'fsc')


def load_pykrx_indicators(conn):
    columns = ['indicator_code', 'obs_date', 'value', 'unit', 'frequency', 'source']
    load_batches(conn, 'raw_indicators', columns, ['indicator_code', 'obs_date'], pykrx_indicator_rows())


def load_market_index(conn):
    columns = ['indicator_code', 'obs_date', 'value', 'unit', 'frequency', 'source']
    load_batches(conn, 'raw_indicators', columns, ['indicator_code', 'obs_date'], market_index_rows())


def analyst_rows(items):
    '''수집 목록 행 중 의견이 매핑된 글만 raw_analyst_opinions 행으로'''
    for it in items:
        parsed = mirae_analyst.parse_opinion(it['title'])
        if parsed:
            yield (mirae_analyst.BROKER, it['post_id'], to_date(it['date'], '%Y-%m-%d'), it['title'], parsed['target_type'],
                   parsed['stock_code'], parsed['sector'], parsed['opinion_raw'], parsed['opinion'])


def load_analyst(conn):
    columns = ['broker', 'post_id', 'published_at', 'title', 'target_type', 'stock_code', 'sector', 'opinion_raw', 'opinion']
    items = read_jsonl(mirae_analyst.LIST_PATH) if mirae_analyst.LIST_PATH.exists() else []
    load_batches(conn, 'raw_analyst_opinions', columns, ['broker', 'post_id'], analyst_rows(items))


LOADERS = {
    'corp_codes': load_corp_codes, 'financials': load_financials, 'audit': load_audit,
    'disclosures': load_disclosures, 'news': load_news, 'chapters': load_chapters, 'glossary': load_glossary,
    'press': load_press, 'indicators': load_indicators, 'corp_info': load_corp_info, 'prices': load_prices,
    'pykrx_prices': load_pykrx_prices, 'pykrx_indicators': load_pykrx_indicators, 'market_index': load_market_index,
    'analyst': load_analyst,
}


def run(targets=None):
    '''지정한 raw 테이블 적재 (targets 생략 시 전체)'''
    with connect() as conn:
        for name in targets or LOADERS:
            log(f'{name} 적재 시작')
            LOADERS[name](conn)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('targets', nargs='*', choices=list(LOADERS), help='생략 시 전체')
    run(parser.parse_args().targets)
