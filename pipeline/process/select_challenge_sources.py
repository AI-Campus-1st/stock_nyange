'''도전 자료 세트 자료 후보 선정: 공시·보도자료 원문에서 고수 문항 자료로 쓸 후보를 골라 JSONL로 저장

- 용도: '도전' 탭 자료 세트(실제 자료 1건 + 문항 3~5개)의 자료 후보 (docs/quiz/quiz_prod_plan_high.md 5장 ① 자료 후보 선정)
- 명령
  - export: `--chapter`(3장), `--kind`(rights 유상증자 / buyback 자기주식 취득) 공시 후보를 최신순으로 저장
    - `--since`: 이 날짜 이후 접수 공시만 (생략 시 최근 5년, 계획서 3장 '기간')
    - `--limit`: 저장할 후보 수 (기본 DEFAULT_LIMIT)
    - `--risk-type`: `mart_disclosure_labels.risk_type`으로 1차 필터 (예: 자금조달). 라벨 테이블이 없거나 비어 있으면
      필터 없이 진행하고 안내 문구 출력
  - export-ranked: 3장 하위 분류(`--kind` capital 자본 변동 / finance 재무·실적 / governance 주주·지배구조 /
    notice 공시 제도)별 공시 후보를 최신 거래일 시가총액이 큰 회사 순서로 저장 (계획서 5장 ① 하위 분류별 선정)
    - 하위 분류마다 대상 보고서명은 SUBCATEGORY_REPORTS. 주요사항보고서(B)와 거래소공시(I)를 함께 사용
    - 시가총액: `raw_prices`의 최신 거래일 값. 비어 있으면 `data/raw/fsc/daily/`의 최신 CSV(fsc_daily_prices.py 저장본)
      - 최신 거래일 시가총액이 없는 회사(상장폐지 등)는 제외
    - 회사당 1건(시가총액 순서 안에서 최신 공시), 같은 보고서 종류는 MAX_PER_REPORT건까지 (자료 종류 분산)
  - export-press: 보도자료 후보를 최신순으로 저장 (`--chapter` 1~3, `--subcategory`로 하위 분류 한정 가능)
    - 대상: `raw_press_releases` 중 PRESS_SOURCES(금융위·정책브리핑·금감원). 한국거래소(krx)는 원문 재게시 금지로 제외
    - 하위 분류: 본문에 나온 해당 챕터 용어의 하위 분류 중 가장 많이 나온 것
    - 보도자료가 아직 없으면 안내 문구만 출력하고 파일을 만들지 않음 (보도자료 탑재 후 다시 실행)
- 3장 대상 공시 (`raw_disclosures`)
  - 주요사항보고서(`pblntf_ty = 'B'`) 중 원문 본문(`body`)을 추출한 공시
  - 보고서명이 KIND_REPORTS의 원 공시명과 같은 공시. 정정·첨부추가 공시(`[`로 시작하는 보고서명)는 제외
    (원 공시와 내용이 거의 같아 자료가 겹침)
- 본문 정리
  - 본문 구간: 첫 번째 번호 항목(`1. ...`)부터 '기타 투자판단에 참고할 사항' 제목 앞까지
    - 회사명·대표이사·작성 책임자 등 머리말은 개인 이름이 들어 있어 제외
  - 목록 줄(`items`): 본문 구간의 표 행(`항목 | 값 | ...`)을 `항목: 값 ...` 형식으로 변환 (`passage_format = 'list'`용)
    - 항목명과 값은 원문 그대로 유지. 마지막 칸이 '-'(값 없음)인 행과 ITEM_MAX_LEN자를 넘는 행(정관 조문 전문 등)은 제외
  - 서술 문장(`notes`): '기타 투자판단에 참고할 사항' 아래 서술형 문단의 완결 문장
    - 다음 표 행, `▶` 안내, `【` 소제목, `(단위` 표기가 나오면 문단 끝
    - 문장 앞의 번호·기호(`1)`, `(1)`, `가.`, `-.`, `※` 등)는 지움. 줄바꿈은 공백 하나로 바꿈 (원문 대조는 공백 정규화 후 비교)
- 용어 밀도
  - 출제 범위 용어: `shared/glossary_terms.csv`에서 대상 챕터 이하 챕터의 정식 용어와 영문·약어 (계획서 5장 ①)
    - 영문·약어는 쉼표로 나뉜 값마다 영문 단어 경계에서 대소문자까지 같을 때만 일치 (예: 'CB', 'Convertible Bond')
    - 세트 챕터는 선수 용어가 속한 챕터 중 가장 뒤 챕터이므로 3장 자료는 1~3장 용어를 모두 셈
  - 검색 범위: 목록 줄과 서술 문장 (문항 자료로 발췌할 수 있는 부분만. 정관 조문 등 부속 표는 제외)
  - 긴 용어와 겹치는 짧은 용어는 세지 않음 (예: '유상증자' 안의 '증자', '자기주식 취득' 안의 '주식')
  - 용어 사이 띄어쓰기는 있어도 없어도 일치 (예: '자기주식 취득' = '자기주식취득'). 단, 줄바꿈을 넘어서는 일치는 제외
  - 서로 다른 용어가 MIN_TERMS개 미만이면 후보에서 제외
- 후보 분산: 같은 회사는 위 조건을 통과한 공시 중 1건만 (export는 최신순, export-ranked는 시가총액 순)
- 출력: `data/processed/challenge_sources/<챕터>_<kind>_candidates.jsonl` (작업용 중간 파일, 커밋 제외)
  - 공시 필드: rcept_no, corp_name, report_nm, rcept_dt, url(DART 링크), terms, term_count, items, notes
  - 공통 필드 (세트 원본의 source와 같은 이름. export-ranked·export-press): source_type(disclosure / press),
    source_key(공시 rcept_no / 보도자료 '<source>:<source_key>'), title, publisher, published_at, url, subcategory
    - export-ranked는 market_cap(원), market_cap_date 추가, export-press는 paragraphs(문단 목록) 사용
  - 사람이 후보 중 세트로 만들 자료를 고르고 발췌 (계획서 5장 ② 세트 자료 확정)
- 실행: 저장소 루트에서
  - `.venv/Scripts/python pipeline/process/select_challenge_sources.py export --chapter 3 --kind rights --limit 5`
  - `.venv/Scripts/python pipeline/process/select_challenge_sources.py export-ranked --kind capital --limit 10`
  - `.venv/Scripts/python pipeline/process/select_challenge_sources.py export-press --chapter 1 --limit 20`
'''
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
OUT_DIR = ROOT / 'data' / 'processed' / 'challenge_sources'
DART_URL = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={}'
FSC_DAILY_DIR = ROOT / 'data' / 'raw' / 'fsc' / 'daily'
CHAPTERS = (3,)        # 공시 자료 챕터 (export, export-ranked)
PRESS_CHAPTERS = (1, 2, 3)
KIND_REPORTS = {
    'rights': '주요사항보고서(유상증자결정)',
    'buyback': '주요사항보고서(자기주식취득결정)',
}
# 3장 하위 분류별 대상 공시: kind → (하위 분류, 보고서명 정규식). 보고서명은 공백을 모두 지운 뒤 전체 일치
SUBCATEGORY_REPORTS = {
    'capital': ('자본 변동', r'주요사항보고서\((유상증자결정|무상증자결정|자기주식취득결정|자기주식처분결정'
                          r'|감자결정|전환사채권발행결정)\)'),
    'finance': ('재무·실적', r'감사보고서제출'),
    'governance': ('주주·지배구조', r'주요사항보고서\((회사합병결정|회사분할결정)\)|최대주주변경'
                                r'|최대주주변경을수반하는주식양수도계약체결'),
    'notice': ('공시 제도', r'불성실공시법인지정(예고)?(\(.+\))?|조회공시요구\(.+\)'),
}
MAX_PER_REPORT = 2     # export-ranked 1차 선정에서 같은 보고서 종류 최대 후보 수
MIN_SOURCE_CHARS = 300 # export-ranked 후보의 발췌 가능 글자 수 하한 (자료 분량 기준 300자)
PRESS_SOURCES = ('fsc', 'korea_kr', 'fss', 'fss_alert')   # 원문 게재 가능 보도자료 (krx 제외)
PARAGRAPH_MIN_LEN, PARAGRAPH_MAX_LEN = 30, 600              # 보도자료 문단 길이 범위
MIN_TERMS = 3          # 서로 다른 출제 범위 용어 최소 개수 (계획서 3장 '용어 밀도')
DEFAULT_LIMIT = 30
YEARS_BACK = 5         # --since 생략 시 기간
NOTE_MIN_LEN, NOTE_MAX_LEN = 20, 300
ITEM_MAX_LEN = 200     # 이보다 긴 목록 줄(정관 조문 전문 등)은 발췌 자료로 쓰기 어려워 제외
# 용어가 다른 단어의 일부로만 쓰인 경우 (용어: 제외할 더 긴 단어). 사전에 없는 긴 단어만 등록
PART_OF = {
    '주식': ['주식회사'],
}

ITEM_START = re.compile(r'^1\.\s*\S')                                      # 본문 구간 시작: 첫 번호 항목
NOTES_HEAD = re.compile(r'^\d{1,2}\.\s*기타\s*투자판단에\s*참고할\s*사항')   # 서술형 문단 제목
NOTES_END = ('▶', '【', '(단위')                                            # 서술형 문단 끝 (표 행 포함)
SENT_SPLIT = re.compile(r'(?<=\S[다음함됨임]\.)\s*')                  # 공백 뒤 '다.'는 목록 기호라 자르지 않음
COMPLETE = re.compile(r'(다|음|함|됨|임)\.$')
# 문장 앞 번호·기호: 1) (1) 가. -. - ※ 등. 공백 뒤나 문장 처음에 올 때만
BULLET = re.compile(r'(?:^|(?<=\s))(?:\d{1,2}\)|\(\d{1,2}\)|[가나다라마바사아자차카타파하]\.|-\.?|※|ㆍ|•|○)\s*')
ASCII_WORD = re.compile(r'[A-Za-z]')  # 영문·약어 값 판정: 영문자가 1개 이상 들어 있는 값


def is_original(report_nm):
    '''정정·첨부추가 공시가 아닌 원 공시 여부 (정정 공시는 보고서명이 '[기재정정]'처럼 '['로 시작)'''
    return not (report_nm or '').lstrip().startswith('[')


def split_body(body):
    '''원문 본문 → (본문 구간 줄 목록, 서술형 문단 줄 목록)

    - 본문 구간: 첫 번호 항목부터 '기타 투자판단에 참고할 사항' 제목 앞까지 (제목이 없으면 `【`·`▶` 줄 앞까지)
    - 서술형 문단: 제목 다음 줄(제목과 같은 줄의 나머지 글 포함)부터 NOTES_END나 표 행이 나오기 전까지
    '''
    lines = [l.strip() for l in (body or '').splitlines() if l.strip()]
    start = next((i for i, l in enumerate(lines) if ITEM_START.match(l)), 0)
    head = next((i for i in range(start, len(lines)) if NOTES_HEAD.match(lines[i]) and ' | ' not in lines[i]), None)
    if head is None:
        end = next((i for i in range(start, len(lines)) if lines[i].startswith(NOTES_END[:2])), len(lines))
        return lines[start:end], []
    notes = []
    rest = lines[head][NOTES_HEAD.match(lines[head]).end():].strip()
    if rest:
        notes.append(rest)
    for line in lines[head + 1:]:
        if ' | ' in line or line.startswith(NOTES_END):
            break
        notes.append(line)
    return lines[start:head], notes


def row_to_item(line):
    '''표 행 1줄 → '항목: 값 ...' (표 행이 아니거나, 마지막 칸이 '-'이거나, ITEM_MAX_LEN자를 넘으면 None)'''
    if ' | ' not in line:
        return None
    cells = [c.strip() for c in line.split(' | ')]
    name, values = cells[0].rstrip(':').strip(), [c for c in cells[1:] if c]
    if not name or not values or values[-1] == '-':
        return None
    item = name + ': ' + ' '.join(values)
    return item if len(item) <= ITEM_MAX_LEN else None


def body_to_items(body):
    '''원문 본문의 본문 구간 표 행 → '항목: 값 ...' 목록 줄 (항목명·값은 원문 그대로)'''
    main, _ = split_body(body)
    return [item for item in (row_to_item(l) for l in main) if item]


def note_sentences(body):
    ''''기타 투자판단에 참고할 사항' 서술형 문단의 완결 문장 목록 (중복 제거, 순서 유지)'''
    _, notes = split_body(body)
    text = re.sub(r'\s+', ' ', ' '.join(notes)).strip()
    out = []
    for piece in SENT_SPLIT.split(text):
        # 마지막 번호·기호 뒤부터가 문장 (예: '1) 기타사항 -.금번 유상증자는 ...' → '금번 유상증자는 ...')
        marks = list(BULLET.finditer(piece))
        if marks and marks[-1].end() < len(piece):
            piece = piece[marks[-1].end():]
        piece = piece.strip()
        if COMPLETE.search(piece) and NOTE_MIN_LEN <= len(piece) <= NOTE_MAX_LEN:
            out.append(piece)
    return list(dict.fromkeys(out))


def load_terms(chapter, path=GLOSSARY_PATH):
    '''출제 범위 용어 → [(표시 이름, 정규식)] 목록. 대상 챕터 이하 챕터의 용어와 영문·약어

    - 같은 용어가 여러 분류에 있으면 1번만
    - 영문·약어는 '전환사채'의 'Convertible Bond, CB'처럼 쉼표로 나뉜 값마다 1개 정규식. 표시 이름은 한글 용어
      - 앞뒤가 영문자·숫자가 아닐 때만 일치 (예: 'ABCB'의 'CB'는 제외)
    '''
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = [r for r in csv.DictReader(f) if int(re.match(r'\d+', r['챕터']).group()) <= chapter]
    out, seen = [], set()
    for r in rows:
        term = r['용어'].strip()
        if term in seen:
            continue
        seen.add(term)
        out.append((term, term_pattern(term)))
        for part in (r['영문/약어'] or '').split(','):
            part = part.strip()
            if ASCII_WORD.search(part):
                out.append((term, re.compile(rf'(?<![A-Za-z0-9]){re.escape(part)}(?![A-Za-z0-9])')))
    return out


def term_pattern(term):
    '''한글 용어 정규식: 띄어쓰기 자리는 공백 유무 모두 일치 (줄바꿈은 제외해 목록 줄 경계를 넘지 않음)'''
    return re.compile(r'[^\S\n]*'.join(re.escape(w) for w in term.split()))


def find_terms(text, terms):
    '''본문에 나오는 서로 다른 용어 목록 (처음 나온 순서)

    - 긴 일치부터 자리를 차지하고, 이미 차지한 자리와 겹치는 짧은 일치는 버림 (예: '유상증자' 안의 '증자')
    - PART_OF의 긴 단어 안에서만 쓰인 용어는 세지 않음 (예: '주식회사'의 '주식')
    '''
    text = text or ''
    hits = []
    for name, pattern in terms:
        blocked = [(m.start(), m.end()) for longer in PART_OF.get(name, []) for m in re.finditer(re.escape(longer), text)]
        for m in pattern.finditer(text):
            if m.end() > m.start() and not any(s <= m.start() and m.end() <= e for s, e in blocked):
                hits.append((m.start(), m.end(), name))
    taken, found = [], {}
    for s, e, name in sorted(hits, key=lambda h: (-(h[1] - h[0]), h[0])):
        if any(s < te and ts < e for ts, te in taken):
            continue
        taken.append((s, e))
        found[name] = min(found.get(name, s), s)
    return sorted(found, key=found.get)


def build_candidate(row, terms):
    '''공시 1건(dict) → 후보 dict (정정 공시이거나 용어가 MIN_TERMS개 미만이면 None)'''
    if not is_original(row['report_nm']):
        return None
    items = body_to_items(row['body'])
    notes = note_sentences(row['body'])
    found = find_terms('\n'.join(items + notes), terms)
    if len(found) < MIN_TERMS:
        return None
    day = row['rcept_dt']
    return {'rcept_no': row['rcept_no'], 'corp_name': row['corp_name'], 'report_nm': row['report_nm'],
            'rcept_dt': day.isoformat() if hasattr(day, 'isoformat') else day, 'url': DART_URL.format(row['rcept_no']),
            'terms': found, 'term_count': len(found), 'items': items, 'notes': notes}


def select_candidates(rows, terms, limit=None):
    '''최신순 공시 dict 목록 → 회사당 1건, 최대 limit개 후보 (rows는 최신순으로 정렬되어 있어야 함)

    - 회사의 최신 공시가 후보 조건(정정 공시 아님, 용어 MIN_TERMS개 이상)을 통과하지 못하면 그다음 공시를 확인
    '''
    chosen, seen_corp = [], set()
    for row in rows:
        corp = row.get('corp_code') or row['corp_name']
        if corp in seen_corp:
            continue
        cand = build_candidate(row, terms)
        if cand is None:
            continue
        seen_corp.add(corp)
        chosen.append(cand)
        if limit and len(chosen) >= limit:
            break
    return chosen


def labels_ready(conn):
    '''mart_disclosure_labels 테이블이 있고 행이 1건 이상인지'''
    if conn.execute('SELECT to_regclass(%s)', ('mart_disclosure_labels',)).fetchone()[0] is None:
        return False
    return conn.execute('SELECT EXISTS (SELECT 1 FROM mart_disclosure_labels)').fetchone()[0]


def iter_disclosures(conn, kind, since, risk_types=None):
    '''3장 대상 공시를 최신순으로 1건씩 dict로 반환. 본문이 커서 서버 측 커서로 나눠 읽음'''
    sql = '''SELECT d.rcept_no, d.corp_code, d.corp_name, d.report_nm, d.rcept_dt, d.body FROM raw_disclosures d
             {join}
             WHERE d.pblntf_ty = 'B' AND d.body IS NOT NULL AND d.body <> '' AND d.report_nm = %(report_nm)s
               AND d.report_nm NOT LIKE '[%%' AND d.rcept_dt >= %(since)s {where}
             ORDER BY d.rcept_dt DESC, d.rcept_no DESC'''
    params = {'report_nm': KIND_REPORTS[kind], 'since': since}
    join = where = ''
    if risk_types:
        join = 'JOIN mart_disclosure_labels l ON l.rcept_no = d.rcept_no'
        where = 'AND l.risk_type = ANY(%(risk_types)s)'
        params['risk_types'] = risk_types
    keys = ['rcept_no', 'corp_code', 'corp_name', 'report_nm', 'rcept_dt', 'body']
    with conn.cursor(name='challenge_sources') as cur:
        cur.itersize = 200
        cur.execute(sql.format(join=join, where=where), params)
        for r in cur:
            yield dict(zip(keys, r))


def default_since(today=None):
    '''--since 생략 시 시작일: 오늘에서 YEARS_BACK년 전 같은 날짜'''
    today = today or date.today()
    try:
        return today.replace(year=today.year - YEARS_BACK)
    except ValueError:  # 2월 29일
        return today.replace(year=today.year - YEARS_BACK, day=28)


def export(conn, chapter, kind, since=None, limit=DEFAULT_LIMIT, risk_types=None, log=print):
    '''후보 JSONL 저장 → (저장 경로, 후보 수)'''
    since = since or default_since()
    if risk_types and not labels_ready(conn):
        log('mart_disclosure_labels가 없거나 비어 있어 risk_type 필터 없이 진행')
        risk_types = None
    terms = load_terms(chapter)
    cands = select_candidates(iter_disclosures(conn, kind, since, risk_types), terms, limit)
    return write_candidates(f'{chapter}_{kind}', cands), len(cands)


def write_candidates(name, cands):
    '''후보 목록을 OUT_DIR/<name>_candidates.jsonl로 저장 → 저장 경로'''
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f'{name}_candidates.jsonl'
    with open(out_path, 'w', encoding='utf-8') as f:
        for c in cands:
            f.write(json.dumps(c, ensure_ascii=False) + '\n')
    return out_path


def iso(day):
    '''date 값은 YYYY-MM-DD 문자열로, 문자열은 그대로'''
    return day.isoformat() if hasattr(day, 'isoformat') else day


# ---------------------------------------------------------------- 하위 분류별 공시 (시가총액 순)

def compact(name):
    '''보고서명의 공백을 모두 지운 문자열 (DB 보고서명의 띄어쓰기 차이를 흡수)'''
    return re.sub(r'\s+', '', name or '')


def matches_kind(report_nm, kind):
    '''보고서명이 하위 분류 kind의 대상 공시인지'''
    return re.fullmatch(SUBCATEGORY_REPORTS[kind][1], compact(report_nm)) is not None


def report_type(report_nm):
    '''자료 분산용 보고서 종류: 공백을 지우고 끝 괄호 설명을 뗀 이름

    - 주요사항보고서는 괄호 안이 공시 종류이므로 그대로 사용 (예: 주요사항보고서(감자결정))
    - 거래소공시는 괄호 안이 사유이므로 뗌 (예: 불성실공시법인지정예고(공시번복) → 불성실공시법인지정예고)
    '''
    name = compact(report_nm)
    if name.startswith('주요사항보고서'):
        return name
    return re.sub(r'\(.*\)$', '', name)


def caps_from_csv(directory=FSC_DAILY_DIR):
    '''금융위 일별 시세 CSV 중 가장 최근 날짜 파일 → ({종목코드: 시가총액}, 기준일). 파일이 없으면 ({}, None)'''
    files = sorted(p for p in Path(directory).glob('*.csv') if p.stem.isdigit() and len(p.stem) == 8)
    if not files:
        return {}, None
    caps = {}
    with open(files[-1], encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            code, cap = (r.get('srtnCd') or '').strip(), (r.get('mrktTotAmt') or '').strip()
            if code and cap.isdigit():
                caps[code.zfill(6)] = int(cap)
    day = files[-1].stem
    return caps, f'{day[:4]}-{day[4:6]}-{day[6:]}'


def latest_market_caps(conn, directory=FSC_DAILY_DIR):
    '''최신 거래일 시가총액 → ({종목코드: 시가총액}, 기준일). raw_prices 우선, 비어 있으면 최신 CSV'''
    day = conn.execute('SELECT max(trade_date) FROM raw_prices').fetchone()[0]
    if day:
        rows = conn.execute('SELECT stock_code, market_cap FROM raw_prices WHERE trade_date = %s AND market_cap IS NOT NULL',
                            (day,)).fetchall()
        return {code.strip(): int(cap) for code, cap in rows}, iso(day)
    return caps_from_csv(directory)


def iter_kind_rows(conn, kind, since):
    '''하위 분류 kind의 대상 공시 목록 (본문 제외, 정정 공시 제외)'''
    sql = r'''SELECT rcept_no, corp_code, corp_name, stock_code, report_nm, rcept_dt FROM raw_disclosures
              WHERE pblntf_ty IN ('B', 'I') AND body IS NOT NULL AND body <> '' AND report_nm NOT LIKE '[%%'
                AND rcept_dt >= %(since)s AND regexp_replace(report_nm, '\s+', '', 'g') ~ %(pattern)s'''
    keys = ['rcept_no', 'corp_code', 'corp_name', 'stock_code', 'report_nm', 'rcept_dt']
    params = {'since': since, 'pattern': '^(' + SUBCATEGORY_REPORTS[kind][1] + ')$'}
    rows = [dict(zip(keys, r)) for r in conn.execute(sql, params).fetchall()]
    return [r for r in rows if matches_kind(r['report_nm'], kind)]


def rank_by_market_cap(rows, caps):
    '''시가총액이 있는 회사의 공시만 남겨 (시가총액 내림차순, 같은 회사 안에서는 최신 접수순)으로 정렬'''
    ranked = [dict(r, market_cap=caps[(r.get('stock_code') or '').strip()])
              for r in rows if (r.get('stock_code') or '').strip() in caps]
    ranked.sort(key=lambda r: (str(iso(r['rcept_dt'])), r['rcept_no']), reverse=True)
    ranked.sort(key=lambda r: -r['market_cap'])   # 안정 정렬이라 같은 시가총액 안에서는 최신순 유지
    return ranked


def source_chars(cand):
    '''후보에서 발췌할 수 있는 글자 수 (목록 줄 + 서술 문장)'''
    return sum(len(x) for x in cand['items'] + cand['notes'])


def select_ranked(rows, terms, fetch_body, limit=None, max_per_report=MAX_PER_REPORT, min_chars=MIN_SOURCE_CHARS):
    '''시가총액 순 공시 목록 → 회사당 1건, 최대 limit개 후보 (결과도 시가총액 순)

    - 본문은 후보 검사 직전에 fetch_body(rcept_no)로 가져옴 (대상 공시 전체의 본문을 한꺼번에 읽지 않음)
    - 회사의 최신 공시가 후보 조건을 통과하지 못하면 같은 회사의 그다음 공시를 확인
    - 발췌할 수 있는 글자 수가 min_chars 미만인 공시는 제외 (자료 분량 기준을 채울 수 없음)
    - 자료 종류 분산: 1차로 같은 보고서 종류를 max_per_report건까지만 고르고, limit에 모자라면 2차로 제한 없이 채움
      - 대상 공시의 보고서 종류가 1가지뿐이면(예: 재무·실적의 감사보고서제출) 1차부터 제한 없음
    '''
    if len({report_type(r['report_nm']) for r in rows}) <= 1:
        max_per_report = None
    cache = {}

    def candidate(i, row):
        if i not in cache:
            cand = build_candidate(dict(row, body=fetch_body(row['rcept_no'])), terms)
            cache[i] = cand if cand and source_chars(cand) >= min_chars else None
        return cache[i]

    picked, seen_corp, per_report = {}, set(), {}
    for cap in ([max_per_report, None] if max_per_report else [None]):
        for i, row in enumerate(rows):
            if limit and len(picked) >= limit:
                break
            corp = row.get('corp_code') or row['corp_name']
            kind = report_type(row['report_nm'])
            if i in picked or corp in seen_corp or (cap and per_report.get(kind, 0) >= cap):
                continue
            cand = candidate(i, row)
            if cand is None:
                continue
            seen_corp.add(corp)
            per_report[kind] = per_report.get(kind, 0) + 1
            picked[i] = dict(cand, market_cap=row['market_cap'])
    return [picked[i] for i in sorted(picked)]


def disclosure_source_fields(cand, subcategory):
    '''공시 후보에 세트 원본 source와 같은 이름의 공통 필드를 더함'''
    return dict(cand, source_type='disclosure', source_key=cand['rcept_no'], title=cand['report_nm'],
                publisher=cand['corp_name'], published_at=cand['rcept_dt'], subcategory=subcategory)


def export_ranked(conn, kind, since=None, limit=DEFAULT_LIMIT, log=print):
    '''3장 하위 분류 kind의 공시 후보를 시가총액 순으로 저장 → (저장 경로, 후보 수)'''
    since = since or default_since()
    caps, cap_date = latest_market_caps(conn)
    if not caps:
        raise SystemExit('시가총액 자료 없음: raw_prices를 적재하거나 fsc_daily_prices.py로 최신 거래일 CSV를 저장한 뒤 다시 실행')
    subcategory = SUBCATEGORY_REPORTS[kind][0]
    rows = rank_by_market_cap(iter_kind_rows(conn, kind, since), caps)
    log(f'{subcategory}: 대상 공시 {len(rows)}건 (시가총액 기준일 {cap_date})')

    def fetch_body(rcept_no):
        return conn.execute('SELECT body FROM raw_disclosures WHERE rcept_no = %s', (rcept_no,)).fetchone()[0]

    cands = [dict(disclosure_source_fields(c, subcategory), market_cap_date=cap_date)
             for c in select_ranked(rows, load_terms(3), fetch_body, limit)]
    return write_candidates(f'3_{kind}', cands), len(cands)


# ---------------------------------------------------------------- 보도자료 (탑재 후 사용)

def load_term_subcategories(chapter, path=GLOSSARY_PATH):
    '''해당 챕터 용어 → 하위 분류 (같은 용어가 여러 하위 분류에 있으면 처음 나온 행)'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        out = {}
        for r in csv.DictReader(f):
            if int(re.match(r'\d+', r['챕터']).group()) == chapter:
                out.setdefault(r['용어'].strip(), (r['하위 분류'] or '').strip())
        return out


def press_paragraphs(body):
    '''보도자료 본문 → 문단 목록: 줄 단위, 연속 공백 정리, 길이 범위 안, 표 행(' | ') 제외, 중복 제거 (순서 유지)'''
    out = []
    for line in (body or '').splitlines():
        line = re.sub(r'\s+', ' ', line).strip()
        if ' | ' not in line and PARAGRAPH_MIN_LEN <= len(line) <= PARAGRAPH_MAX_LEN:
            out.append(line)
    return list(dict.fromkeys(out))


def press_subcategory(found, term_subcats):
    '''본문 용어 목록 → 가장 많이 나온 하위 분류 (같으면 먼저 나온 용어의 하위 분류). 해당 챕터 용어가 없으면 None'''
    subs = [term_subcats[t] for t in found if term_subcats.get(t)]
    if not subs:
        return None
    best = max(subs.count(s) for s in subs)
    return next(s for s in subs if subs.count(s) == best)


def build_press_candidate(row, terms, term_subcats):
    '''보도자료 1건(dict) → 후보 dict (용어가 MIN_TERMS개 미만이거나 해당 챕터 용어가 없으면 None)'''
    paragraphs = press_paragraphs(row['body'])
    found = find_terms('\n'.join(paragraphs), terms)
    subcategory = press_subcategory(found, term_subcats)
    if len(found) < MIN_TERMS or subcategory is None:
        return None
    return {'source_type': 'press', 'source_key': f'{row["source"]}:{row["source_key"]}', 'title': row['title'],
            'publisher': row['publisher'], 'published_at': iso(row['published_at']), 'url': row['url'],
            'subcategory': subcategory, 'terms': found, 'term_count': len(found), 'paragraphs': paragraphs}


def iter_press(conn, since):
    '''대상 보도자료를 최신순으로 1건씩 dict로 반환'''
    sql = '''SELECT source, source_key, title, published_at, publisher, url, body FROM raw_press_releases
             WHERE source = ANY(%(sources)s) AND body IS NOT NULL AND body <> '' AND published_at >= %(since)s
             ORDER BY published_at DESC, source, source_key'''
    keys = ['source', 'source_key', 'title', 'published_at', 'publisher', 'url', 'body']
    with conn.cursor(name='challenge_press') as cur:
        cur.itersize = 200
        cur.execute(sql, {'sources': list(PRESS_SOURCES), 'since': since})
        for r in cur:
            yield dict(zip(keys, r))


def export_press(conn, chapter, since=None, limit=DEFAULT_LIMIT, subcategory=None, log=print):
    '''보도자료 후보 저장 → (저장 경로 또는 None, 후보 수). 보도자료가 없으면 파일을 만들지 않음'''
    since = since or default_since()
    total = conn.execute("SELECT count(*) FROM raw_press_releases WHERE source = ANY(%s) AND body IS NOT NULL AND body <> ''",
                         (list(PRESS_SOURCES),)).fetchone()[0]
    if not total:
        log('보도자료 0건: raw_press_releases 탑재 후 다시 실행 (후보 파일을 만들지 않음)')
        return None, 0
    terms, term_subcats = load_terms(chapter), load_term_subcategories(chapter)
    cands = []
    for row in iter_press(conn, since):
        cand = build_press_candidate(row, terms, term_subcats)
        if cand and (subcategory is None or cand['subcategory'] == subcategory):
            cands.append(cand)
            if len(cands) >= limit:
                break
    return write_candidates(f'{chapter}_press', cands), len(cands)


def positive_int(value):
    '''argparse 형식: 1 이상의 정수 (0·음수는 개수 제한이 풀리므로 거부)'''
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('1 이상의 정수가 필요함')
    return number


def main(argv=None):
    from load_raw import connect, log
    parser = argparse.ArgumentParser(description='도전 자료 세트 자료 후보 선정')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('export')
    p.add_argument('--chapter', type=int, choices=CHAPTERS, required=True)
    p.add_argument('--kind', choices=sorted(KIND_REPORTS), required=True)
    p.add_argument('--since', type=date.fromisoformat, help='이 날짜(YYYY-MM-DD) 이후 접수 공시만')
    p.add_argument('--limit', type=positive_int, default=DEFAULT_LIMIT, help='저장할 후보 수')
    p.add_argument('--risk-type', nargs='*', dest='risk_types', help='mart_disclosure_labels.risk_type 필터 (예: 자금조달)')
    r = sub.add_parser('export-ranked')
    r.add_argument('--kind', choices=sorted(SUBCATEGORY_REPORTS), required=True,
                   help='capital 자본 변동 / finance 재무·실적 / governance 주주·지배구조 / notice 공시 제도')
    r.add_argument('--since', type=date.fromisoformat, help='이 날짜(YYYY-MM-DD) 이후 접수 공시만')
    r.add_argument('--limit', type=positive_int, default=DEFAULT_LIMIT, help='저장할 후보 수')
    s = sub.add_parser('export-press')
    s.add_argument('--chapter', type=int, choices=PRESS_CHAPTERS, required=True)
    s.add_argument('--subcategory', help='하위 분류 한정 (예: 금리·통화정책)')
    s.add_argument('--since', type=date.fromisoformat, help='이 날짜(YYYY-MM-DD) 이후 보도자료만')
    s.add_argument('--limit', type=positive_int, default=DEFAULT_LIMIT, help='저장할 후보 수')
    args = parser.parse_args(argv)
    with connect() as conn:
        if args.command == 'export':
            path, count = export(conn, args.chapter, args.kind, args.since, args.limit, args.risk_types, log)
        elif args.command == 'export-ranked':
            path, count = export_ranked(conn, args.kind, args.since, args.limit, log)
        else:
            path, count = export_press(conn, args.chapter, args.since, args.limit, args.subcategory, log)
    if path:
        log(f'저장: {path.relative_to(ROOT).as_posix()} (후보 {count}건)')


if __name__ == '__main__':
    main()
