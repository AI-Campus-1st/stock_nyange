'''금융감독원 보도자료 수집 (보도자료 API + 첨부 PDF 본문 추출)

- API: `https://www.fss.or.kr/fss/kr/openApi/api/bodoInfo.jsp` (`.env`의 `FSS_API_KEY`)
  - 개인 키는 한 번에 최대 1개월만 조회 가능 ("최대 조회기간 초과(개인 : 1개월)") → 월 단위로 나눠 호출
  - 하루 조회 한도 30회. 한도에 닿으면 목록 수집을 멈추고 다음 실행 때 이어서 수집 (5년치 61개월은 3일에 나눠 수집)
  - 한 달치가 한 번에 모두 옴 (페이지 이동 없음)
  - 응답 최상위 키 철자가 `reponse`, 본문 키는 `contentKor` (API 안내의 `contentsKor`와 다름)
- 기간: 최근 5년 (오늘 기준 5년 전 달의 1일부터)
- 1단계 목록: 월마다 1회 호출해 보도자료 목록 저장
  - 끝난 달은 `months_done.jsonl`에 기록해 건너뜀. 이번 달과 지난달은 새 보도자료가 추가되므로 매번 다시 조회
- 2단계 첨부: 첨부 중 PDF를 내려받아 텍스트 추출 (HWP만 있는 보도자료는 API 요약 본문만 사용)
  - `pdf/YYYY/<contentId>.pdf`와 같은 이름의 `.txt`로 저장. 이미 있으면 건너뜀
  - PDF가 없거나 내려받기·추출에 실패한 보도자료는 `attach_status.jsonl`에 기록해 다시 시도하지 않음
- 본문 정리(적재 시 `load_raw.py`에서 사용): PDF 본문이 있으면 PDF 본문, 없으면 API 요약 본문
  - 담당 공무원 이름·연락처는 저장하지 않음 (책임자·담당자 줄 삭제, 전화번호 제거)
- 결과: `data/raw/fss/press/` (git 미포함)
  - `list.jsonl`: 보도자료 1건당 1줄. 같은 contentId가 다시 조회되면 줄이 추가되고, 적재 시 마지막 줄 사용
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/fss_press.py`
  - `--stage list` 또는 `--stage pdf`로 단계 지정, 시험 실행은 `--max-pdf 5`
  - 기간 지정(팀원 분담 수집): `--from 2024-05 --to 2025-08` (지정한 달만 목록 조회)
'''
import argparse
import html
import io
import json
import re
import time
from datetime import date
from pathlib import Path

import requests
from dotenv import dotenv_values
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
ENV = dotenv_values(ROOT / '.env')
URL = 'https://www.fss.or.kr/fss/kr/openApi/api/bodoInfo.jsp'
OUT_DIR = ROOT / 'data' / 'raw' / 'fss' / 'press'
LIST_PATH = OUT_DIR / 'list.jsonl'
DONE_PATH = OUT_DIR / 'months_done.jsonl'
PDF_DIR = OUT_DIR / 'pdf'
STATUS_PATH = OUT_DIR / 'attach_status.jsonl'

YEARS = 5
REFRESH_MONTHS = 2  # 이번 달과 지난달은 매번 다시 조회
INTERVAL = 0.5  # 연속 요청 간격(초)


class DailyLimitReached(Exception):
    '''하루 조회 한도(30회) 도달'''


def log(message):
    print(f'[{time.strftime("%H:%M:%S")}] {message}', flush=True)


def append(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')


def read_jsonl(path):
    if not path.exists():
        return
    with open(path, encoding='utf-8') as f:
        for line in f:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def month_starts(today, years=YEARS):
    '''오늘 기준 years년 전 달부터 이번 달까지 각 달의 1일'''
    year, month = today.year - years, today.month
    while (year, month) <= (today.year, today.month):
        yield date(year, month, 1)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def month_end(first):
    nxt = date(first.year + 1, 1, 1) if first.month == 12 else date(first.year, first.month + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1)


def get(params, retries=3):
    for attempt in range(retries):
        try:
            res = requests.get(URL, params=params, timeout=60)
            res.raise_for_status()
            return res
        except requests.RequestException:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f'요청 실패: {params.get("startDate")} ~ {params.get("endDate")}')


def fetch_month(first):
    '''한 달치 보도자료 목록. 결과 코드가 성공(1)이 아니면 오류'''
    params = {'apiType': 'json', 'startDate': first.isoformat(), 'endDate': month_end(first).isoformat(),
              'authKey': ENV.get('FSS_API_KEY')}
    data = get(params).json().get('reponse') or {}
    if data.get('resultCode') != '1':
        message = data.get('resultMsg') or ''
        if '하루 조회 건수' in message:
            raise DailyLimitReached(message)
        raise RuntimeError(f'{first:%Y-%m}: {message}')
    return data.get('result') or []


def parse_month(text):
    '''`2024-05` → date(2024, 5, 1). None이면 None'''
    return date(int(text[:4]), int(text[5:7]), 1) if text else None


def stage_list(today=None, first=None, last=None):
    '''월별 목록 수집. first·last(각 달의 1일)를 주면 그 범위의 달만 조회 (팀원 분담 수집용)'''
    today = today or date.today()
    all_months = list(month_starts(today))
    refresh = set(all_months[-REFRESH_MONTHS:])
    months = [m for m in all_months if (first is None or m >= first) and (last is None or m <= last)]
    done = {r['month'] for r in read_jsonl(DONE_PATH)}
    saved = {r['contentId']: r for r in read_jsonl(LIST_PATH)}
    added = 0
    for month in months:
        key = f'{month:%Y-%m}'
        if key in done and month not in refresh:
            continue
        try:
            items = fetch_month(month)
        except DailyLimitReached as error:
            log(f'{key}에서 하루 조회 한도 도달로 목록 수집 중단 ({error}). 다음 실행 때 이어서 수집')
            break
        for it in items:
            if saved.get(it['contentId']) != it:  # 새 보도자료이거나 내용이 바뀐 경우만 추가
                append(LIST_PATH, it)
                saved[it['contentId']] = it
                added += 1
        if month not in refresh and key not in done:
            append(DONE_PATH, {'month': key, 'count': len(items)})
        log(f'{key}: {len(items)}건')
        time.sleep(INTERVAL)
    log(f'목록 완료: 전체 {len(saved):,}건, 새로 저장 {added:,}건')
    return saved


def attachments(item):
    '''(파일명, 주소) 목록. 두 항목 모두 `|`로 구분'''
    names = (item.get('atchfileNm') or '').split('|')
    urls = (item.get('atchfileUrl') or '').split('|')
    return [(n.strip(), u.strip()) for n, u in zip(names, urls) if u.strip()]


def pdf_url(item):
    return next((u for n, u in attachments(item) if n.lower().endswith('.pdf')), None)


def pdf_text(content):
    '''PDF 바이트에서 페이지별 텍스트를 이어 붙임'''
    reader = PdfReader(io.BytesIO(content))
    return '\n'.join(page.extract_text() or '' for page in reader.pages)


PHONE = re.compile(r'\(?0\d{1,2}\)?[-.\s]?\d{3,4}[-.\s]\d{4}')
PAREN_PHONE = re.compile(r'\(\s*0\d{1,2}[-.\s]?\d{3,4}[-.\s]\d{4}\s*\)')  # `(02-3145-5392)` 괄호까지 삭제
CONTACT_LINE = re.compile(r'^\s*(책\s*임\s*자|담\s*당\s*자)\b')
# 본문의 `<FSS 스피치>` 같은 꺾쇠 표현은 남기도록 HTML 태그 이름만 대상으로 함
TAG_NAMES = r'(?:br|p|div|dd|dt|dl|li|ul|ol|tr|td|th|table|tbody|thead|h[1-6]|span|strong|b|i|u|em|a|font|img|hr)'
LINE_TAG = re.compile(rf'<\s*(?:br|hr)\b[^>]*>|<\s*/\s*(?:p|div|dd|dt|li|tr|h[1-6])\s*>', re.I)
HTML_TAG = re.compile(rf'<\s*/?\s*{TAG_NAMES}\b[^>]*>', re.I)


def clean_summary(text):
    '''API 요약 본문 정리

    - 서버가 `\\n`, `\\u203B`의 역슬래시를 빼고 보내므로 `nn`, `u203B` 형태로 옴 → 줄바꿈·문자로 복원
    - `&rsquo;`, `&#39;` 같은 HTML 엔티티 변환, 여러 개 겹친 작은따옴표는 하나로
    - 엔티티를 바꾸면 `&lt;p&gt;`가 `<p>` 태그로 드러남 → 줄 끝 태그(`<br>`, `</p>` 등)는 줄바꿈, 나머지 태그는 삭제
    - 담당 부서 전화번호 제거 (PDF 본문과 같은 규칙)
    '''
    text = text or ''
    text = re.sub(r'(?<=n)u([0-9A-Fa-f]{4})', lambda m: chr(int(m.group(1), 16)), text)
    text = re.sub(r'(?<![A-Za-z])(?:nn)+(?![a-z])', '\n', text)
    text = html.unescape(html.unescape(text))
    text = HTML_TAG.sub('', LINE_TAG.sub('\n', text))
    text = re.sub(r"'{2,}", "'", text)
    text = PHONE.sub('', PAREN_PHONE.sub('', text))
    return '\n'.join(line.strip() for line in text.splitlines() if line.strip())


def clean_pdf_text(text):
    '''PDF 본문 정리: NUL 문자 제거(PostgreSQL 텍스트에 저장 불가), 담당 공무원 이름·연락처 줄 삭제, 남은 전화번호 가림, 빈 줄 제거'''
    lines = []
    for line in (text or '').replace('\x00', '').splitlines():
        if CONTACT_LINE.match(line):
            continue
        line = PHONE.sub('', line).strip()
        if line:
            lines.append(line)
    return '\n'.join(lines)


def pdf_path(item):
    return PDF_DIR / item['regDate'][:4] / f'{item["contentId"]}.pdf'


def stage_pdf(items=None, max_pdf=None):
    items = items or {r['contentId']: r for r in read_jsonl(LIST_PATH)}
    status = {r['contentId'] for r in read_jsonl(STATUS_PATH)}
    todo = [it for it in sorted(items.values(), key=lambda r: r['regDate'], reverse=True)  # 최신부터
            if it['contentId'] not in status and not pdf_path(it).with_suffix('.txt').exists()]
    log(f'첨부 PDF 대상 {len(todo):,}건')
    done = 0
    for it in todo[:max_pdf]:
        url, path = pdf_url(it), pdf_path(it)
        if not url:
            append(STATUS_PATH, {'contentId': it['contentId'], 'status': 'no_pdf'})
            continue
        try:
            res = requests.get(url, timeout=120)
            res.raise_for_status()
            if not res.content.startswith(b'%PDF'):
                raise ValueError('PDF 형식이 아님')
            text = pdf_text(res.content)
        except Exception as error:  # noqa: BLE001 - 내려받기·PDF 해석 오류 모두 기록 후 다음 건 진행
            append(STATUS_PATH, {'contentId': it['contentId'], 'status': 'failed', 'error': repr(error)[:200]})
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(res.content)
        path.with_suffix('.txt').write_text(text, encoding='utf-8')
        done += 1
        if done % 200 == 0:
            log(f'첨부 PDF {done:,}/{len(todo):,}건')
        time.sleep(INTERVAL)
    log(f'첨부 PDF 완료: 저장 {done:,}건')


def run(stage='all', max_pdf=None, first=None, last=None):
    if not ENV.get('FSS_API_KEY'):
        raise SystemExit('.env에 FSS_API_KEY가 없음')
    items = stage_list(first=first, last=last) if stage in ('list', 'all') else None
    if stage in ('pdf', 'all'):
        stage_pdf(items, max_pdf)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', choices=('list', 'pdf', 'all'), default='all')
    parser.add_argument('--max-pdf', type=int, default=None, help='시험 실행용 최대 PDF 수')
    parser.add_argument('--from', dest='first', type=parse_month, help='목록 조회 시작 달 (예: 2024-05)')
    parser.add_argument('--to', dest='last', type=parse_month, help='목록 조회 마지막 달 (예: 2025-08)')
    args = parser.parse_args()
    run(args.stage, args.max_pdf, args.first, args.last)
