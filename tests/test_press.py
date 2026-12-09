'''보도자료 수집(pipeline/collect/press_collect.py, press_text.py) 테스트: 금융위·정책브리핑·소비자경보 HTML과 거래소 JSON 해석, 첨부 형식 선택, 텍스트 추출, 연락처 제거'''
import io
import struct
import sys
import zipfile
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'))

from press_collect import FssAlert, Fsc, KoreaKr, Krx, is_investment_alert  # noqa: E402
from press_text import (_hwp_para_text, choose_documents, clean_text, html_to_text, hwpx_text,  # noqa: E402
                        normalize_lines, safe_filename, scrub_contacts)

FSC_LIST = '''<ul><li> <div class="inner"> <div class="count">78</div> <div class="cont"> <div class="subject">
<a href="/no010101/88297?srchCtgry=&curPage=1" title="가상자산 &lsquo;시세조종&rsquo; 통보" class="new">가상자산</a></div>
<div class="info"><span>담당부서 : 가상자산과</span></div></div> <div class="day">2026-12-02</div> </div> </li></ul>'''

FSC_DETAIL = '''<div class="board-view-wrap"><div class="header"><div class="subject">가상자산 시세조종 통보</div>
<div class="day"><span>2026-12-02</span><span>조회수 : 951</span></div>
<div class="info"><span><strong>담당부서</strong>가상자산과</span><span><strong>담당자</strong>홍길동 사무관</span>
<span><strong>연락처</strong>02-2100-1657</span></div></div>
<div class="body"><div class="cont"><p>1. 조치 개요</p><p>금융위원회는&nbsp;의결하였다.</p></div>
<div class="file"><div class="file-list"><a href="/comm/getFile?srvcId=BBSTY1&amp;upperNo=88297&amp;fileNo=1" title="자료.hwpx">x</a>
<a href="/comm/getFile?srvcId=BBSTY1&amp;upperNo=88297&amp;fileNo=1" title="자료.hwpx">y</a></div></div></div>
<div class="board-view-btn">'''

def test_fsc_list_and_detail():
    items = Fsc.parse_list(FSC_LIST)
    assert [(i.key, i.title, i.published_at) for i in items] == [('88297', '가상자산 ‘시세조종’ 통보', date(2026, 12, 2))]
    d = Fsc().parse_detail(FSC_DETAIL)
    assert (d.title, d.published_at, d.department) == ('가상자산 시세조종 통보', date(2026, 12, 2), '가상자산과')
    assert d.body == '1. 조치 개요\n금융위원회는 의결하였다.'
    assert '홍길동' not in d.body and len(d.attachments) == 1  # 담당자 칸은 읽지 않고, 같은 첨부 주소는 1개로
    assert d.attachments[0]['url'] == 'https://www.fsc.go.kr/comm/getFile?srvcId=BBSTY1&upperNo=88297&fileNo=1'


KOREA_LIST = '''<div class="list_type"><ul><li>
<a href="/briefing/pressReleaseView.do?newsId=156791930&amp;pageIndex=1"><span class="text"><strong>농협유통 &lsquo;제재&rsquo;</strong>
<span class="lead">문의 담당 홍길동 (044-215-2822)</span><span class="source"><span>2026-12-02</span><span>공정거래위원회</span></span></span></a>
</li></ul></div>'''

KOREA_DETAIL = '''<div class="view_title"><h1>농협유통 제재</h1></div><div class="article_head"><div class="variety"><div class="info">
<span>2026.12.02</span><span><a class="gotosite" href="/news">공정거래위원회<i class="tooltip">부처별 뉴스 이동</i></a></span></div></div>
<div class="filedown"><dl><dt>첨부파일</dt><dd><p><span><a href="/common/download.do?fileId=1&amp;tblKey=GMN"><img alt="PDF파일">자료.pdf</a></span>
<span><a class="down" href="/common/download.do?fileId=1&amp;tblKey=GMN">내려받기</a></span></p>
<p><span><a href="/common/download.do?fileId=2&amp;tblKey=GMN"><img alt="한글파일">자료.hwpx</a></span></p></dd></dl></div></div>
<div class="article_body"><iframe src="/docViewer"></iframe></div>'''

ALERT_LIST = '''<table><tbody><tr><td class="num">56</td>
<td class="title"><a href="/fss/bbs/B0000175/view.do?nttId=249833&menuNo=200204&pageIndex=1">(소비자경보 2026-28호) 보이스피싱</a></td>
<td>금융사기대응단</td><td>2026-11-13</td><td></td></tr></tbody></table>'''

ALERT_DETAIL = '''<div class="krds-bd-view"><div class="sub-info"><h3 class="subject">(소비자경보 2026-28호) 보이스피싱</h3>
<dl class="bd-info"><div class="info-wrap"><dt>담당부서</dt><dd>금융사기대응단</dd></div><div class="info-wrap"><dt>문의</dt>
<dd>3145-8150</dd></div><div class="info-wrap"><dt>등록일</dt><dd>2026-11-13</dd></div></dl></div>
<a href="/fss/cmmn/file/fileDown.do?menuNo=200204&atchFileId=ab&fileSn=1&bbsId=" class="btn-attach-download"> 경보.pdf (파일크기: 1MB)</a>
<div class="n-dbdata"><p><span>□ 최근 주민센터 직원을 사칭</span></p><div>□ 둘째 문단</div></div></div><div class="page-btn-wrap">'''


def test_korea_kr_list_and_detail():
    items = KoreaKr.parse_list(KOREA_LIST)
    assert [(i.key, i.title, i.published_at) for i in items] == [('156791930', '농협유통 ‘제재’', date(2026, 12, 2))]
    d = KoreaKr().parse_detail(KOREA_DETAIL)
    assert (d.title, d.published_at, d.department, d.body) == ('농협유통 제재', date(2026, 12, 2), '공정거래위원회', '')
    assert [a['name'] for a in d.attachments] == ['자료.pdf', '자료.hwpx']  # 본문 텍스트가 없어 첨부에서 추출
    assert d.attachments[1]['url'] == 'https://www.korea.kr/common/download.do?fileId=2&tblKey=GMN'


KOREA_DETAIL_NO_FILES = '''<div class="view_title"><h1>기업결합 승인</h1></div><div class="article_head"><div class="variety"><div class="info">
<span>2025.03.05</span><span><a class="gotosite" href="/news">공정거래위원회<i class="tooltip">부처별 뉴스 이동</i></a></span></div></div>
<!-- S: file Down -->
<!--// E: file Down --></div>
<div class="article_body"><div class="view_cont"><p class="0"><span>공정위는 기업결합을 승인하였다.</span></p>
<p>문의: 044-200-4321</p><div class="hwp_editor_board_content">&nbsp;</div>
<p class="remark">“이 자료는 공정거래위원회의 보도자료를 전재하여 제공함을 알려드립니다.”</p></div></div>
<div class="article_footer">이 자료는 텍스트에 한하여 공공누리 제1유형</div>'''


def test_korea_kr_saves_page_body_only_without_attachments():
    d = KoreaKr().parse_detail(KOREA_DETAIL_NO_FILES)
    assert d.attachments == [] and d.body == '공정위는 기업결합을 승인하였다.'  # 연락처 줄·전재 안내·공공누리 문구 제외
    assert KoreaKr().parse_detail(KOREA_DETAIL).body == ''  # 첨부가 있으면 본문 대신 첨부 텍스트 사용


def test_fss_alert_list_and_detail():
    items = FssAlert.parse_list(ALERT_LIST)
    assert [(i.key, i.published_at) for i in items] == [('249833', date(2026, 11, 13))]
    d = FssAlert().parse_detail(ALERT_DETAIL)
    assert (d.department, d.published_at) == ('금융사기대응단', date(2026, 11, 13))
    assert d.body == '□ 최근 주민센터 직원을 사칭\n□ 둘째 문단'  # 본문 안의 div에서 끊기지 않음
    assert d.attachments[0]['name'] == '경보.pdf'


def test_krx_records_and_alert_keywords():
    payload = {'output': [{'noti_no': '9001', 'title': '코스닥 &amp; 상장', 'creat_ddtm': '2026-11-25 10:00:00', 'contn': '첨부 참조'},
                          {'noti_no': '9002', 'title': '날짜 없음', 'creat_ddtm': ''},
                          {'noti_no': '9003', 'title': '슬래시 날짜', 'creat_ddtm': '2026/12/02'}]}  # 2026-12-03 실제 응답 형식
    records = Krx.parse_records(payload)
    assert [(k, d.title, d.published_at, d.body) for k, d in records] == [('9001', '코스닥 & 상장', date(2026, 11, 25), '첨부 참조'),
                                                                         ('9003', '슬래시 날짜', date(2026, 12, 2), '')]
    assert is_investment_alert('(소비자경보) 단일종목 레버리지 ETF 투자 유의') and not is_investment_alert('보이스피싱 주의')


def test_krx_file_download_params_and_filename():
    # 2026-12-03 브라우저 개발자 도구로 확인한 코드 발급 요청 항목
    assert Krx.file_otp_params('261216075', 2, date(2025, 12, 3), date(2026, 12, 3)) == {
        'name': 'fileDown', 'filetype': 'att', 'url': 'OPN/05/05000000/opn05000000t1_03', 'sch_tp': 'title', 'sch_word': '',
        'fromdate': '20251203', 'todate': '20261203', 'pagePath': '/contents/OPN/05/05000000/OPN05000000T1.jsp',
        'curPage': 1, 'pageSize': 6, 'seq': '261216075', 'file_seq': 2}
    header = ('attachment; filename=%28%EB%B3%B4%EB%8F%84%EC%B0%B8%EA%B3%A0%EC%9E%90%EB%A3%8C%29+%ED%95%A9%EB%8F%99'
              '%EB%8C%80%EC%9D%91%EB%8B%A8+%EC%A0%81%EB%B0%9C.pdf')
    assert Krx.filename_from(header) == '(보도참고자료) 합동대응단 적발.pdf'  # 2026-12-03 실제 응답 머리글 형식
    assert Krx.filename_from("attachment; filename*=UTF-8''%EC%9E%90%EB%A3%8C.hwp") == '자료.hwp'
    assert Krx.filename_from(None) is None and Krx.filename_from('inline') is None


class _FakeResponse:
    def __init__(self, name, body=b'%PDF-1.4 test'):
        self.headers = {'Content-Disposition': f'attachment; filename={name}'} if name else {}
        self.body = body

    def iter_content(self, size):
        yield self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeKrxClient:
    '''GenerateOTP는 file_seq를 담은 코드를, download.jspx는 그 코드의 파일(1: hwp, 2: pdf, 3: 없음)을 돌려줌'''
    def __init__(self):
        self.calls = []

    def request(self, method, url, stream=False, params=None, data=None, retries=3, headers=None):
        self.calls.append((method, url, params, data, retries, headers))
        if url.endswith('OPN05000000.jsp'):  # 쿠키를 받기 위한 화면 열기
            return None
        if 'GenerateOTP' in url:
            return type('R', (), {'text': f' code-{params["file_seq"]} '})()
        names = {'code-1': '%EC%9E%90%EB%A3%8C.hwp', 'code-2': '%EC%9E%90%EB%A3%8C.pdf'}
        return _FakeResponse(names.get(data['code']))


def test_krx_fetch_files_until_missing(tmp_path, monkeypatch):
    import press_collect
    monkeypatch.setattr(press_collect, 'OUT_DIR', tmp_path)
    client = _FakeKrxClient()
    files = Krx().fetch_files(client, '261216075', date(2026, 12, 2))
    assert [f['name'] for f in files] == ['자료.hwp', '자료.pdf']
    posts = [c for c in client.calls if c[0] == 'POST']
    assert [c[3]['code'] for c in posts] == ['code-1', 'code-2']  # 첨부는 최대 2개, 3번째 순번 확인 요청 없음
    assert all(c[3]['tabCode'] == Krx.tab_code and c[3]['tabNumber'] == '0' for c in posts)  # 브라우저와 같은 폼 데이터
    assert all(c[5]['Referer'].endswith('OPN05000000.jsp') for c in posts)
    assert all(c[1] == 'https://file.krx.co.kr/download.jspx' and c[4] == 1 for c in posts)  # 재시도 없음
    assert sum(1 for c in client.calls if c[1].endswith('OPN05000000.jsp')) == 1  # 화면은 한 번만 열기
    assert (tmp_path / 'krx' / '2026' / '261216075' / '2_자료.pdf').read_bytes() == b'%PDF-1.4 test'


def test_control_characters_removed_for_postgres():
    '''PDF·HWP 추출 텍스트의 NUL(\\x00)은 PostgreSQL text·JSONB에 저장할 수 없어 제거 (2026-12-03 소비자경보 수집 중 발생)'''
    assert clean_text('가\x00나\x07다\n라\t마') == '가나다\n라\t마'
    assert normalize_lines('• \x00사례\n\x0c다음') == '• 사례\n다음'
    from press_collect import _clean
    assert _clean([{'text': 'a\x00b', 'size': 3}]) == [{'text': 'ab', 'size': 3}]


class _ListClient:
    '''목록 요청: 처음 두 번은 빈 응답, 세 번째는 JSON (거래소가 잠시 응답을 막는 상황)'''
    def __init__(self, fail_times):
        self.fail_times, self.posts = fail_times, 0

    def request(self, method, url, stream=False, params=None, data=None, retries=3, headers=None):
        if 'GenerateOTP' in url:
            return type('R', (), {'text': 'code'})()
        self.posts += 1
        ok = self.posts > self.fail_times
        body = '{"output": []}' if ok else ''
        import json as _json
        def _json_fn():
            return _json.loads(body)
        return type('R', (), {'status_code': 200, 'text': body, 'json': staticmethod(_json_fn)})()


def test_krx_list_retries_non_json_then_stops_cleanly(monkeypatch):
    import press_collect
    monkeypatch.setattr(press_collect.time, 'sleep', lambda s: None)
    assert Krx().fetch(_ListClient(2), Krx.list_bld, 'list', {}) == {'output': []}  # 두 번 실패 후 세 번째 성공
    client = _ListClient(99)
    assert list(Krx().posts(client, date(2026, 11, 1), date(2026, 12, 2))) == []  # 끝내 실패하면 오류 없이 끝남
    assert client.posts == 3


def test_krx_old_keys_skip_attachment_requests(tmp_path, monkeypatch):
    '''예전 번호 체계(10자리 YYYYMMDDnn) 게시물은 첨부 요청을 보내지 않음 (빈 응답만 와서 접속 제한의 원인이 됨)'''
    import press_collect
    monkeypatch.setattr(press_collect, 'OUT_DIR', tmp_path)
    assert Krx.is_old_key('2025061803') and Krx.is_old_key('2024112101')
    assert not Krx.is_old_key('261216075') and not Krx.is_old_key('260815721')
    client = _FakeKrxClient()
    assert Krx().fetch_files(client, '2025061803', date(2025, 6, 18)) == [] and client.calls == []


class _FakeSession:
    def __init__(self, status, url):
        self.status, self.url = status, url
        self.calls = 0

    def request(self, method, url, **kw):
        self.calls += 1
        return type('R', (), {'status_code': self.status, 'url': self.url, 'raise_for_status': lambda self: None})()


def test_client_stops_immediately_when_blocked(monkeypatch):
    '''403이나 차단 안내 화면(AccessDenied)이면 재시도 없이 SiteBlocked'''
    import press_collect
    monkeypatch.setattr(press_collect.time, 'sleep', lambda s: None)
    for status, url in [(403, 'https://open.krx.co.kr/x'), (200, 'https://www.krx.co.kr/contents/COM/AccessDenied.jsp')]:
        client = press_collect.Client()
        client.session = _FakeSession(status, url)
        with pytest.raises(press_collect.SiteBlocked):
            client.request('GET', 'https://open.krx.co.kr/contents/COM/GenerateOTP.jspx')
        assert client.session.calls == 1


def test_krx_uses_slower_interval():
    import press_collect
    assert Krx.request_interval >= 3 and press_collect.REQUEST_INTERVAL == 1.0


def test_read_keys_handles_powershell_encodings(tmp_path):
    '''PowerShell로 저장한 키 목록(UTF-16, BOM 있는 UTF-8)도 읽음. 빈 줄·# 줄은 무시'''
    from press_collect import read_keys
    text = '2026080405\n\n# 메모\n 261216075 \n'
    for i, data in enumerate([text.encode('utf-16'), text.encode('utf-8-sig'), text.encode('utf-8')]):
        f = tmp_path / f'keys{i}.txt'
        f.write_bytes(data)
        assert read_keys(f) == {'2026080405', '261216075'}


def test_choose_one_format_per_document():
    plan = choose_documents(['보도.hwpx', '보도.pdf', '참고.hwp', '참고.pdf', '별첨.pdf', '표.xlsx'])
    assert plan == {'보도.hwpx': 'extract', '보도.pdf': 'duplicate', '참고.hwp': 'extract', '참고.pdf': 'duplicate',
                    '별첨.pdf': 'extract', '표.xlsx': 'skip'}


def test_scrub_contacts_removes_contact_table_and_phones():
    text = '\n'.join(['보도자료', '담당 부서', '<총괄>', '금융위원회', '가상자산과', '책임자', '과  장', '홍길동', '(02-2100-1650)',
                      '주가수익스왑 회계처리 논의 진행경과를 알려드립니다.', '1. 조치 개요', '문의: 김철수 (02-3145-7970)',
                      '금융위원회는 정례회의에서 의결하였다.'])
    out = scrub_contacts(text)
    assert '홍길동' not in out and '김철수' not in out and '02-' not in out
    assert '주가수익스왑 회계처리 논의 진행경과를 알려드립니다.' in out and '금융위원회는 정례회의에서 의결하였다.' in out


def test_html_to_text():
    assert html_to_text('<p>가&nbsp;&nbsp;나</p><script>x()</script><br>다 &lsquo;라&rsquo;') == '가 나\n다 ‘라’'


def test_hwpx_text_keeps_table_paragraphs_separate():
    ns = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
    section = (f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" {ns}>'
               '<hp:p><hp:run><hp:t>첫 문단</hp:t></hp:run></hp:p>'
               '<hp:p><hp:run><hp:tbl><hp:tr><hp:tc><hp:subList><hp:p><hp:run><hp:t>표 칸</hp:t></hp:run></hp:p>'
               '</hp:subList></hp:tc></hp:tr></hp:tbl><hp:t>표 뒤 글자</hp:t></hp:run></hp:p></hs:sec>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('Contents/section0.xml', section)
    assert hwpx_text(buf.getvalue()) == '첫 문단\n표 칸\n표 뒤 글자'


def test_hwp_paragraph_record_control_chars():
    def u(s):
        return s.encode('utf-16-le')
    extended = struct.pack('<H', 11) + b'\x00' * 14          # 표 등 확장 제어 문자: 8글자 크기
    tab = struct.pack('<H', 9) + b'\x00' * 14                # 탭: 8글자 크기
    record = u('가') + extended + u('나') + tab + u('다') + struct.pack('<H', 13)
    assert _hwp_para_text(record) == '가나\t다\n'


def test_safe_filename():
    assert safe_filename('a/b:c?.pdf') == 'a_b_c_.pdf'
    long_name = '가' * 200 + '.hwpx'
    assert len(safe_filename(long_name)) == 120 and safe_filename(long_name).endswith('.hwpx')


# 정책브리핑 download.do가 파일이 없을 때 첨부 대신 돌려주는 오류 페이지 (Content-Type은 application/x-download)
ERROR_PAGE = '\r\n<!DOCTYPE html>\r\n<html><body>첨부파일이 존재하지 않습니다</body></html>'.encode()


class _FakeDownloadClient:
    '''주소(=파일 이름)별 응답 본문을 저장. 목록에 없는 주소를 요청하면 KeyError'''
    def __init__(self, bodies):
        self.bodies, self.urls = bodies, []

    def download(self, url, path):
        self.urls.append(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.bodies[url])
        return len(self.bodies[url])


def _process(tmp_path, monkeypatch, names, bodies, extractors):
    '''names 순서의 첨부를 처리. extractors로 형식별 추출 함수를 바꿔 실제 문서 없이 시험'''
    import press_collect
    monkeypatch.setattr(press_collect, 'ROOT', tmp_path)
    monkeypatch.setattr(press_collect, 'OUT_DIR', tmp_path / 'press')
    for ext, fn in extractors.items():
        monkeypatch.setitem(press_collect.EXTRACTORS, ext, fn)
    client = _FakeDownloadClient(bodies)
    out = press_collect.process_attachments(client, KoreaKr(), '1', date(2026, 12, 2), [{'name': n, 'url': n} for n in names])
    return {e['name']: e for e in out}, client


def test_html_error_page_is_missing_and_deleted(tmp_path, monkeypatch):
    import press_collect
    monkeypatch.setattr(press_collect, 'OUT_DIR', tmp_path / 'press')
    kept = press_collect.attachment_path(KoreaKr(), '1', date(2026, 12, 2), 2, '자료.hwp')
    kept.parent.mkdir(parents=True)
    kept.write_bytes(ERROR_PAGE)  # 이전 실행에서 이미 받아 둔 오류 페이지: 내려받기는 건너뛰지만 감지
    out, client = _process(tmp_path, monkeypatch, ['자료.hwpx', '자료.hwp'], {'자료.hwpx': ERROR_PAGE}, {})
    assert client.urls == ['자료.hwpx']
    for name in ('자료.hwpx', '자료.hwp'):
        assert out[name]['text_status'] == 'missing' and out[name]['path'] is None and out[name]['text'] is None
    assert list((tmp_path / 'press').rglob('*.hwp*')) == []  # 오류 페이지 파일은 지움


def test_falls_back_to_other_format_of_same_document(tmp_path, monkeypatch):
    def broken(data):
        raise ValueError('손상')
    bodies = {'자료.pdf': b'%PDF-1.4', '자료.hwp': b'hwp', '자료.hwpx': ERROR_PAGE, '참고.hwpx': b'PK', '참고.pdf': b'%PDF-1.4'}
    out, _ = _process(tmp_path, monkeypatch, list(bodies), bodies,
                      {'.hwp': lambda data: '', '.hwpx': broken, '.pdf': lambda data: 'PDF 본문'})
    # 자료: HWPX 없음(missing) → HWP 빈 텍스트(empty) → PDF
    assert [out[n]['text_status'] for n in ('자료.hwpx', '자료.hwp', '자료.pdf')] == ['missing', 'empty', 'extracted']
    assert out['자료.pdf']['text'] == 'PDF 본문'
    # 참고: HWPX 추출 오류 → PDF로 대체되어 replaced (오류 이름은 남김)
    assert (out['참고.hwpx']['text_status'], out['참고.hwpx']['error'], out['참고.pdf']['text_status']) == ('replaced', 'ValueError', 'extracted')


def test_unreadable_stays_when_no_other_format_works(tmp_path, monkeypatch):
    def broken(data):
        raise ValueError('배포용 문서')
    bodies = {'자료.hwpx': b'PK', '자료.pdf': b'%PDF-1.4'}
    out, _ = _process(tmp_path, monkeypatch, list(bodies), bodies, {'.hwpx': broken, '.pdf': lambda data: ''})
    assert (out['자료.hwpx']['text_status'], out['자료.hwpx']['error'], out['자료.pdf']['text_status']) == \
        ('unreadable', 'ValueError', 'empty')  # 받은 파일의 추출 오류는 재시도하지 않음


def test_download_error_is_failed(tmp_path, monkeypatch):
    import requests

    class Client(_FakeDownloadClient):
        def download(self, url, path):
            raise requests.ConnectionError('끊김')
    import press_collect
    monkeypatch.setattr(press_collect, 'ROOT', tmp_path)
    monkeypatch.setattr(press_collect, 'OUT_DIR', tmp_path / 'press')
    out = press_collect.process_attachments(Client({}), KoreaKr(), '1', date(2026, 12, 2), [{'name': '자료.pdf', 'url': 'u'}])
    assert (out[0]['text_status'], out[0]['error']) == ('failed', 'ConnectionError')  # 내려받기 실패만 다음 실행 때 다시 시도


def test_extractor_chosen_by_magic_bytes(tmp_path, monkeypatch):
    # 이름은 .hwpx인데 내용은 HWP(OLE)인 첨부: HWP 추출 함수로 읽음
    ole = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 8
    out, _ = _process(tmp_path, monkeypatch, ['자료.hwpx'], {'자료.hwpx': ole},
                      {'.hwp': lambda data: 'HWP 본문', '.hwpx': lambda data: 'HWPX 함수가 잘못 쓰임'})
    assert (out['자료.hwpx']['text_status'], out['자료.hwpx']['text']) == ('extracted', 'HWP 본문')


def test_detect_format():
    from press_text import detect_format
    assert detect_format(b'PK\x03\x04rest') == '.hwpx' and detect_format(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1') == '.hwp'
    assert detect_format(b'%PDF-1.7') == '.pdf' and detect_format(b'\x9b DRMONE  This D') is None  # 모르는 앞부분은 확장자 기준


def test_empty_text_is_empty_not_failed(tmp_path, monkeypatch):
    out, _ = _process(tmp_path, monkeypatch, ['스캔.pdf'], {'스캔.pdf': b'%PDF-1.4'}, {'.pdf': lambda data: ''})
    assert out['스캔.pdf']['text_status'] == 'empty' and out['스캔.pdf']['size'] == 8  # 파일은 남김


def test_is_html_detects_error_page_only():
    from press_text import is_html
    assert is_html(ERROR_PAGE) and is_html(b'\xef\xbb\xbf<HTML>') and is_html(b'<!doctype html>')
    assert not is_html(b'%PDF-1.4') and not is_html(b'PK\x03\x04') and not is_html(b'\xd0\xcf\x11\xe0')  # PDF, HWPX(ZIP), HWP(OLE)


class _FakeConn:
    def commit(self):
        pass

    def rollback(self):
        pass


def test_page_body_saved_when_no_attachment_text(monkeypatch):
    import press_collect
    saved = {}
    results = {'none': [{'text_status': 'missing'}, {'text_status': 'empty'}], 'some': [{'text_status': 'extracted'}]}
    monkeypatch.setattr(press_collect, 'saved_keys', lambda *args: set())
    monkeypatch.setattr(press_collect, 'process_attachments', lambda client, site, key, day, files: results[key])
    monkeypatch.setattr(press_collect, 'save', lambda conn, site, key, url, detail, attachments: saved.update({key: detail.body}))

    class Site:
        source = 'test'

        def posts(self, client, start, end):
            for key in results:
                yield key, key, lambda: press_collect.Detail('제목', date(2026, 12, 2), None, '', page_body='상세 본문')

    press_collect._collect(_FakeConn(), None, Site(), date(2026, 12, 1), date(2026, 12, 2), refresh=False, max_posts=None)
    assert saved == {'none': '상세 본문', 'some': ''}  # 첨부 텍스트가 있으면 본문 대신 첨부 사용


def test_korea_kr_detail_keeps_page_body_for_fallback():
    html = KOREA_DETAIL.replace('<iframe src="/docViewer"></iframe>',
                                '<div class="view_cont"><p>상세 본문</p></div><div class="article_footer">')
    d = KoreaKr().parse_detail(html)
    assert len(d.attachments) == 2 and d.body == '' and d.page_body == '상세 본문'


def test_saved_keys_retries_only_failed():
    '''.env의 DB에 시험 행을 넣고 확인한 뒤 되돌림 (commit하지 않음). DB에 접속할 수 없으면 건너뜀'''
    import press_collect
    from psycopg.types.json import Jsonb
    try:
        conn = press_collect.connect()
    except Exception as exc:  # noqa: BLE001 - .env 없음, 접속 거부 등
        pytest.skip(f'DB 접속 불가 ({type(exc).__name__})')
    source = 'test_saved_keys'  # 실제 출처(korea_kr 등)와 겹치지 않는 시험 전용 값
    try:
        for key, statuses in {'missing': ['missing', 'extracted'], 'empty': ['empty'], 'replaced': ['replaced', 'extracted'],
                              'unreadable': ['unreadable'], 'failed': ['missing', 'failed']}.items():
            conn.execute('''INSERT INTO raw_press_releases (source, source_key, title, published_at, url, attachments)
                            VALUES (%s, %s, %s, %s, %s, %s)''',
                         (source, key, '시험', date(2026, 12, 2), 'http://test', Jsonb([{'text_status': s} for s in statuses])))
        assert press_collect.saved_keys(conn, source, True, True) == {'missing', 'empty', 'replaced', 'unreadable'}
    finally:
        conn.rollback()
        conn.close()
