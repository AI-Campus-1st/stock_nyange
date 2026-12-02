'''공시 원문 본문 추출 테스트 (합성 문서, DB 접속 없음)'''
import importlib.util
import zipfile
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'disclosure_body.py'
spec = importlib.util.spec_from_file_location('disclosure_body', MODULE_PATH)
db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(db)

DART_XML = '''<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT>
<DOCUMENT-NAME ACODE="11309">주요사항보고서</DOCUMENT-NAME>
<FORMULA-VERSION ADATE="20191209">6.0</FORMULA-VERSION>
<COMPANY-NAME AREGCIK="00000001">가나다(주)</COMPANY-NAME>
<BODY>
<TITLE ATOC="Y">감자 결정</TITLE>
<TABLE><COLGROUP><COL WIDTH="100"></COL></COLGROUP>
<TBODY>
<TR><TD>1. 감자비율</TD><TU>보통주식 (%)</TU><TE>90.00</TE></TR>
<TR><TD>2. 감자사유</TD><TE>재무구조
 개선</TE></TR>
<TR><TD></TD><TE></TE></TR>
</TBODY></TABLE>
<P>1) 단주는&cr;현금으로 지급</P>
</BODY>
</DOCUMENT>'''

HTML = '''<html><head><style>.TD {COLOR:#000}</style></head><body>
<P class="SECTION-1"><a name="#2">주권매매거래정지</a></P>
<table><tr><td class="TH">1.대상종목</td><td>가나다(주)</td></tr>
<tr><td>2.사유</td><td><pre>첫째 줄

둘째 줄</pre></td></tr></table>
<pre>표 밖
줄바꿈</pre>
</body></html>'''


def test_dart_xml_tables_become_rows_and_header_is_skipped():
    text = db.html_to_text(DART_XML)
    assert text.split('\n') == [
        '감자 결정',
        '1. 감자비율 | 보통주식 (%) | 90.00',
        '2. 감자사유 | 재무구조 개선',
        '1) 단주는 현금으로 지급',
    ]


def test_html_skips_style_and_keeps_pre_outside_table():
    text = db.html_to_text(HTML)
    assert text.split('\n') == [
        '주권매매거래정지',
        '1.대상종목 | 가나다(주)',
        '2.사유 | 첫째 줄 둘째 줄',
        '표 밖',
        '줄바꿈',
    ]


def test_nested_table_row_joins_outer_cell():
    markup = '<table><tr><td>항목</td><td><table><tr><td>가</td><td>1</td></tr></table></td></tr></table>'
    assert db.html_to_text(markup) == '항목 | 가 | 1'


def test_decode_falls_back_to_cp949():
    assert db.decode('감사의견'.encode('utf-8')) == '감사의견'
    assert db.decode('감사의견'.encode('cp949')) == '감사의견'


def test_extract_zip_joins_documents(tmp_path):
    path = tmp_path / '20260101000001.zip'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('20260101000001.xml', DART_XML.encode('cp949', errors='ignore'))
        z.writestr('20260101000001_00760.xml', '<P>첨부 문서</P>'.encode('utf-8'))
    text = db.extract_zip(path)
    assert text.startswith('감자 결정\n')
    assert text.endswith('\n\n첨부 문서')
