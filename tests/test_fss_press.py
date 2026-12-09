'''금융감독원 보도자료 수집 테스트 (API 호출 없음)'''
import importlib.util
from datetime import date
from pathlib import Path

COLLECT = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'
spec = importlib.util.spec_from_file_location('fss_press', COLLECT / 'fss_press.py')
fss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fss)


def test_month_starts_cover_five_years():
    months = list(fss.month_starts(date(2026, 12, 3)))
    assert months[0] == date(2021, 12, 1)
    assert months[-1] == date(2026, 12, 1)
    assert len(months) == 61
    assert fss.month_end(date(2024, 2, 1)) == date(2024, 2, 29)


def test_stage_list_limits_months_to_range(monkeypatch, tmp_path):
    monkeypatch.setattr(fss, 'LIST_PATH', tmp_path / 'list.jsonl')
    monkeypatch.setattr(fss, 'DONE_PATH', tmp_path / 'months_done.jsonl')
    monkeypatch.setattr(fss, 'INTERVAL', 0)
    called = []
    monkeypatch.setattr(fss, 'fetch_month', lambda m: called.append(m) or [])
    fss.stage_list(date(2026, 12, 3), fss.parse_month('2024-05'), fss.parse_month('2024-07'))
    assert called == [date(2024, 5, 1), date(2024, 6, 1), date(2024, 7, 1)]


def test_clean_summary_restores_broken_escapes():
    raw = ('□ &rsquo;26.11.30.(월) 금감원은 &#39;&#39;&#39;&#39;설명회&#39;&#39;&#39;&#39;를 개최nn ㅇ Annual 보고nnnnu203B 자세한 내용은 첨부')
    assert fss.clean_summary(raw).split('\n') == [
        '□ ’26.11.30.(월) 금감원은 \'설명회\'를 개최',
        'ㅇ Annual 보고',
        '※ 자세한 내용은 첨부',
    ]


def test_clean_summary_strips_html_tags_and_phones():
    raw = ('&lt;dd&gt;&lt;br/&gt;&lt;div id=&quot;dbdata&quot;&gt;&lt;p&gt;&lt;span style=&quot;FONT-SIZE: 11pt&quot;&gt;'
           '입찰공고&lt;/span&gt; 안내&lt;/p&gt;&lt;p&gt;&nbsp;&lt;/p&gt;&lt;p&gt;문의 정보화기획팀(02-3145-5392)&lt;/p&gt;'
           '&lt;br/&gt;&lt;FSS 스피치&gt; 개최&lt;/div&gt;&lt;/dd&gt;')
    assert fss.clean_summary(raw).split('\n') == ['입찰공고 안내', '문의 정보화기획팀', '<FSS 스피치> 개최']


def test_clean_pdf_text_removes_contacts():
    text = '보 도 자 료\n책임자 팀  장 김은성 (02-3145-8030)\n담당자 선임조사역 최영식 (02-3145-8032)\n\n문의 02-3145-8000 으로\n본문'
    assert fss.clean_pdf_text(text) == '보 도 자 료\n문의  으로\n본문'
    assert fss.clean_pdf_text('금융\x00감독원') == '금융감독원'


def test_pdf_url_picks_pdf_attachment():
    item = {'atchfileNm': '보도자료.hwp|보도자료.pdf', 'atchfileUrl': 'https://a/1|https://a/2'}
    assert fss.pdf_url(item) == 'https://a/2'
    assert fss.pdf_url({'atchfileNm': '보도자료.hwp', 'atchfileUrl': 'https://a/1'}) is None
