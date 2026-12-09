'''보도자료 본문·첨부 텍스트 추출과 담당자 연락처 제거 (네트워크·DB 없이 계산하는 함수)

- HTML 본문: 문단·줄바꿈 태그마다 줄을 나누고 태그 제거, HTML 문자 참조 변환
- 첨부 문서
  - HWPX: ZIP 안 Contents/section*.xml의 문단(<hp:p>)별 글자(<hp:t>). 표 안 문단은 따로 한 줄 (바깥 문단에 섞지 않음)
  - HWP 5.0: OLE 파일의 BodyText/Section* 스트림(압축 시 zlib)에서 문단 글자 레코드(태그 67)를 UTF-16으로 읽음
  - PDF: pypdf 텍스트 추출 (한글 띄어쓰기가 빠지는 경우가 있어 같은 문서의 HWPX·HWP가 없을 때만 사용)
- 추출 함수는 확장자가 아닌 파일 앞부분(매직 바이트)으로 고름. 알 수 없는 앞부분이면 확장자 기준
- 같은 문서를 여러 형식으로 올린 경우(예: 같은 이름의 .hwpx와 .pdf) HWPX > HWP > PDF 순으로 하나만 사용
- 담당자 연락처: 공무원 이름·직급·전화번호는 저장하지 않음 (data_spec 4-1)
  - "담당 부서"로 시작하는 연락처 표 구간(문장이 아닌 짧은 줄이 이어지는 부분)과 전화번호가 들어간 줄을 제거
'''
import html
import io
import re
import struct
import zipfile
import zlib
from html.parser import HTMLParser
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET

DOC_PRIORITY = {'.hwpx': 0, '.hwp': 1, '.pdf': 2}   # 낮을수록 우선
PHONE = re.compile(r'\(?0\d{1,2}\)?[\s.-]?\d{3,4}[\s.-]\d{4}')
CONTACT_START = re.compile(r'^\s*(담당\s*부서|<?\s*담당\s*부서)')
PDF_PARSING_BUDGET = 3_000_000  # pypdf 내용 스트림 하나의 해석 한도 (기본 2,000,000)
CONTACT_LINE_MAX = 40      # 연락처 표의 칸은 짧은 줄. 이보다 긴 줄이 나오면 표가 끝난 것으로 판단
UNSAFE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
# PostgreSQL text·JSONB에 저장할 수 없는 NUL(\x00)과 줄바꿈·탭 외 제어 문자. PDF·HWP 추출 텍스트에 섞여 나오는 경우가 있음
CONTROL_CHARS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

BLOCK_TAGS = {'p', 'br', 'div', 'li', 'tr', 'table', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
SKIP_TAGS = {'script', 'style'}


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def clean_text(text: str) -> str:
    '''DB에 저장할 수 없는 제어 문자(NUL 등) 제거'''
    return CONTROL_CHARS.sub('', text)


def normalize_lines(text: str) -> str:
    '''제어 문자 제거 후 줄마다 연속 공백을 하나로, 빈 줄 제거'''
    lines = (re.sub(r'\s+', ' ', ln.replace('\xa0', ' ')).strip() for ln in clean_text(text).splitlines())
    return '\n'.join(ln for ln in lines if ln)


def html_to_text(fragment: str) -> str:
    parser = _TextParser()
    parser.feed(fragment)
    parser.close()
    return normalize_lines(html.unescape(''.join(parser.parts)))


def _hwpx_paragraphs(element, out):
    '''문단마다 자기 글자만 모음. 문단 안의 표·글상자 속 문단은 재귀로 따로 한 줄'''
    for child in element:
        if child.tag.endswith('}p'):
            own = []
            _collect_own_text(child, own, out)
            text = ''.join(own).strip()
            if text:
                out.append(text)
        else:
            _hwpx_paragraphs(child, out)


def _collect_own_text(paragraph, own, out):
    for child in paragraph:
        if child.tag.endswith('}t'):
            own.append(''.join(child.itertext()))
        elif child.tag.endswith('}tbl') or child.tag.endswith('}subList'):
            _hwpx_paragraphs(child, out)
        else:
            _collect_own_text(child, own, out)


def hwpx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        sections = sorted((n for n in z.namelist() if re.fullmatch(r'Contents/section\d+\.xml', n)),
                          key=lambda n: int(re.search(r'\d+', n.rsplit('/', 1)[1]).group()))
        out = []
        for name in sections:
            _hwpx_paragraphs(ET.fromstring(z.read(name)), out)
    return normalize_lines('\n'.join(out))


def _hwp_para_text(record: bytes) -> str:
    '''문단 글자 레코드: UTF-16LE. 제어 문자 중 문자형(0, 10, 13, 24~31)은 1글자, 나머지(탭 포함)는 8글자 크기'''
    out, i = [], 0
    while i + 1 < len(record):
        code = struct.unpack_from('<H', record, i)[0]
        if code >= 32:
            out.append(chr(code))
            i += 2
        elif code in (10, 13):
            out.append('\n')
            i += 2
        elif code == 0 or 24 <= code <= 31:
            out.append(' ' if code >= 24 else '')
            i += 2
        else:
            out.append('\t' if code == 9 else '')
            i += 16
    return ''.join(out)


def hwp_text(data: bytes) -> str:
    import olefile

    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        header = ole.openstream('FileHeader').read()
        flags = struct.unpack_from('<I', header, 36)[0]
        if flags & 0x2 or flags & 0x4:
            raise ValueError('암호화 또는 배포용 HWP 문서')
        sections = sorted((e for e in ole.listdir() if len(e) == 2 and e[0] == 'BodyText' and e[1].startswith('Section')),
                          key=lambda e: int(e[1][7:]))
        paragraphs = []
        for entry in sections:
            raw = ole.openstream(entry).read()
            if flags & 0x1:
                raw = zlib.decompress(raw, -15)
            i = 0
            while i + 4 <= len(raw):
                head = struct.unpack_from('<I', raw, i)[0]
                tag, size = head & 0x3FF, (head >> 20) & 0xFFF
                i += 4
                if size == 0xFFF:
                    size = struct.unpack_from('<I', raw, i)[0]
                    i += 4
                if tag == 67:
                    paragraphs.append(_hwp_para_text(raw[i:i + size]))
                i += size
    return normalize_lines('\n'.join(paragraphs))


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader, apply_configuration

    # 기본 한도 200만에서 LimitReachedError가 난 2024 나라살림 예산개요(정책브리핑 156614066)가 300만에서 처리됨
    with apply_configuration(stream_parsing_work_maximum_count=PDF_PARSING_BUDGET):
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError('암호화된 PDF')
        return normalize_lines('\n'.join(page.extract_text() or '' for page in reader.pages))


def is_html(head: bytes) -> bool:
    '''파일 앞부분이 HTML 문서인지 (파일이 없을 때 첨부 대신 오는 오류 페이지 감지)'''
    return head.lstrip(b'\xef\xbb\xbf \t\r\n').lower().startswith((b'<!doctype', b'<html'))


EXTRACTORS = {'.hwpx': hwpx_text, '.hwp': hwp_text, '.pdf': pdf_text}
# 파일 앞부분(매직 바이트) → 형식. HWPX는 ZIP, HWP 5.0은 OLE 복합 문서
MAGIC_BYTES = ((b'PK\x03\x04', '.hwpx'), (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1', '.hwp'), (b'%PDF', '.pdf'))


def detect_format(data: bytes) -> str | None:
    '''파일 앞부분으로 문서 형식 판별 (이름은 .hwpx인데 내용은 HWP인 첨부가 있음). 알 수 없으면 None'''
    return next((ext for magic, ext in MAGIC_BYTES if data.startswith(magic)), None)


def scrub_contacts(text: str) -> str:
    '''담당자 이름·직급·전화번호 제거: 연락처 표 구간과 전화번호가 있는 줄'''
    kept, in_contact = [], False
    for line in text.splitlines():
        if CONTACT_START.match(line):
            in_contact = True
        if in_contact:
            sentence = line.rstrip().endswith(('.', '다', '요', '음'))  # 표 칸이 아닌 문장이면 연락처 표가 끝난 것
            if len(line) <= CONTACT_LINE_MAX and not sentence and not line.startswith(('□', '○', '◦', 'ㅇ', '-', '1.', 'Ⅰ')):
                continue
            in_contact = False
        if PHONE.search(line):
            continue
        kept.append(line)
    return '\n'.join(kept)


def extension(name: str) -> str:
    return PurePosixPath(name.lower()).suffix


def stem(name: str) -> str:
    return PurePosixPath(name).stem.strip()


def choose_documents(names: list[str]) -> dict[str, str]:
    '''첨부 이름 목록 → {이름: 처리 방식}. extract(텍스트 추출) / duplicate(같은 문서의 다른 형식) / skip(문서 아님)'''
    best = {}
    for name in names:
        ext = extension(name)
        if ext in DOC_PRIORITY and (stem(name) not in best or DOC_PRIORITY[ext] < DOC_PRIORITY[extension(best[stem(name)])]):
            best[stem(name)] = name
    chosen = set(best.values())
    return {n: 'extract' if n in chosen else ('duplicate' if extension(n) in DOC_PRIORITY else 'skip') for n in names}


def safe_filename(name: str, max_len: int = 120) -> str:
    cleaned = UNSAFE_NAME.sub('_', name).strip(' .') or 'file'
    if len(cleaned) <= max_len:
        return cleaned
    ext = extension(cleaned)
    return cleaned[:max_len - len(ext)] + ext
