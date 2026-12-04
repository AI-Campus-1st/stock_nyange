'''보도자료 크롤링: 금융위원회·정책브리핑·금융감독원 소비자경보·한국거래소 → raw_press_releases

- 대상 (data_spec 1-2, 4-1~4-5. API로 받는 자료(금감원 보도자료 등)는 별도 수집 담당)
  | source | 출처 | source_key | 본문 |
  | fsc | 금융위원회 홈페이지 보도자료 (www.fsc.go.kr/no010101) | 게시물 번호 | 상세 HTML + 첨부 |
  | korea_kr | 정책브리핑 보도자료 (재정경제부 A00041, 공정거래위원회 C00001) | newsId | 상세에 본문 텍스트가 없어 첨부(PDF·HWPX)에서 추출 |
  | fss_alert | 금융감독원 소비자경보 (B0000175) | nttId | 상세 HTML + 첨부. 전체를 받고, 주식·투자상품 관련 선별은 분류 단계(tech_spec 6-2) |
  | krx | 한국거래소 보도자료 (open.krx.co.kr) | noti_no | 일회용 코드(OTP)를 받은 뒤 목록 JSON 조회. 본문(contn)은 대부분 "첨부 참조"라 첨부(HWP·PDF)에서 추출 |
- 한국거래소는 클라우드(해외) IP에서 403으로 막혀 국내 IP(팀원 PC)에서 실행. 법적고지상 사전 동의 없는 복제·배포 금지라
  내부 분석·RAG 검색용으로만 쓰고 서비스 화면에는 짧은 인용과 원문 링크만 표시 (data_spec 4-5)
- 단계: 기간별 목록 → 상세(제목·등록일·담당부서·본문·첨부 목록) → 첨부 내려받기 → 첨부 텍스트 추출 → DB 저장
  - 첨부 파일: data/raw/press/<source>/<연도>/<source_key>/<순번>_<파일명> (git 미포함)
  - 첨부 텍스트: 같은 문서의 여러 형식 중 HWPX > HWP > PDF 하나만 추출 (press_text.py). 표·이미지 파일은 내려받기만 함
    - 추출 함수는 파일 앞부분(매직 바이트)으로 고름 (이름은 .hwpx인데 내용은 HWP인 첨부가 있음)
    - 고른 형식에서 텍스트를 얻지 못하면(missing·failed·unreadable·empty·too_large) 같은 문서의 다른 형식을 같은 순서로 시도
    - 첨부에서 텍스트를 하나도 얻지 못한 정책브리핑 게시물은 상세 페이지 본문을 body에 저장
  - attachments(JSONB): [{name, url, path, size, ext, text_status, text}]
    text_status: extracted / duplicate(같은 문서의 다른 형식) / skip(문서 아님) / too_large
                 / failed(내려받기 실패. error에 오류 이름)
                 / unreadable(받은 파일의 추출 오류: 손상·DRM·배포용 문서 등. error에 오류 이름)
                 / missing(서버에 파일이 없어 HTML 오류 페이지가 옴. 파일은 지우고 path 없음)
                 / empty(추출은 됐지만 텍스트 없음, 스캔 이미지 PDF 등)
                 / replaced(failed·unreadable였지만 같은 문서의 다른 형식에서 텍스트를 얻음. error는 남김)
    다시 시도하는 상태는 failed만 (unreadable·missing·empty는 다시 받아도 결과가 같고, replaced는 이미 텍스트가 있음)
- 담당 공무원 이름·직급·연락처는 저장하지 않음: 상세 화면의 담당자·연락처 칸은 읽지 않고, 본문·첨부 텍스트에서 연락처 표와 전화번호 줄 제거
- 요청 간격 REQUEST_INTERVAL초(출처별 request_interval로 늘림), 실패 시 재시도. 이미 저장한 게시물은 건너뜀 (--refresh로 다시 수집)
- 접속 제한(403, 차단 안내 화면으로 이동)이 감지되면 그 출처의 수집을 즉시 멈춤 (차단 중 요청을 계속 보내지 않게)
- 실행 (저장소 루트, .env에 POSTGRES_* 필요)
  - 최근 5년 전체: python pipeline/collect/press_collect.py fsc korea_kr fss_alert (krx는 국내 IP에서)
  - 기간 지정: --start 2026-11-01 --end 2026-12-02, 시험: --max-posts 5
  - 지정한 게시물만: --keys-file krx_missing_keys.txt (한 줄에 게시물 키 하나. 다른 PC에서 못 받은 것만 나눠 받을 때)
  - 이후 RAG 적재: python pipeline/llm/rag_index.py press
'''
import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote, unquote_plus

import psycopg
import requests
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parent))

from load_raw import ROOT, connect, log  # noqa: E402
from press_text import (DOC_PRIORITY, EXTRACTORS, choose_documents, clean_text, detect_format, extension,  # noqa: E402
                        html_to_text, is_html, safe_filename, scrub_contacts, stem)

OUT_DIR = ROOT / 'data' / 'raw' / 'press'
REQUEST_INTERVAL = 1.0
RETRIES = 3
TIMEOUT = 60
MAX_FILE_BYTES = 50 * 1024 * 1024
USER_AGENT = 'Mozilla/5.0 (compatible; StockNyangE-edu-collector/1.0)'
DATE_PATTERN = r'(\d{4})[-./]?(\d{2})[-./]?(\d{2})'  # 구분자 없음, -, ., / (한국거래소 creat_ddtm은 2026/12/02)
# 소비자경보 중 주식·투자상품 관련 후보를 세는 제목 단어 (최종 선별은 분류 단계의 LLM)
ALERT_KEYWORDS = ('레버리지', '인버스', 'ETF', 'ETN', '신탁', '공모주', '청약', '금현물', '금 투자', '주식', '증권', '상장')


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
    page_body: str = ''   # 첨부에서 텍스트를 하나도 얻지 못하면 body 대신 저장할 상세 페이지 본문 (정책브리핑)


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
    '''2026-12-02, 2026.12.02, 2026/12/02(한국거래소), 20261202 형식의 날짜'''
    m = re.search(DATE_PATTERN, text)
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


class ListSite:
    '''목록 쪽 → 상세 쪽 구조의 게시판 공통 반복 (list_url, detail_url, parse_list, parse_detail을 구현)'''
    source = publisher = base = ''

    def posts(self, client, start: date, end: date):
        '''(게시물 키, 상세 주소, 상세를 받는 함수)를 목록 쪽 순서대로'''
        page = 1
        while True:
            items = self.parse_list(client.page(self.list_url(start, end, page)))
            if not items:
                return
            for item in items:
                url = self.detail_url(item.key)
                yield item.key, url, (lambda u=url: self.parse_detail(client.page(u)))
            log(f'{self.source}: 목록 {page}쪽')
            page += 1


class Fsc(ListSite):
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


class FssAlert(ListSite):
    '''금융감독원 소비자경보 게시판 (보도자료 게시판과 같은 화면 구조)'''
    source, publisher = 'fss_alert', '금융감독원'
    base = 'https://www.fss.or.kr'
    board, menu = 'B0000175', '200204'

    def list_url(self, start, end, page):
        return f'{self.base}/fss/bbs/{self.board}/list.do?menuNo={self.menu}&sdate={start}&edate={end}&pageIndex={page}'

    def detail_url(self, key):
        return f'{self.base}/fss/bbs/{self.board}/view.do?nttId={key}&menuNo={self.menu}'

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
        files = []  # 담당팀·문의(전화번호) 칸은 읽지 않음
        for href, label in re.findall(r'<a href="(/fss/cmmn/file/fileDown\.do\?[^"]+)" class="btn-attach-download">(.*?)</a>',
                                      view, flags=re.S):
            name = re.sub(r'\(파일크기:[^)]*\)', '', html_to_text(label)).strip()
            files.append({'name': name, 'url': self.base + href.replace('&amp;', '&')})
        body = _between(view, '<div class="n-dbdata">', '<div class="page-btn-wrap')
        return Detail(title=html_to_text(_between(view, '<h3 class="subject">', '</h3>')),
                      published_at=_date(info.get('등록일', '')), department=info.get('담당부서') or None,
                      body=scrub_contacts(html_to_text(body.replace('<br/>', '\n'))), attachments=_unique(files))


class KoreaKr(ListSite):
    '''정책브리핑 보도자료. 상세 본문은 대부분 문서 뷰어(iframe)라 텍스트가 없어 첨부에서 추출

    - 첨부가 없는 게시물은 상세 페이지 본문(view_cont)을 저장. 끝의 전재 안내 문구(remark)는 제외
    - 첨부가 있어도 텍스트를 하나도 얻지 못하면(파일 없음·스캔 이미지 등) 상세 페이지 본문을 저장 (_collect)
    '''
    source, publisher = 'korea_kr', ''   # 발행 기관은 게시물마다 부처명
    needs_attachments = True              # 본문이 없어 첨부가 없으면 다시 수집
    body_fallback = True                  # 첨부가 없어도 본문이 있으면 수집 완료로 봄
    base = 'https://www.korea.kr'
    ministries = 'A00041,C00001'         # 재정경제부, 공정거래위원회 (data_spec 4-2)

    def list_url(self, start, end, page):
        return (f'{self.base}/briefing/pressReleaseList.do?repCode={self.ministries}'
                f'&startDate={start}&endDate={end}&pageIndex={page}')

    def detail_url(self, key):
        return f'{self.base}/briefing/pressReleaseView.do?newsId={key}'

    @staticmethod
    def parse_list(page_html: str) -> list[ListItem]:
        items = []  # 목록의 요약문(lead)에는 담당자 이름·전화번호가 있어 읽지 않음
        for a in re.findall(r'<a href="/briefing/pressReleaseView\.do\?newsId=\d+.*?</a>', _between(page_html, '<div class="list_type">', '</ul>'),
                            flags=re.S):
            key = re.search(r'newsId=(\d+)', a).group(1)
            title = re.search(r'<strong>(.*?)</strong>', a, flags=re.S)
            day = re.search(r'<span class="source">\s*<span>([^<]+)</span>', a)
            if title and day:
                items.append(ListItem(key, html_to_text(title.group(1)), _date(day.group(1))))
        return items

    def parse_detail(self, page_html: str) -> Detail:
        head = _between(page_html, '<div class="article_head">', '<div class="article_body">')
        spans = re.findall(r'<span>(.*?)</span>', _between(head, '<div class="info">', '</div>'), flags=re.S)
        ministry = html_to_text(re.sub(r'<i class="tooltip">.*?</i>', '', spans[1])) if len(spans) > 1 else None
        files = []
        for href, label in re.findall(r'<span><a href="(/common/download\.do\?[^"]+)">(.*?)</a></span>',
                                      _between(head, '<div class="filedown">', '</dl>'), flags=re.S):
            files.append({'name': html_to_text(label), 'url': self.base + href.replace('&amp;', '&')})
        page_body = self.page_body(page_html)
        return Detail(title=html_to_text(_between(page_html, '<div class="view_title">', '</div>')),
                      published_at=_date(spans[0] if spans else ''), department=ministry or None,
                      body='' if files else page_body, attachments=_unique(files), page_body=page_body)

    @staticmethod
    def page_body(page_html: str) -> str:
        '''상세 페이지 본문 텍스트. 전재 안내 문구(<p class="remark">)와 담당자 연락처 제거'''
        content = _between(page_html, '<div class="view_cont">', '<div class="article_footer">')
        content = re.sub(r'<p class="remark">.*?</p>', '', content, flags=re.S)
        return scrub_contacts(html_to_text(content))


def _find_records(node, key: str) -> list[dict]:
    '''JSON 안에서 key 항목이 있는 객체를 모두 찾음 (응답을 감싸는 키 이름에 의존하지 않음)'''
    if isinstance(node, dict):
        if key in node:
            return [node]
        return [r for v in node.values() for r in _find_records(v, key)]
    if isinstance(node, list):
        return [r for v in node for r in _find_records(v, key)]
    return []


class SiteBlocked(Exception):
    '''사이트가 접속을 막음 (403 또는 차단 안내 화면). 재시도하지 않고 그 출처의 수집을 멈춤'''


class KrxListError(Exception):
    '''거래소 목록 응답이 JSON이 아님 (빈 응답 등)'''


class Krx:
    '''한국거래소 보도자료 (data_spec 4-5): 일회용 코드 발급 → 목록 JSON POST

    - 첨부 내려받기 (2026-12-03 브라우저 개발자 도구로 확인)
      1. GET GenerateOTP.jspx?name=fileDown&filetype=att&url=OPN/05/05000000/opn05000000t1_03&seq=<noti_no>&file_seq=<n>
         (+ 브라우저가 함께 보내는 sch_tp, sch_word, fromdate, todate, pagePath, curPage, pageSize)
      2. POST https://file.krx.co.kr/download.jspx (폼 데이터 code=<1의 응답>, tabCode, tabNumber, 출처 머리글 Referer)
      - 브라우저 요청과 같게 맞춤 (code만 보내면 파일 대신 이름 없는 응답이 옴, 2026-12-03 PC 시험)
      - 파일 이름은 응답 머리글 Content-Disposition (URL 인코딩). file_seq 1은 HWP, 2는 PDF
      - 상세 응답(block1)의 첨부 목록도 file_seq 1, 2, ... 순번. 같은 보도자료가 HWP·PDF로 올라오므로 1·2번만 요청
        (상세 조회용 일회용 코드 요청 형식은 확인 전이라 사용하지 않음)
    - 2026-12-03 전체 수집 중 거래소가 비정상 트래픽으로 접속을 일시 제한함 → 다음과 같이 요청을 줄임
      - 요청 간격 request_interval(4초), 첨부는 최대 2개, 차단이 감지되면 즉시 멈춤
      - 예전 번호 체계(10자리 YYYYMMDDnn, 대략 2025년 중반 이전) 게시물은 첨부 요청이 빈 응답이라 받는 방법을 확인할 때까지
        첨부를 요청하지 않음 (목록 정보만 저장)
      - 하루에 나눠 받기 권장: --max-posts 300
    - 원문 재게시 금지: 내부 분석·RAG 검색용으로만 사용
    '''
    source, publisher = 'krx', '한국거래소'
    base = 'https://open.krx.co.kr'
    download_url = 'https://file.krx.co.kr/download.jspx'
    list_bld = 'OPN/05/05000000/opn05000000t1_01'
    file_bld = 'OPN/05/05000000/opn05000000t1_03'
    page_size = 50
    max_files = 2              # HWP·PDF (3번째 순번 확인 요청은 하지 않음)
    request_interval = 4.0     # 접속 제한을 받은 뒤 늘린 요청 간격 (초)
    view_url = base + '/contents/OPN/05/05000000/OPN05000000.jsp'
    page_path = '/contents/OPN/05/05000000/OPN05000000T1.jsp'
    tab_code = 'fe3647848b826aa1ddee224c4b5526f4'   # 보도자료 "한국거래소" 탭 (페이지 주소의 # 뒤 값)
    needs_attachments = True                         # 본문이 "첨부 참조"라 첨부가 없으면 다시 수집

    def __init__(self):
        self.range = (date.today() - timedelta(days=5 * 365), date.today())
        self.visited = False

    @staticmethod
    def file_otp_params(key: str, file_seq: int, start: date, end: date) -> dict:
        '''브라우저 요청과 같은 항목·순서'''
        return {'name': 'fileDown', 'filetype': 'att', 'url': Krx.file_bld, 'sch_tp': 'title', 'sch_word': '',
                'fromdate': f'{start:%Y%m%d}', 'todate': f'{end:%Y%m%d}', 'pagePath': Krx.page_path,
                'curPage': 1, 'pageSize': 6, 'seq': key, 'file_seq': file_seq}

    @staticmethod
    def filename_from(content_disposition: str | None) -> str | None:
        '''Content-Disposition의 파일 이름 (filename*=UTF-8\'\'... 우선, 없으면 filename=...의 URL 인코딩 해제)'''
        if not content_disposition:
            return None
        m = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", content_disposition, flags=re.I)
        if m:
            return unquote(m.group(1).strip().strip('"')) or None
        m = re.search(r'filename\s*=\s*"?([^";]+)"?', content_disposition, flags=re.I)
        return unquote_plus(m.group(1).strip()) if m else None

    @staticmethod
    def is_old_key(key: str) -> bool:
        '''예전 번호 체계 (10자리 YYYYMMDDnn, 예: 2025061803). 새 체계는 9자리 (예: 261216075)'''
        return bool(re.fullmatch(r'20\d{8}', key))

    def fetch_files(self, client, key: str, published_at: date) -> list[dict]:
        '''첨부를 file_seq 순서대로 내려받아 process_attachments가 쓰는 경로에 저장하고 [{name, url}] 반환'''
        files = []
        if self.is_old_key(key):  # 받는 방법 확인 전: 요청하지 않음
            return files
        if not self.visited:  # 화면을 한 번 열어 쿠키를 받아 둠 (브라우저와 같은 상태)
            client.request('GET', self.view_url)
            self.visited = True
        for file_seq in range(1, self.max_files + 1):
            code = self.otp_with(client, self.file_otp_params(key, file_seq, *self.range))
            try:
                # 없는 순번은 오류로 응답할 수 있어 재시도하지 않음 (게시물마다 마지막 순번에서 한 번씩 발생)
                response = client.request('POST', self.download_url, stream=True, retries=1,
                                          data={'code': code, 'tabCode': self.tab_code, 'tabNumber': '0'},
                                          headers={'Referer': self.view_url, 'Origin': self.base})
            except requests.RequestException as exc:  # SiteBlocked는 잡지 않아 수집 전체가 멈춤
                if file_seq == 1:
                    log(f'krx {key}: 첫 첨부 요청 실패 ({exc})')
                break
            with response:
                name = self.filename_from(response.headers.get('Content-Disposition'))
                if not name:
                    if file_seq == 1:  # 첫 파일부터 없으면 요청 형식 문제일 수 있어 응답 정보를 남김
                        head = next(response.iter_content(200), b'')[:200].decode('utf-8', 'replace')
                        log(f'krx {key}: 첫 첨부에 파일 이름 없음 (상태 {response.status_code}, '
                            f'형식 {response.headers.get("Content-Type")}, 본문 앞부분 {head!r})')
                    break  # 파일이 없으면 이름 없이 응답
                path = attachment_path(self, key, published_at, file_seq, name)
                if not path.exists() and save_stream(response, path) < 0:
                    log(f'krx {key}: 첨부 {file_seq} 50MB 초과로 건너뜀')
                    continue
            files.append({'name': name, 'url': f'{self.download_url}?seq={key}&file_seq={file_seq}'})
        return files

    def otp_with(self, client, params: dict) -> str:
        return client.request('GET', f'{self.base}/contents/COM/GenerateOTP.jspx', params=params).text.strip()

    def otp(self, client, bld: str, name: str) -> str:
        return self.otp_with(client, {'bld': bld, 'name': name})

    def fetch(self, client, bld: str, name: str, data: dict, attempts: int = 3) -> dict:
        '''일회용 코드를 새로 받아 조회. JSON이 아닌 응답(빈 응답 등)은 기다렸다가 새 코드로 다시 시도'''
        for attempt in range(1, attempts + 1):
            code = self.otp(client, bld, name)
            response = client.request('POST', f'{self.base}/contents/OPN/99/OPN99000001.jspx', params={'code': code}, data=data)
            try:
                return response.json()
            except ValueError:
                head = response.text[:100]
                if attempt == attempts:
                    raise KrxListError(f'JSON이 아닌 응답 (상태 {response.status_code}, 앞부분 {head!r})') from None
                log(f'krx: JSON이 아닌 응답 {attempt}/{attempts} (상태 {response.status_code}, 앞부분 {head!r}), '
                    f'{attempt * 30}초 뒤 다시 시도')
                time.sleep(attempt * 30)

    @staticmethod
    def parse_records(payload) -> list[tuple[str, Detail]]:
        out = []
        for r in _find_records(payload, 'noti_no'):
            key = str(r.get('noti_no') or '').strip()
            when = str(r.get('creat_ddtm') or r.get('noti_dd') or '')
            if not key or not re.search(DATE_PATTERN, when):
                continue
            body = html_to_text(str(r.get('contn') or ''))
            out.append((key, Detail(title=html_to_text(str(r.get('title') or '')), published_at=_date(when),
                                    department=None, body=scrub_contacts(body))))
        return out

    def posts(self, client, start: date, end: date):
        self.range = (start, end)
        page = 1
        while True:
            try:
                payload = self.fetch(client, self.list_bld, 'list', {
                    'sch_tp': 'title', 'sch_word': '', 'fromdate': f'{start:%Y%m%d}', 'todate': f'{end:%Y%m%d}',
                    'curPage': page, 'pageSize': self.page_size})
            except (KrxListError, requests.RequestException) as exc:
                # 거래소가 잠시 응답을 막은 경우 등: 저장한 게시물은 남아 있어 다시 실행하면 이어서 수집
                log(f'krx: 목록 {page}쪽 받기 실패 ({exc}). 잠시 뒤 같은 명령을 다시 실행하면 이어서 수집')
                return
            records = self.parse_records(payload)
            if not records:
                if page == 1:
                    raw = _find_records(payload, 'noti_no')
                    dates = [str(r.get('creat_ddtm') or r.get('noti_dd')) for r in raw[:3]]
                    log(f'krx: 0건 (응답 게시물 {len(raw)}건, 날짜 값 예시 {dates}, '
                        f'응답 앞부분: {json.dumps(payload, ensure_ascii=False)[:150]})')
                return
            for key, detail in records:
                yield key, f'{self.view_url}#{key}', (lambda k=key, d=detail: self.with_files(client, k, d))
            log(f'krx: 목록 {page}쪽')
            page += 1

    def with_files(self, client, key: str, detail: Detail) -> Detail:
        detail.attachments = self.fetch_files(client, key, detail.published_at)
        return detail


SITES = {'fsc': Fsc(), 'korea_kr': KoreaKr(), 'fss_alert': FssAlert(), 'krx': Krx()}


def is_investment_alert(title: str) -> bool:
    '''소비자경보 제목이 주식·투자상품 관련 후보인지 (1차 선별용, 최종 판단은 분류 단계)'''
    return any(k in title for k in ALERT_KEYWORDS)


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
        self.interval = REQUEST_INTERVAL  # collect()가 출처마다 바꿈

    def get(self, url: str, stream: bool = False) -> requests.Response:
        return self.request('GET', url, stream=stream)

    def request(self, method: str, url: str, stream: bool = False, params: dict | None = None,
                data: dict | None = None, retries: int = RETRIES, headers: dict | None = None) -> requests.Response:
        for attempt in range(1, retries + 1):
            wait = self.interval - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                response = self.session.request(method, url, timeout=TIMEOUT, stream=stream, params=params, data=data,
                                                headers=headers)
                if response.status_code == 403 or 'AccessDenied' in response.url:
                    raise SiteBlocked(f'{response.status_code} {response.url}')
                response.raise_for_status()
                return response
            except requests.RequestException as exc:
                if attempt == retries:
                    raise
                log(f'요청 실패 {attempt}/{retries} ({type(exc).__name__}), {attempt * 5}초 뒤 재시도')
                time.sleep(attempt * 5)

    def page(self, url: str) -> str:
        response = self.get(url)
        response.encoding = response.encoding if response.encoding and response.encoding.lower() != 'iso-8859-1' else 'utf-8'
        return response.text

    def download(self, url: str, path: Path) -> int:
        '''파일 저장 후 크기 반환. MAX_FILE_BYTES를 넘으면 지우고 -1'''
        with self.get(url, stream=True) as response:
            return save_stream(response, path)


def save_stream(response, path: Path) -> int:
    '''응답 본문을 파일로 저장 후 크기 반환. MAX_FILE_BYTES를 넘으면 지우고 -1'''
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.part')
    size = 0
    with open(tmp, 'wb') as f:
        for block in response.iter_content(1 << 16):
            size += len(block)
            if size > MAX_FILE_BYTES:
                f.close()
                tmp.unlink(missing_ok=True)
                return -1
            f.write(block)
    tmp.replace(path)
    return size


def attachment_path(site, key: str, published_at: date, n: int, name: str) -> Path:
    return OUT_DIR / site.source / str(published_at.year) / key / f'{n}_{safe_filename(unquote(name))}'


def extract_text(entry: dict, path: Path) -> None:
    '''첨부 텍스트 추출 결과를 entry에 기록: extracted / empty(추출됐지만 텍스트 없음, 스캔 이미지 등) / unreadable'''
    try:
        data = path.read_bytes()
        entry['text'] = scrub_contacts(EXTRACTORS[detect_format(data) or entry['ext']](data))
        entry['text_status'] = 'extracted' if entry['text'] else 'empty'
    except Exception as exc:  # 손상·DRM·배포용 문서 등: 다시 받아도 같아 재시도하지 않고 오류 이름만 남김
        entry.update(text_status='unreadable', error=type(exc).__name__)


def process_attachments(client: Client, site, key: str, published_at: date, files: list[dict]) -> list[dict]:
    plan = choose_documents([f['name'] for f in files])
    out, paths = [], []
    for n, f in enumerate(files, start=1):
        path = attachment_path(site, key, published_at, n, f['name'])
        entry = {'name': f['name'], 'url': f['url'], 'path': path.relative_to(ROOT).as_posix(), 'ext': extension(f['name']),
                 'size': None, 'text_status': plan[f['name']], 'text': None}
        out.append(entry)
        paths.append(path)
        try:
            size = path.stat().st_size if path.exists() else client.download(f['url'], path)
        except requests.RequestException as exc:
            entry.update(text_status='failed', error=type(exc).__name__)
            continue
        if size < 0:
            entry.update(text_status='too_large', path=None)
            continue
        with path.open('rb') as fh:
            head = fh.read(256)
        if is_html(head):  # 서버에 파일이 없을 때 오는 "첨부파일이 존재하지 않습니다" 페이지: 다시 받아도 같아 재시도하지 않음
            path.unlink()
            entry.update(text_status='missing', path=None)
            continue
        entry['size'] = size
        if entry['text_status'] == 'extract':
            extract_text(entry, path)
    # 추출 대상에서 텍스트를 얻지 못하면 같은 문서의 다른 형식을 HWPX > HWP > PDF 순으로 시도
    for entry in out:
        if plan[entry['name']] != 'extract' or entry['text_status'] == 'extracted':
            continue
        others = sorted((i for i, e in enumerate(out) if e['text_status'] == 'duplicate' and stem(e['name']) == stem(entry['name'])),
                        key=lambda i: DOC_PRIORITY[out[i]['ext']])
        for i in others:
            extract_text(out[i], paths[i])
            if out[i]['text_status'] == 'extracted':
                if entry['text_status'] in ('failed', 'unreadable'):  # 다른 형식으로 대체됨: 재시도하지 않게 바꾸고 error는 남김
                    entry['text_status'] = 'replaced'
                break
    return out


# ---------------------------------------------------------------------------
# DB
# ---------------------------------------------------------------------------

def saved_keys(conn, source: str, needs_attachments: bool = False, body_fallback: bool = False) -> set[str]:
    '''본문 또는 첨부 텍스트까지 저장을 마친 게시물 (첨부 실패가 있으면 다시 시도하도록 제외)

    - 다시 시도하는 첨부 상태는 failed(내려받기 실패)만. unreadable(읽을 수 없는 문서)·missing(서버에 파일 없음)·
      empty(텍스트 없는 문서)는 다시 받아도 같아 제외,
      replaced(다른 형식으로 대체됨)는 이미 텍스트가 있어 제외

    - needs_attachments: 본문을 첨부에서만 얻는 출처(정책브리핑, 한국거래소)는 첨부가 하나도 없는 게시물도 다시 시도
    - body_fallback: 첨부가 없어도 본문을 저장한 게시물은 완료로 봄 (정책브리핑. 한국거래소 본문은 "첨부 참조"라 해당 없음)
    '''
    rows = conn.execute(
        '''SELECT source_key FROM raw_press_releases
           WHERE source = %s AND NOT EXISTS (
               SELECT 1 FROM jsonb_array_elements(COALESCE(attachments, '[]'::jsonb)) a
               WHERE a->>'text_status' = 'failed')
             AND (NOT %s OR jsonb_array_length(COALESCE(attachments, '[]'::jsonb)) > 0
                  OR (%s AND COALESCE(body, '') <> ''))''',
        (source, needs_attachments, body_fallback)).fetchall()
    return {r[0] for r in rows}


def _clean(value):
    '''저장 직전 문자열·JSON 안의 제어 문자 제거 (추출 단계에서 놓친 경우까지 막음)'''
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return value


def save(conn, site, key: str, url: str, detail: Detail, attachments: list[dict]) -> None:
    dept = detail.department
    publisher = dept if dept and dept.startswith(site.publisher) else (f'{site.publisher} {dept}' if dept else site.publisher)
    conn.execute(
        '''INSERT INTO raw_press_releases (source, source_key, title, published_at, publisher, body, url, attachments, collected_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
           ON CONFLICT (source, source_key) DO UPDATE SET title = EXCLUDED.title, published_at = EXCLUDED.published_at,
               publisher = EXCLUDED.publisher, body = EXCLUDED.body, url = EXCLUDED.url,
               attachments = EXCLUDED.attachments, collected_at = now()''',
        (site.source, key, _clean(detail.title), detail.published_at, _clean(publisher) or None, _clean(detail.body) or None, url,
         Jsonb(_clean(attachments))))


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def read_keys(path: Path) -> set[str]:
    '''게시물 키 목록 파일 (한 줄에 하나). PowerShell 저장 기본값인 UTF-16과 BOM 있는 UTF-8도 읽음'''
    data = path.read_bytes()
    text = data.decode('utf-16') if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data.decode('utf-8-sig')
    return {line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith('#')}


def collect(conn, client: Client, site, start: date, end: date, refresh: bool, max_posts: int | None,
            only_keys: set[str] | None = None) -> None:
    client.interval = getattr(site, 'request_interval', REQUEST_INTERVAL)
    try:
        _collect(conn, client, site, start, end, refresh, max_posts, only_keys)
    except SiteBlocked as exc:
        log(f'{site.source}: 사이트가 접속을 제한해 수집을 멈춤 ({exc}). 몇 시간 뒤(또는 다음 날) 다시 실행하면 이어서 수집')


def _collect(conn, client: Client, site, start: date, end: date, refresh: bool, max_posts: int | None,
             only_keys: set[str] | None = None) -> None:
    done = set() if refresh else saved_keys(conn, site.source, getattr(site, 'needs_attachments', False),
                                            getattr(site, 'body_fallback', False))
    if not refresh and only_keys is None and hasattr(site, 'is_old_key'):
        # 첨부를 요청하지 않는 예전 번호 게시물은 저장만 되어 있으면 끝난 것으로 봄 (매번 다시 저장하지 않게)
        done |= {k for k in saved_keys(conn, site.source) if site.is_old_key(k)}
    saved = skipped = failed = 0
    for key, url, get_detail in site.posts(client, start, end):
        if max_posts is not None and saved >= max_posts:
            log(f'{site.source}: 시험 수집 {max_posts}건 완료')
            return
        if only_keys is not None:
            if only_keys <= done:  # 지정한 게시물을 모두 받았으면 남은 목록은 요청하지 않음
                log(f'{site.source}: 지정한 게시물 {len(only_keys)}건 모두 처리')
                break
            if key not in only_keys:
                continue
        if key in done:
            skipped += 1
            continue
        try:
            detail = get_detail()
            attachments = process_attachments(client, site, key, detail.published_at, detail.attachments)
            if not detail.body and not any(a['text_status'] == 'extracted' for a in attachments):
                detail.body = detail.page_body
        except (requests.RequestException, AttributeError, ValueError) as exc:
            failed += 1
            log(f'{site.source} {key}: 상세 실패 ({type(exc).__name__}), 다음 실행 때 다시 시도')
            continue
        try:
            save(conn, site, key, url, detail, attachments)
            conn.commit()
        except psycopg.DataError as exc:  # 저장할 수 없는 값이 있는 게시물 하나 때문에 전체 수집이 멈추지 않게
            conn.rollback()
            failed += 1
            log(f'{site.source} {key}: 저장 실패 ({type(exc).__name__}), 건너뜀')
            continue
        done.add(key)
        saved += 1
        if site.source == 'fss_alert' and is_investment_alert(detail.title):
            log(f'fss_alert {key}: 주식·투자상품 관련 후보 "{detail.title[:40]}"')
        if saved % 50 == 0:
            log(f'{site.source}: 저장 {saved}, 건너뜀 {skipped}, 실패 {failed}')
    log(f'{site.source}: 완료 (저장 {saved}, 건너뜀 {skipped}, 실패 {failed})')


DAILY_SOURCES = ('fsc', 'korea_kr', 'fss_alert')  # 클라우드에서 실행 가능한 출처 (krx는 국내 IP 필요라 local 일정)
LOOKBACK_DAYS = 7  # 늦게 올라오거나 첨부가 뒤늦게 붙는 게시물을 다시 확인하는 기간


def incremental_start(conn, source: str, today: date) -> date:
    '''출처별 마지막 저장 게시일에서 LOOKBACK_DAYS만큼 앞선 날. 저장한 게시물이 없으면 오늘 기준 LOOKBACK_DAYS 전'''
    last = conn.execute('SELECT max(published_at) FROM raw_press_releases WHERE source = %s', (source,)).fetchone()[0]
    return (last or today) - timedelta(days=LOOKBACK_DAYS)


def run(sources=DAILY_SOURCES, end: date | None = None) -> None:
    '''증분 수집 (`run_all.py`의 daily·local 단계)

    - 출처별로 마지막 저장 게시일 직전부터 오늘까지 조회하고, 이미 저장한 게시물은 건너뜀
    - 한 출처가 실패해도 나머지 출처를 계속 수집한 뒤, 실패한 출처가 있으면 예외를 냄
    - 5년치 첫 수집은 명령줄 실행(`--start`)으로 따로 진행
    '''
    end = end or date.today()
    client = Client()
    failed = []
    with connect() as conn:
        for source in sources:
            start = incremental_start(conn, source, end)
            log(f'{source}: 증분 수집 {start}~{end}')
            try:
                collect(conn, client, SITES[source], start, end, refresh=False, max_posts=None)
            except Exception as exc:  # noqa: BLE001 - 출처 하나의 사이트 변경·차단이 다른 출처 수집을 막지 않게
                conn.rollback()
                failed.append(source)
                log(f'{source}: 증분 수집 실패 ({type(exc).__name__}: {exc})')
    if failed:
        raise RuntimeError(f'보도자료 증분 수집 실패: {", ".join(failed)}')


def main():
    parser = argparse.ArgumentParser(description='보도자료 크롤링 (금융위원회, 정책브리핑, 금감원 소비자경보, 한국거래소)')
    parser.add_argument('sources', nargs='+', choices=sorted(SITES))
    parser.add_argument('--start', type=date.fromisoformat, default=date.today() - timedelta(days=5 * 365))
    parser.add_argument('--end', type=date.fromisoformat, default=date.today())
    parser.add_argument('--refresh', action='store_true', help='이미 저장한 게시물도 다시 수집')
    parser.add_argument('--max-posts', type=int, help='출처별 최대 저장 건수 (시험 실행)')
    parser.add_argument('--keys-file', type=Path, help='이 파일에 적힌 게시물 키만 수집 (한 줄에 하나)')
    args = parser.parse_args()
    only_keys = read_keys(args.keys_file) if args.keys_file else None
    if only_keys is not None:
        log(f'지정한 게시물 {len(only_keys)}건만 수집')
    client = Client()
    with connect() as conn:
        for source in args.sources:
            collect(conn, client, SITES[source], args.start, args.end, args.refresh, args.max_posts, only_keys)


if __name__ == '__main__':
    main()
