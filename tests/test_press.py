'''보도자료 수집(pipeline/collect/press_collect.py, press_text.py) 테스트: HTML 해석, 첨부 형식 선택, 텍스트 추출, 연락처 제거'''
import io
import struct
import sys
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'))

from press_collect import Fsc, Fss  # noqa: E402
from press_text import (_hwp_para_text, choose_documents, html_to_text, hwpx_text, safe_filename,  # noqa: E402
                        scrub_contacts)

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

FSS_LIST = '''<table><tbody><tr><td class="num">21076</td>
<td class="title"><a href="/fss/bbs/B0000188/view.do?nttId=250286&menuNo=200218&pageIndex=1">PRS 회계처리</a></td>
<td>회계감독국</td><td> 2026-12-02 </td><td></td></tr></tbody></table>'''

FSS_DETAIL = '''<div class="krds-bd-view"><div class="sub-info"><h3 class="subject">PRS 회계처리</h3><dl class="bd-info">
<div class="info-wrap"><dt>담당부서</dt><dd>회계감독국</dd></div><div class="info-wrap"><dt>문의</dt><dd>3145-7970</dd></div>
<div class="info-wrap"><dt>등록일</dt><dd> 2026-12-02 </dd></div></dl></div>
<a href="/fss/cmmn/file/fileDown.do?menuNo=200218&atchFileId=ab&fileSn=1&bbsId=" class="btn-attach-download">
<i></i> 자료.hwp (파일크기: 307KB) </a>
<div class="n-dbdata">□ 첫 문단<br/><br/>□ 둘째 문단</div></div><div class="page-btn-wrap">'''


def test_fsc_list_and_detail():
    items = Fsc.parse_list(FSC_LIST)
    assert [(i.key, i.title, i.published_at) for i in items] == [('88297', '가상자산 ‘시세조종’ 통보', date(2026, 12, 2))]
    d = Fsc().parse_detail(FSC_DETAIL)
    assert (d.title, d.published_at, d.department) == ('가상자산 시세조종 통보', date(2026, 12, 2), '가상자산과')
    assert d.body == '1. 조치 개요\n금융위원회는 의결하였다.'
    assert '홍길동' not in d.body and len(d.attachments) == 1  # 담당자 칸은 읽지 않고, 같은 첨부 주소는 1개로
    assert d.attachments[0]['url'] == 'https://www.fsc.go.kr/comm/getFile?srvcId=BBSTY1&upperNo=88297&fileNo=1'


def test_fss_list_and_detail():
    items = Fss.parse_list(FSS_LIST)
    assert [(i.key, i.published_at) for i in items] == [('250286', date(2026, 12, 2))]
    d = Fss().parse_detail(FSS_DETAIL)
    assert (d.title, d.department, d.published_at) == ('PRS 회계처리', '회계감독국', date(2026, 12, 2))
    assert d.body == '□ 첫 문단\n□ 둘째 문단'
    assert d.attachments == [{'name': '자료.hwp',
                              'url': 'https://www.fss.or.kr/fss/cmmn/file/fileDown.do?menuNo=200218&atchFileId=ab&fileSn=1&bbsId='}]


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
