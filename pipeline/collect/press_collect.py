'''보도자료 수집: 금융위원회(fsc)·금융감독원(fss) 홈페이지 보도자료 목록·본문·첨부 → raw_press_releases

- 대상 (data_spec 4-1, 4-3 저작권·robots.txt 확인)
  - fsc: https://www.fsc.go.kr/no010101 (게시물 번호가 source_key)
  - fss: https://www.fss.or.kr/fss/bbs/B0000188/list.do?menuNo=200218 (nttId가 source_key)
- 단계: 기간별 목록 → 상세(제목·등록일·담당부서·본문·첨부 목록) → 첨부 내려받기 → 첨부 텍스트 추출 → DB 저장
  - 첨부 파일: data/raw/press/<source>/<연도>/<source_key>/<순번>_<파일명> (git 미포함)
  - 첨부 텍스트: 같은 문서의 여러 형식 중 HWPX > HWP > PDF 하나만 추출 (press_text.py). 표·이미지 파일은 내려받기만 함
  - attachments(JSONB): [{name, url, path, size, ext, text_status, text}]
    text_status: extracted / duplicate(같은 문서의 다른 형식) / skip(문서 아님) / failed / too_large
- 담당 공무원 이름·직급·연락처는 저장하지 않음: 상세 화면의 담당자·연락처 칸은 읽지 않고, 본문·첨부 텍스트에서 연락처 표와 전화번호 줄 제거
- 요청 간격 REQUEST_INTERVAL초, 실패 시 재시도. 이미 저장한 게시물은 건너뜀 (--refresh로 다시 수집)
- 실행 (저장소 루트, .env에 POSTGRES_* 필요)
  - 최근 5년 전체: python pipeline/collect/press_collect.py fsc fss
  - 기간 지정: --start 2026-11-01 --end 2026-12-02, 시험: --max-posts 5
  - 이후 RAG 적재: python pipeline/llm/rag_index.py press
'''
import argparse
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote

import requests
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parent))

from load_raw import ROOT, connect, log  # noqa: E402
from press_text import (EXTRACTORS, choose_documents, extension, html_to_text, safe_filename,  # noqa: E402
                        scrub_contacts)

OUT_DIR = ROOT / 'data' / 'raw' / 'press'
REQUEST_INTERVAL = 1.0
RETRIES = 3
TIMEOUT = 60
MAX_FILE_BYTES = 50 * 1024 * 1024
USER_AGENT = 'Mozilla/5.0 (compatible; StockNyangE-edu-collector/1.0)'


@dataclass
class ListItem:
    key: str
    title: str
    published_at: date


@dataclass
class Detail:
    title: str
    published_at: date
    department: str | None
    body: str
    attachments: list[dict] = field(default_factory=list)   # [{name, url}]


# ---------------------------------------------------------------------------
# 사이트별 주소와 HTML 해석 (사이트 구조가 바뀌면 이 부분만 수정)
# ---------------------------------------------------------------------------

def _between(html_text: str, start: str, end: str) -> str:
    i = html_text.find(start)
    if i < 0:
        return ''
    j = html_text.find(end, i + len(start))
    return html_text[i:j if j > 0 else len(html_text)]


def _date(text: str) -> date:
    return date.fromisoformat(re.search(r'\d{4}-\d{2}-\d{2}', text).group())


class Fsc:
    source, publisher = 'fsc', '금융위원회'
    base = 'https://www.fsc.go.kr'

    def list_url(self, start, end, page):
        return f'{self.base}/no010101?srchBeginDt={start}&srchEndDt={end}&curPage={page}'

    def detail_url(self, key):
        return f'{self.base}/no010101/{key}'

    @staticmethod
    def parse_list(page_html: str) -> list[ListItem]:
        items = []
        for li in re.findall(r'<li>\s*<div class="inner">(.*?)</li>', page_html, flags=re.S):
            m = re.search(r'href="/no010101/(\d+)[^"]*"\s+title="([^"]*)"', li)
            day = re.search(r'<div class="day">\s*(\d{4}-\d{2}-\d{2})', li)
            if m and day:
                items.append(ListItem(m.group(1), html_to_text(m.group(2)), _date(day.group(1))))
        return items

    def parse_detail(self, page_html: str) -> Detail:
        wrap = _between(page_html, '<div class="board-view-wrap">', '<div class="board-view-btn')
        header = _between(wrap, '<div class="header">', '<div class="body">')
        dept = re.search(r'<strong>담당부서</strong>\s*([^<]+)', header)  # 담당자·연락처 칸은 읽지 않음
        body = _between(wrap, '<div class="cont">', '<div class="file')
        files = [{'name': html_to_text(title), 'url': self.base + href.replace('&amp;', '&')}
                 for href, title in re.findall(r'<a href="(/comm/getFile\?[^"]+)"\s+title="([^"]+)"', wrap)]
        return Detail(title=html_to_text(_between(header, '<div class="subject">', '</div>')),
                      published_at=_date(_between(header, '<div class="day">', '</div>')),
                      department=dept.group(1).strip() if dept else None,
                      body=scrub_contacts(html_to_text(body)), attachments=_unique(files))


class Fss:
    source, publisher = 'fss', '금융감독원'
    base = 'https://www.fss.or.kr'

    def list_url(self, start, end, page):
        return f'{self.base}/fss/bbs/B0000188/list.do?menuNo=200218&sdate={start}&edate={end}&pageIndex={page}'

    def detail_url(self, key):
        return f'{self.base}/fss/bbs/B0000188/view.do?nttId={key}&menuNo=200218'

    @staticmethod
    def parse_list(page_html: str) -> list[ListItem]:
        items = []
        for row in re.findall(r'<tr>(.*?)</tr>', _between(page_html, '<tbody', '</tbody>'), flags=re.S):
            m = re.search(r'view\.do\?nttId=(\d+)[^"]*">(.*?)</a>', row, flags=re.S)
            day = re.search(r'<td>\s*(\d{4}-\d{2}-\d{2})\s*</td>', row)
            if m and day:
                items.append(ListItem(m.group(1), html_to_text(m.group(2)), _date(day.group(1))))
        return items

    def parse_detail(self, page_html: str) -> Detail:
        view = _between(page_html, '<div class="krds-bd-view">', '<div class="page-btn-wrap')
        info = dict((html_to_text(k), html_to_text(v)) for k, v in
                    re.findall(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>', _between(view, '<dl class="bd-info">', '</dl>'), flags=re.S))
        files = []
        for href, label in re.findall(r'<a href="(/fss/cmmn/file/fileDown\.do\?[^"]+)" class="btn-attach-download">(.*?)</a>',
                                      view, flags=re.S):
            name = re.sub(r'\(파일크기:[^)]*\)', '', html_to_text(label)).strip()
            files.append({'name': name, 'url': self.base + href.replace('&amp;', '&')})
        body = _between(view, '<div class="n-dbdata">', '</div>')
        return Detail(title=html_to_text(_between(view, '<h3 class="subject">', '</h3>')),
                      published_at=_date(info.get('등록일', '')), department=info.get('담당부서') or None,
                      body=scrub_contacts(html_to_text(body.replace('<br/>', '\n'))), attachments=_unique(files))


SITES = {'fsc': Fsc(), 'fss': Fss()}


def _unique(files: list[dict]) -> list[dict]:
    seen, out = set(), []
    for f in files:
        if f['url'] not in seen:
            seen.add(f['url'])
            out.append(f)
    return out


# ---------------------------------------------------------------------------
# 요청·내려받기
# ---------------------------------------------------------------------------

class Client:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers['User-Agent'] = USER_AGENT
        self.last = 0.0

    def get(self, url: str, stream: bool = False) -> requests.Response:
        for attempt in range(1, RETRIES + 1):
            wait = REQUEST_INTERVAL - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                response = self.session.get(url, timeout=TIMEOUT, stream=stream)
                response.raise_for_status()
                return response
            except requests.RequestException as exc:
                if attempt == RETRIES:
                    raise
                log(f'요청 실패 {attempt}/{RETRIES} ({type(exc).__name__}), {attempt * 5}초 뒤 재시도')
                time.sleep(attempt * 5)

    def page(self, url: str) -> str:
        response = self.get(url)
        response.encoding = response.encoding if response.encoding and response.encoding.lower() != 'iso-8859-1' else 'utf-8'
        return response.text

    def download(self, url: str, path: Path) -> int:
        '''파일 저장 후 크기 반환. MAX_FILE_BYTES를 넘으면 지우고 -1'''
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + '.part')
        size = 0
        with self.get(url, stream=True) as response, open(tmp, 'wb') as f:
            for block in response.iter_content(1 << 16):
                size += len(block)
                if size > MAX_FILE_BYTES:
                    f.close()
                    tmp.unlink(missing_ok=True)
                    return -1
                f.write(block)
        tmp.replace(path)
        return size


def process_attachments(client: Client, site, key: str, published_at: date, files: list[dict]) -> list[dict]:
    plan = choose_documents([f['name'] for f in files])
    folder = OUT_DIR / site.source / str(published_at.year) / key
    out = []
    for n, f in enumerate(files, start=1):
        path = folder / f'{n}_{safe_filename(unquote(f["name"]))}'
        entry = {'name': f['name'], 'url': f['url'], 'path': path.relative_to(ROOT).as_posix(), 'ext': extension(f['name']),
                 'size': None, 'text_status': plan[f['name']], 'text': None}
        try:
            size = path.stat().st_size if path.exists() else client.download(f['url'], path)
        except requests.RequestException as exc:
            entry.update(text_status='failed', error=type(exc).__name__)
            out.append(entry)
            continue
        if size < 0:
            entry.update(text_status='too_large', path=None)
        else:
            entry['size'] = size
            if entry['text_status'] == 'extract':
                try:
                    entry['text'] = scrub_contacts(EXTRACTORS[entry['ext']](path.read_bytes()))
                    entry['text_status'] = 'extracted' if entry['text'] else 'failed'
                except Exception as exc:  # 손상·암호화 문서 등: 그 파일만 실패로 기록하고 계속
                    entry.update(text_status='failed', error=type(exc).__name__)
        out.append(entry)
    return out


# ---------------------------------------------------------------------------
# DB
# ---------------------------------------------------------------------------

def saved_keys(conn, source: str) -> set[str]:
    '''본문 또는 첨부 텍스트까지 저장을 마친 게시물 (첨부 실패가 있으면 다시 시도하도록 제외)'''
    rows = conn.execute(
        '''SELECT source_key FROM raw_press_releases
           WHERE source = %s AND NOT EXISTS (
               SELECT 1 FROM jsonb_array_elements(COALESCE(attachments, '[]'::jsonb)) a
               WHERE a->>'text_status' = 'failed')''', (source,)).fetchall()
    return {r[0] for r in rows}


def save(conn, site, key: str, url: str, detail: Detail, attachments: list[dict]) -> None:
    publisher = f'{site.publisher} {detail.department}' if detail.department else site.publisher
    conn.execute(
        '''INSERT INTO raw_press_releases (source, source_key, title, published_at, publisher, body, url, attachments, collected_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
           ON CONFLICT (source, source_key) DO UPDATE SET title = EXCLUDED.title, published_at = EXCLUDED.published_at,
               publisher = EXCLUDED.publisher, body = EXCLUDED.body, url = EXCLUDED.url,
               attachments = EXCLUDED.attachments, collected_at = now()''',
        (site.source, key, detail.title, detail.published_at, publisher, detail.body or None, url, Jsonb(attachments)))


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def collect(conn, client: Client, site, start: date, end: date, refresh: bool, max_posts: int | None) -> None:
    done = set() if refresh else saved_keys(conn, site.source)
    saved = skipped = failed = 0
    page = 1
    while True:
        items = site.parse_list(client.page(site.list_url(start, end, page)))
        if not items:
            break
        for item in items:
            if max_posts is not None and saved >= max_posts:
                log(f'{site.source}: 시험 수집 {max_posts}건 완료')
                return
            if item.key in done:
                skipped += 1
                continue
            url = site.detail_url(item.key)
            try:
                detail = site.parse_detail(client.page(url))
                attachments = process_attachments(client, site, item.key, detail.published_at, detail.attachments)
            except (requests.RequestException, AttributeError, ValueError) as exc:
                failed += 1
                log(f'{site.source} {item.key}: 상세 실패 ({type(exc).__name__}), 다음 실행 때 다시 시도')
                continue
            save(conn, site, item.key, url, detail, attachments)
            conn.commit()
            done.add(item.key)
            saved += 1
        log(f'{site.source}: {page}쪽 처리 (저장 {saved}, 건너뜀 {skipped}, 실패 {failed})')
        page += 1
    log(f'{site.source}: 완료 (저장 {saved}, 건너뜀 {skipped}, 실패 {failed})')


def main():
    parser = argparse.ArgumentParser(description='금융위원회·금융감독원 보도자료 수집')
    parser.add_argument('sources', nargs='+', choices=sorted(SITES))
    parser.add_argument('--start', type=date.fromisoformat, default=date.today() - timedelta(days=5 * 365))
    parser.add_argument('--end', type=date.fromisoformat, default=date.today())
    parser.add_argument('--refresh', action='store_true', help='이미 저장한 게시물도 다시 수집')
    parser.add_argument('--max-posts', type=int, help='출처별 최대 저장 건수 (시험 실행)')
    args = parser.parse_args()
    client = Client()
    with connect() as conn:
        for source in args.sources:
            collect(conn, client, SITES[source], args.start, args.end, args.refresh, args.max_posts)


if __name__ == '__main__':
    main()
