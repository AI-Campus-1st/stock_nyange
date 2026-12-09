'''공시 원문 ZIP에서 본문 텍스트를 추출해 `raw_disclosures.body`에 저장

- 대상: `doc_status`가 `saved`이고 `body`가 비어 있는(NULL) 공시. 재실행하면 남은 공시만 처리
- 원문 형식: ZIP 안에 문서 파일 1개 이상
  - DART 전용 XML(`<DOCUMENT>`, 주요사항보고서 등)과 HTML(거래소 공시) 두 종류
  - 문자 인코딩 선언과 실제가 다른 문서가 있어 UTF-8로 먼저 읽고, 실패하면 EUC-KR(cp949)로 읽음
- 텍스트 규칙
  - 표: 한 행을 한 줄로, 칸은 ` | `로 연결 (항목과 값의 관계 유지). 칸 안의 줄바꿈은 공백으로 바꿈
  - 표 밖 문단: 문단·제목·줄바꿈 태그마다 줄을 나눔. `<pre>` 안의 줄바꿈은 유지
  - DART 전용 줄바꿈 표기 `&cr;`는 일반 줄바꿈과 같게 처리 (표 칸 안에서는 공백)
  - 제외: 스타일, 스크립트, 문서 머리(문서명·회사명·양식 버전), 그림
  - 줄마다 연속 공백을 하나로 줄이고, 빈 줄은 하나만 남김
- 추출 결과가 빈 문자열이면 `''`로 저장해 다시 처리하지 않음. ZIP을 열 수 없으면 NULL로 두고 실패 건수만 기록
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/disclosure_body.py`
  - 시험 실행: `--limit 100`
'''
import argparse
import re
import sys
import time
import zipfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

from load_raw import connect, log  # noqa: E402

BATCH = 2_000  # DB에 한 번에 저장하는 공시 수

CELL_TAGS = {'td', 'th', 'te', 'tu'}  # te·tu는 DART XML의 표 칸
SKIP_TAGS = {'style', 'script', 'head', 'document-name', 'company-name', 'formula-version',
             'colgroup', 'image', 'img', 'img-caption'}
BLOCK_TAGS = {'p', 'br', 'div', 'title', 'table', 'table-group', 'pgbrk', 'pre', 'li', 'library',
              'correction', 'cover', 'cover-title', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}


class BodyParser(HTMLParser):
    '''태그를 지우고 표는 행 단위 텍스트로 바꾸는 파서

    - 표 안에 표가 들어간 경우를 위해 행을 스택으로 관리. 안쪽 행은 바깥 칸의 텍스트로 합침
    '''

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []      # 완성된 줄
        self.text = []       # 표 밖에서 모으는 현재 줄 조각
        self.rows = []       # 열린 행 스택. 행 = 칸 텍스트 목록
        self.in_cell = []    # 행마다 칸이 열려 있는지
        self.skip = 0        # 제외 태그 깊이
        self.pre = 0         # pre 태그 깊이

    def flush(self):
        '''표 밖 텍스트를 줄로 확정'''
        text = ''.join(self.text)
        self.text = []
        for line in text.split('\n'):
            line = re.sub(r'\s+', ' ', line).strip()
            if line:
                self.lines.append(line)

    def cell_open(self):
        return bool(self.rows) and self.in_cell[-1]

    def add_text(self, text):
        if self.cell_open():
            self.rows[-1][-1].append(text)
        else:
            self.text.append(text)

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == 'tr':
            if not self.rows:
                self.flush()
            self.rows.append([])
            self.in_cell.append(False)
        elif tag in CELL_TAGS and self.rows:
            self.rows[-1].append([])
            self.in_cell[-1] = True
        elif tag in BLOCK_TAGS:
            if tag == 'pre':
                self.pre += 1
            self.add_text(' ' if self.cell_open() else '\n')

    def handle_startendtag(self, tag, attrs):
        # <br/>처럼 닫는 태그가 없는 태그는 여는 태그만 처리
        if tag in SKIP_TAGS:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(self.skip - 1, 0)
            return
        if self.skip:
            return
        if tag in CELL_TAGS and self.rows:
            self.in_cell[-1] = False
        elif tag == 'tr' and self.rows:
            self.close_row()
        elif tag in BLOCK_TAGS:
            if tag == 'pre':
                self.pre = max(self.pre - 1, 0)
            self.add_text(' ' if self.cell_open() else '\n')

    def close_row(self):
        cells = self.rows.pop()
        self.in_cell.pop()
        cells = [re.sub(r'\s+', ' ', ''.join(c)).strip() for c in cells]
        line = ' | '.join(c for c in cells if c)
        if not line:
            return
        if self.cell_open():
            self.rows[-1][-1].append(' ' + line + ' ')
        else:
            self.lines.append(line)

    def handle_data(self, data):
        if self.skip:
            return
        if not self.pre and not self.cell_open():
            data = re.sub(r'\s+', ' ', data)  # 원본 소스의 줄바꿈은 문단 구분이 아님
        self.add_text(data)

    def result(self):
        while self.rows:  # 닫히지 않은 행 처리
            self.close_row()
        self.flush()
        return '\n'.join(self.lines)


def decode(raw):
    '''UTF-8로 먼저 읽고, 실패하면 EUC-KR(cp949). 그래도 깨지는 글자는 대체 문자로'''
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp949', errors='replace')


def html_to_text(markup):
    # `&cr;`는 DART 전용 줄바꿈 표기라 일반 HTML 파서가 글자로 남김. 파싱 전에 줄바꿈으로 바꿈
    markup = re.sub(r'&(?:amp;)?cr;', '\n', markup)
    parser = BodyParser()
    parser.feed(markup)
    parser.close()
    return parser.result()


def extract_zip(path):
    '''원문 ZIP 안의 문서를 순서대로 텍스트로 바꿔 합침'''
    with zipfile.ZipFile(path) as z:
        texts = [html_to_text(decode(z.read(name))) for name in sorted(z.namelist())]
    return '\n\n'.join(t for t in texts if t)


def save(conn, rows):
    '''(rcept_no, body) 목록을 임시 테이블에 COPY 후 한 번에 UPDATE'''
    if not rows:
        return
    with conn.cursor() as cur:
        cur.execute('CREATE TEMP TABLE IF NOT EXISTS tmp_body (rcept_no VARCHAR(14), body TEXT) ON COMMIT DELETE ROWS')
        with cur.copy('COPY tmp_body (rcept_no, body) FROM STDIN') as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute('UPDATE raw_disclosures d SET body = t.body FROM tmp_body t WHERE d.rcept_no = t.rcept_no')
    conn.commit()


def run(limit=None):
    with connect() as conn:
        sql = "SELECT rcept_no, doc_path FROM raw_disclosures WHERE doc_status = 'saved' AND body IS NULL ORDER BY rcept_no DESC"
        targets = conn.execute(sql + (f' LIMIT {int(limit)}' if limit else '')).fetchall()
        log(f'공시 본문 추출 시작: {len(targets):,}건')
        rows, done, empty, failed, start = [], 0, 0, [], time.time()
        for rcept_no, doc_path in targets:
            try:
                body = extract_zip(ROOT / doc_path)
            except (OSError, zipfile.BadZipFile) as error:
                failed.append((rcept_no, repr(error)))
                continue
            empty += not body
            rows.append((rcept_no, body))
            if len(rows) >= BATCH:
                save(conn, rows)
                done += len(rows)
                rows = []
                log(f'공시 본문 {done:,}/{len(targets):,}건 ({time.time() - start:.0f}초)')
        save(conn, rows)
        done += len(rows)
    log(f'공시 본문 추출 완료: 저장 {done:,}건 (빈 본문 {empty:,}건), 실패 {len(failed):,}건 ({time.time() - start:.0f}초)')
    for rcept_no, error in failed[:20]:
        log(f'실패 {rcept_no}: {error}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=None, help='시험 실행용 최대 처리 건수')
    run(parser.parse_args().limit)
