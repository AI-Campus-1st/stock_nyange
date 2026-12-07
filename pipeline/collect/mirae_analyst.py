'''미래에셋증권 리서치 리포트 게시판 목록 수집 (애널리스트 의견, 심화 F-54)

- 게시판: `https://securities.miraeasset.com/bbs/board/message/list.do?categoryId=1521` (로그인 불필요, EUC-KR)
- 목록의 작성일·게시글 번호·제목(부제목 앞 첫 줄)만 저장하고 PDF는 받지 않음 (`docs/data_spec.md` 3-6)
- 수집 범위
  - 첫 실행: 최근 1개월(31일)에 닿을 때까지 목록을 거슬러 올라감. 끝까지 받으면 `backfill_done.json` 기록
    - 표시 기간(6개월)은 이후 매일 새 글이 쌓이며 채워짐
  - 이후 실행: 새 글만. 이미 받은 글만 있는 쪽을 만나면 멈춤
  - 첫 실행이 중간에 끊기면 다음 실행에서 1개월에 닿을 때까지 다시 이어 감 (이미 받은 글은 건너뜀)
- 쪽 이동: 각 쪽의 쪽 번호 링크(다음 10쪽 링크 포함)를 따라감
  - 게시판이 10쪽마다 위치 표시값(`startId`)을 바꾸므로 `curPage`만 바꾸면 11쪽부터 같은 쪽이 반복됨
- 요청 간격 1초, 하루 1회 실행 (`run_all.py` daily)
- 제목 해석(`parse_opinion`)과 의견 매핑은 적재(`load_raw.py analyst`) 때 사용. 매핑이 바뀌면 다시 적재만 하면 됨
- 결과: `data/raw/mirae/report_list.jsonl` (git 미포함). 게시글 1건당 1줄
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/mirae_analyst.py`
'''
import html
import json
import re
import time
from datetime import date, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
BASE_URL = 'https://securities.miraeasset.com/bbs/board/message/'
CATEGORY_ID = '1521'  # 리서치 리포트 전체
BROKER = '미래에셋증권'
OUT_DIR = ROOT / 'data' / 'raw' / 'mirae'
LIST_PATH = OUT_DIR / 'report_list.jsonl'
DONE_PATH = OUT_DIR / 'backfill_done.json'
INTERVAL = 1.0  # 요청 간격(초)
BACKFILL_DAYS = 31  # shortcut: 첫 수집은 최근 1개월만, 6개월치가 바로 필요해지면 186으로 늘리고 backfill_done.json 삭제 후 재실행
MAX_PAGES = 400  # 한 번 실행의 최대 쪽 수 (10건씩, 1년치 약 2,600건)

# 목록 행: 작성일 칸 다음 제목 칸의 view('게시글 번호', '순번')와 링크 글자. 제목은 굵게(<b>) 표시되지 않은 글도 있음
ROW_PATTERN = re.compile(
    r'<td\s*>\s*(?P<date>\d{4}-\d{2}-\d{2})\s*</td>\s*<td class="left">\s*<div class="subject">'
    r"<a href=\"javascript:view\('(?P<post_id>\d+)'[^>]*>(?P<title>.*?)</a>",
    re.S,
)
# 쪽 번호 링크: href="list.do?...&curPage=N&..." (&amp; 그대로)
PAGE_LINK_PATTERN = r'href="(list\.do\?categoryId={category}&[^"]*?curPage={page}&[^"]*)"'
HEAD_PATTERN = re.compile(r'^(\[[^\]]*\]\s*)+')  # 제목 앞 머리말: [화장품], [2027년 전망] 등
# 종목: 종목명 (6자리 코드/의견[/신규]). 해외 종목(CRDO US, 00981 HK)은 코드에 공백이 있어 걸리지 않음
STOCK_PATTERN = re.compile(r'\((?P<code>[0-9A-Z]{6})/(?P<opinion>[^/)]+)(?:/[^)]*)?\)')
# 업종: 업종명 (의견/유지 또는 신규). 업종명에 '/'가 들어갈 수 있음 (자동차/모빌리티)
SECTOR_PATTERN = re.compile(r'^(?P<sector>[^()]+?)\s*\((?P<opinion>[^/()]+)/[^()]*\)\s*$')

# 원문 표현 → 표시 단계 (docs/data_spec.md 3-6 의견 매핑). 비교는 소문자로
STOCK_OPINIONS = {
    **dict.fromkeys(['buy', '매수', 'strong buy', 'trading buy', 'outperform'], '바이'),
    **dict.fromkeys(['hold', '보유', '중립', 'marketperform'], '홀드'),
    **dict.fromkeys(['sell', '매도', 'underperform', 'reduce'], '셀'),
}
SECTOR_OPINIONS = {
    **dict.fromkeys(['overweight', '비중확대', 'positive'], '비중확대'),
    **dict.fromkeys(['neutral', '중립'], '중립'),
    **dict.fromkeys(['underweight', '비중축소', 'negative'], '비중축소'),
}


def log(message):
    print(f'[{time.strftime("%H:%M:%S")}] {message}', flush=True)


def parse_rows(page_html):
    '''목록 한 쪽에서 작성일·게시글 번호·제목 추출'''
    rows = []
    for m in ROW_PATTERN.finditer(page_html):
        first_line = re.split(r'<br\s*/?>', m.group('title'))[0]  # 부제목(<br/> 뒤) 제외
        title = html.unescape(re.sub(r'<[^>]+>', '', first_line)).strip()
        rows.append({'post_id': m.group('post_id'), 'date': m.group('date'), 'title': title})
    return rows


def parse_opinion(title):
    '''제목에서 대상과 의견을 꺼내 표시 단계로 매핑. 의견이 없거나 매핑에 없으면(Not Rated 포함) None

    - 종목: {'target_type': 'stock', 'stock_code', 'sector': None, 'opinion_raw', 'opinion'}
    - 업종: {'target_type': 'sector', 'stock_code': None, 'sector', 'opinion_raw', 'opinion'}
    '''
    body = HEAD_PATTERN.sub('', title).strip()
    stock = STOCK_PATTERN.search(body)
    if stock:
        raw = stock.group('opinion').strip()
        opinion = STOCK_OPINIONS.get(raw.lower())
        if opinion is None:
            return None
        return {'target_type': 'stock', 'stock_code': stock.group('code'), 'sector': None,
                'opinion_raw': raw, 'opinion': opinion}
    sector = SECTOR_PATTERN.match(body)
    if sector:
        raw = sector.group('opinion').strip()
        opinion = SECTOR_OPINIONS.get(raw.lower())
        if opinion is None:
            return None
        return {'target_type': 'sector', 'stock_code': None, 'sector': sector.group('sector').strip(),
                'opinion_raw': raw, 'opinion': opinion}
    return None


def page_link(page_html, page):
    '''목록 HTML에서 page쪽으로 가는 링크(상대 주소). 없으면 None (마지막 쪽)'''
    m = re.search(PAGE_LINK_PATTERN.format(category=CATEGORY_ID, page=page), page_html)
    return html.unescape(m.group(1)) if m else None


def fetch_page(session, link):
    res = session.get(BASE_URL + link, timeout=30)
    res.raise_for_status()
    return res.content.decode('cp949', errors='replace')


def read_known():
    if not LIST_PATH.exists():
        return set()
    with open(LIST_PATH, encoding='utf-8') as f:
        return {json.loads(line)['post_id'] for line in f if line.strip()}


def collect(fetch, known, cutoff, backfill_done, max_pages=MAX_PAGES, interval=INTERVAL):
    '''목록을 1쪽부터 읽어 새 글 목록과 6개월 끝에 닿았는지 여부 반환

    - fetch(link) → 목록 HTML. 1쪽은 기본 주소, 그다음은 이전 쪽에 있는 쪽 번호 링크
    - 멈추는 조건: 빈 쪽이나 다음 쪽 링크 없음(게시판 끝), cutoff보다 오래된 글이 나온 쪽,
      (첫 수집을 마친 뒤) 모두 이미 받은 글인 쪽
    '''
    new_rows, reached, seen = [], False, set()
    link = f'list.do?categoryId={CATEGORY_ID}'
    for page in range(1, max_pages + 1):
        if page > 1:
            time.sleep(interval)
        page_html = fetch(link)
        parsed = parse_rows(page_html)
        if not parsed:
            reached = True  # 게시판 끝
            break
        rows = [r for r in parsed if r['post_id'] not in seen]
        if not rows:
            log(f'{page}쪽이 앞 쪽과 같음. 쪽 이동 실패로 보고 중단')
            break
        seen.update(r['post_id'] for r in rows)
        new_rows += [r for r in rows if r['post_id'] not in known and r['date'] >= cutoff.isoformat()]
        if min(r['date'] for r in rows) < cutoff.isoformat():
            reached = True
            break
        if backfill_done and all(r['post_id'] in known for r in rows):
            break
        link = page_link(page_html, page + 1)
        if link is None:
            reached = True
            break
    return new_rows, reached


def run(today=None):
    '''새 글을 받아 report_list.jsonl에 추가'''
    today = today or date.today()
    cutoff = today - timedelta(days=BACKFILL_DAYS)
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0'
    new_rows, reached = collect(lambda link: fetch_page(session, link), read_known(), cutoff, DONE_PATH.exists())
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(LIST_PATH, 'a', encoding='utf-8') as f:
        for row in reversed(new_rows):  # 오래된 글부터 기록
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    if reached and not DONE_PATH.exists():
        DONE_PATH.write_text(json.dumps({'cutoff': cutoff.isoformat()}), encoding='utf-8')
    log(f'새 글 {len(new_rows)}건 저장 ({LIST_PATH})')


if __name__ == '__main__':
    run()
