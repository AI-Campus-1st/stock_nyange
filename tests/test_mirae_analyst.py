'''미래에셋증권 애널리스트 의견 수집·적재 테스트 (네트워크·DB 없음)'''
import importlib.util
import re
import sys
from datetime import date
from pathlib import Path

COLLECT = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'
sys.path.insert(0, str(COLLECT))
spec = importlib.util.spec_from_file_location('mirae_analyst', COLLECT / 'mirae_analyst.py')
mirae = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mirae)


def row_html(day, post_id, bold, sub='부제목'):
    '''실제 목록(2026-12-07 확인)과 같은 구조의 행 1개'''
    return f'''
          <tr class="first">
            <td >
{day}
             </td>
            <td class="left">
<div class="subject"><a href="javascript:view('{post_id}','2563')" id="bbsTitle0"><b>{bold}</b><br/>{sub}</a> <span></span></div>
             </td>
            <td >정세훈</td>
          </tr>'''


def page_html(*rows, next_page=None):
    '''행 목록과 다음 쪽 링크(실제처럼 위치 표시값 startId 포함)'''
    link = (f'<a href="list.do?categoryId=1521&searchType=2&startId=09pu3~&startPage=11&curPage={next_page}&direction=1">'
            f'{next_page}</a>' if next_page else '')
    return '<table>' + ''.join(row_html(*r) for r in rows) + '</table>' + link


def page_of(link):
    m = re.search(r'curPage=(\d+)', link)
    return int(m.group(1)) if m else 1


def test_parse_rows_reads_date_id_and_bold_title_only():
    rows = mirae.parse_rows(page_html(('2026-12-07', '2344791', '이노스페이스 (462350/Not Rated)'),
                                      ('2026-12-04', '2344780', 'S&amp;P 리뷰', '본문 &amp; 부제')))
    assert rows == [
        {'post_id': '2344791', 'date': '2026-12-07', 'title': '이노스페이스 (462350/Not Rated)'},
        {'post_id': '2344780', 'date': '2026-12-04', 'title': 'S&P 리뷰'},
    ]


def test_parse_rows_reads_title_without_bold():
    '''굵게 표시되지 않은 제목도 읽음 (실제 목록의 [Earnings Revision] 글)'''
    page = page_html(('2026-12-07', '30', 'a')).replace('<b>a</b><br/>부제목', '[Earnings Revision] 12월 2주차')
    assert mirae.parse_rows(page) == [{'post_id': '30', 'date': '2026-12-07', 'title': '[Earnings Revision] 12월 2주차'}]


def test_parse_opinion_stock_titles():
    assert mirae.parse_opinion('포스코인터내셔널 (047050/매수)') == {
        'target_type': 'stock', 'stock_code': '047050', 'sector': None, 'opinion_raw': '매수', 'opinion': '바이'}
    # 머리말과 /신규 제거, 영문 코드가 섞인 종목코드
    assert mirae.parse_opinion('[화장품] LG생활건강 (051900/중립/신규)')['opinion'] == '홀드'
    assert mirae.parse_opinion('액스비스 (0011A0/Buy)')['stock_code'] == '0011A0'
    assert mirae.parse_opinion('어떤종목 (123456/Sell)')['opinion'] == '셀'


def test_parse_opinion_sector_titles():
    assert mirae.parse_opinion('[2027년 전망] 반도체 (비중확대/유지)') == {
        'target_type': 'sector', 'stock_code': None, 'sector': '반도체', 'opinion_raw': '비중확대', 'opinion': '비중확대'}
    assert mirae.parse_opinion('통신장비(비중확대/유지)')['sector'] == '통신장비'  # 괄호 앞 공백 없음
    assert mirae.parse_opinion('자동차/모빌리티 (중립/신규)')['sector'] == '자동차/모빌리티'
    assert mirae.parse_opinion('은행 (Underweight/유지)')['opinion'] == '비중축소'


def test_parse_opinion_excludes_unrated_foreign_and_plain_titles():
    for title in ['이노스페이스 (462350/Not Rated)',  # Not Rated
                  '크레도 테크놀로지 (CRDO US/매수)',  # 해외 종목
                  'SMIC (00981 HK/매수)',
                  '마켓 뷰(12월 7일)',  # 의견 없는 글
                  '[Earnings Revision] 12월 2주차',
                  '어떤종목 (123456/Accumulate)']:  # 매핑에 없는 표현
        assert mirae.parse_opinion(title) is None, title


def fake_pages(pages):
    '''link → 그 쪽 HTML. 마지막 쪽에는 다음 쪽 링크 없음'''
    def fetch(link):
        page = page_of(link)
        return page_html(*pages[page - 1], next_page=page + 1 if page < len(pages) else None)
    return fetch


def test_page_link_follows_cursor_link():
    page = page_html(('2026-12-07', '30', 'a'), next_page=11)
    assert mirae.page_link(page, 11).endswith('startId=09pu3~&startPage=11&curPage=11&direction=1')
    assert mirae.page_link(page, 12) is None


def test_collect_first_run_stops_at_cutoff():
    pages = [[('2026-12-07', '30', 'a'), ('2026-12-01', '29', 'b')],
             [('2026-06-10', '28', 'c'), ('2026-05-01', '27', 'd')],
             [('2026-04-01', '26', 'e')]]
    rows, reached = mirae.collect(fake_pages(pages), set(), date(2026, 6, 1), backfill_done=False, interval=0)
    assert [r['post_id'] for r in rows] == ['30', '29', '28']  # cutoff보다 오래된 27은 제외, 3쪽은 읽지 않음
    assert reached is True


def test_collect_after_backfill_stops_at_known_page():
    pages = [[('2026-12-07', '30', 'a'), ('2026-12-06', '29', 'b')],
             [('2026-12-05', '28', 'c'), ('2026-12-04', '27', 'd')],
             [('2026-12-03', '26', 'e')]]
    calls = []

    def fetch(link):
        calls.append(page_of(link))
        return fake_pages(pages)(link)
    rows, reached = mirae.collect(fetch, {'28', '27', '26'}, date(2026, 6, 1), backfill_done=True, interval=0)
    assert [r['post_id'] for r in rows] == ['30', '29']
    assert calls == [1, 2] and reached is False


def test_collect_resumes_interrupted_backfill():
    '''첫 수집이 끝나지 않았으면 이미 받은 쪽을 지나 cutoff까지 계속'''
    pages = [[('2026-12-07', '30', 'a')], [('2026-09-01', '29', 'b')], [('2026-07-01', '28', 'c')],
             [('2026-05-01', '27', 'd')]]
    rows, reached = mirae.collect(fake_pages(pages), {'30', '29'}, date(2026, 6, 1), backfill_done=False, interval=0)
    assert [r['post_id'] for r in rows] == ['28'] and reached is True


def test_collect_stops_without_marking_done_when_page_repeats():
    '''쪽 이동이 안 되어 같은 쪽이 다시 오면 중단하고 첫 수집 완료로 기록하지 않음'''
    same = page_html(('2026-12-07', '30', 'a'), next_page=2)
    rows, reached = mirae.collect(lambda link: same, set(), date(2026, 6, 1), backfill_done=False, interval=0)
    assert [r['post_id'] for r in rows] == ['30'] and reached is False


def test_collect_marks_end_when_no_next_link():
    pages = [[('2026-12-07', '30', 'a')], [('2026-11-01', '29', 'b')]]
    rows, reached = mirae.collect(fake_pages(pages), set(), date(2026, 6, 1), backfill_done=False, interval=0)
    assert [r['post_id'] for r in rows] == ['30', '29'] and reached is True


def test_run_appends_new_rows_oldest_first_and_marks_backfill(monkeypatch, tmp_path):
    monkeypatch.setattr(mirae, 'OUT_DIR', tmp_path)
    monkeypatch.setattr(mirae, 'LIST_PATH', tmp_path / 'report_list.jsonl')
    monkeypatch.setattr(mirae, 'DONE_PATH', tmp_path / 'backfill_done.json')
    monkeypatch.setattr(mirae, 'INTERVAL', 0)
    pages = [[('2026-12-07', '30', '반도체 (비중확대/유지)'), ('2026-12-01', '29', 'b')]]
    monkeypatch.setattr(mirae, 'fetch_page', lambda session, link: fake_pages(pages)(link))
    mirae.run(today=date(2026, 12, 7))
    lines = (tmp_path / 'report_list.jsonl').read_text(encoding='utf-8').splitlines()
    assert ['"29"' in lines[0], '"30"' in lines[1]] == [True, True]
    assert (tmp_path / 'backfill_done.json').exists()
    mirae.run(today=date(2026, 12, 7))  # 다시 실행해도 중복 기록 없음
    assert len((tmp_path / 'report_list.jsonl').read_text(encoding='utf-8').splitlines()) == 2


def test_load_raw_analyst_rows_keep_only_mapped_posts():
    spec_load = importlib.util.spec_from_file_location('load_raw', COLLECT / 'load_raw.py')
    load_raw = importlib.util.module_from_spec(spec_load)
    spec_load.loader.exec_module(load_raw)
    items = [{'post_id': '30', 'date': '2026-12-07', 'title': '반도체 (비중확대/유지)'},
             {'post_id': '29', 'date': '2026-12-06', 'title': '마켓 뷰(12월 6일)'},
             {'post_id': '28', 'date': '2026-12-05', 'title': '제주항공 (089590/중립)'}]
    rows = list(load_raw.analyst_rows(items))
    assert rows == [
        ('미래에셋증권', '30', date(2026, 12, 7), '반도체 (비중확대/유지)', 'sector', None, '반도체', '비중확대', '비중확대'),
        ('미래에셋증권', '28', date(2026, 12, 5), '제주항공 (089590/중립)', 'stock', '089590', None, '중립', '홀드'),
    ]
