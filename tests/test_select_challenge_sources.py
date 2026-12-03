'''도전 자료 후보 선정 규칙 테스트 (DB 없이 본문 정리·용어 탐지·후보 선택 함수만 확인)'''
import importlib.util
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('select_challenge_sources',
                                              ROOT / 'pipeline' / 'process' / 'select_challenge_sources.py')
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)

# 실제 유상증자 결정 공시 본문 형식을 줄인 예시 (회사명·사람 이름은 가상)
BODY = '\n'.join([
    '주요사항보고서 / 거래소 신고의무 사항',
    '회 사 명 : | 주식회사 가상소재',
    '대 표 이 사 : | 홍길동',
    '유상증자 결정',
    '1. 신주의 종류와 수 | 보통주식 (주) | 2,000,000',
    '기타주식 (주) | -',
    '2. 1주당 액면가액 (원) | 500',
    '4. 자금조달의 목적 | 시설자금 (원) | 5,000,000,000',
    '운영자금 (원) | -',
    '5. 증자방식 | 제3자배정증자',
    '6. 신주 발행가액 | 보통주식 (원) | 2,500',
    '7. 기준주가 | 보통주식 (원) | 2,780',
    '7-2. 기준주가에 대한 할인율 또는 할증율 (%) | 10',
    '※ 기타주식에 관한 사항',
    '20. 기타 투자판단에 참고할 사항',
    '1) 기타사항 -.금번 유상증자(제3자배정)는 신규 공장 설비 투자 자금을 확보하기 위해 진행되는 사항입니다. '
    '-.납입일 : 2026.12.10. 2) 본 유상증자로 발행되는 신주는 1년간 보호예수',
    '할 예정입니다.',
    '나. 청약취급처- 청약기간: 2026년 12월 07일 다. 청약자의 청약주식수가 공모주식수를 초과하면 안분 배정합니다.',
    '▶기준주가로 최소값[이사회결의일 전일을 기산일로 하여 과거 1개월간 가중산술평균주가] 이용시 산정표 추가',
    '구 분 | 거래량 | 거래대금',
    '과거 1개월 | 130,902 | 288,081,050',
])

TERMS = [(t, sc.term_pattern(t)) for t in ['유상증자', '증자', '주식', '보통주', '신주', '발행가액', '기준주가',
                                          '할인율', '제3자배정', '자기주식 취득', '액면가']]
TERMS.append(('전환사채', sc.term_pattern('전환사채')))
TERMS.append(('전환사채', re.compile(r'(?<![A-Za-z0-9])CB(?![A-Za-z0-9])')))


def test_is_original_excludes_amendments():
    assert sc.is_original('주요사항보고서(유상증자결정)')
    assert not sc.is_original('[기재정정]주요사항보고서(유상증자결정)')
    assert not sc.is_original('[첨부추가]주요사항보고서(자기주식취득결정)')
    assert not sc.is_original('[정정명령부과][기재정정]주요사항보고서(유상증자결정)')


def test_split_body_skips_header_and_stops_at_notes():
    main, notes = sc.split_body(BODY)
    assert main[0].startswith('1. 신주의 종류와 수')
    assert not any('홍길동' in l for l in main)  # 머리말(대표이사 등) 제외
    assert main[-1] == '※ 기타주식에 관한 사항'
    assert notes[0].startswith('1) 기타사항')
    assert not any(l.startswith('▶') or ' | ' in l for l in notes)  # 안내 줄·다음 표 행에서 문단 끝


def test_body_to_items_converts_table_rows():
    assert sc.body_to_items(BODY) == [
        '1. 신주의 종류와 수: 보통주식 (주) 2,000,000',
        '2. 1주당 액면가액 (원): 500',
        '4. 자금조달의 목적: 시설자금 (원) 5,000,000,000',
        '5. 증자방식: 제3자배정증자',
        '6. 신주 발행가액: 보통주식 (원) 2,500',
        '7. 기준주가: 보통주식 (원) 2,780',
        '7-2. 기준주가에 대한 할인율 또는 할증율 (%): 10',
    ]


def test_row_to_item_rules():
    assert sc.row_to_item('5. 취득목적 | 주주가치 제고를 위한 소각') == '5. 취득목적: 주주가치 제고를 위한 소각'
    assert sc.row_to_item('회 사 명 : | 주식회사 가상소재') == '회 사 명: 주식회사 가상소재'
    assert sc.row_to_item('종료일 | -') is None  # 값 없음
    assert sc.row_to_item('※ 기타주식에 관한 사항') is None  # 표 행 아님
    assert sc.row_to_item('정관의 근거 | ' + '가' * sc.ITEM_MAX_LEN) is None  # 너무 긴 행


def test_body_without_notes_heading_stops_at_subtitle():
    body = '1. 취득예정주식(주) | 보통주식 | 963,391\n【자기주식 취득금액 한도】\n항 목 | 금 액'
    main, notes = sc.split_body(body)
    assert main == ['1. 취득예정주식(주) | 보통주식 | 963,391'] and notes == []


def test_note_sentences_strip_bullets_and_join_lines():
    assert sc.note_sentences(BODY) == [
        '금번 유상증자(제3자배정)는 신규 공장 설비 투자 자금을 확보하기 위해 진행되는 사항입니다.',
        '본 유상증자로 발행되는 신주는 1년간 보호예수 할 예정입니다.',  # 줄바꿈은 공백 하나로
        '청약자의 청약주식수가 공모주식수를 초과하면 안분 배정합니다.',  # 공백 뒤 '다.'는 목록 기호
    ]


def test_find_terms_prefers_longer_and_ignores_parts():
    text = '유상증자 결정. 주식회사 가상소재의 보통주식 신주 발행가액은 기준주가에서 할인율을 적용. 자기주식취득 예정'
    found = sc.find_terms(text, TERMS)
    assert found == ['유상증자', '보통주', '신주', '발행가액', '기준주가', '할인율', '자기주식 취득']
    assert '증자' not in found  # '유상증자' 안의 '증자'
    assert '주식' not in found  # '주식회사', '보통주식', '자기주식취득' 안의 '주식'
    assert sc.find_terms('제3자 배정 아님. 일반 주식 거래', TERMS) == ['주식']


def test_find_terms_english_abbreviation_by_word():
    assert sc.find_terms('제1회 무기명식 CB 발행', TERMS) == ['전환사채']
    assert sc.find_terms('ABCB 코드', TERMS) == []  # 다른 영단어의 일부


def test_find_terms_spacing_does_not_cross_lines():
    assert sc.find_terms('자기주식 취득 예정', TERMS) == ['자기주식 취득']
    assert sc.find_terms('자기주식  취득 예정', TERMS) == ['자기주식 취득']  # 공백 여러 개
    assert sc.find_terms('5. 처분대상: 자기주식\n6. 취득일: 미정', TERMS) == ['주식']  # 목록 줄 경계는 넘지 않음


def test_load_terms_filters_chapter_and_abbreviations():
    terms_1 = {name for name, _ in sc.load_terms(1)}
    terms_3 = sc.load_terms(3)
    assert '상한가' in terms_1 and '유상증자' not in terms_1
    names = [name for name, _ in terms_3]
    assert '유상증자' in names and '상한가' in names
    assert names.count('전환사채') == 3  # 한글 용어 + 영문 'Convertible Bond' + 약어 'CB'
    assert sc.find_terms('CB 발행 결정', terms_3) == ['전환사채']
    assert sc.find_terms('Convertible Bond 발행 결정', terms_3) == ['전환사채']  # 영문 정식 명칭
    assert '코스피200' in sc.find_terms('KOSPI 200 편입', terms_3)  # 띄어쓰기가 있는 영문·약어


def row(no, corp, day, body=BODY, report_nm='주요사항보고서(유상증자결정)'):
    return {'rcept_no': no, 'corp_code': corp, 'corp_name': f'회사{corp}', 'report_nm': report_nm,
            'rcept_dt': day, 'body': body}


def test_select_candidates_one_per_company_latest_first():
    rows = [
        row('20261202000001', 'A', date(2026, 12, 2), report_nm='[기재정정]주요사항보고서(유상증자결정)'),
        row('20261201000001', 'A', date(2026, 12, 1)),
        row('20261130000001', 'B', date(2026, 11, 30), body='1. 증자방식 | 제3자배정증자'),  # 용어 부족
        row('20261129000001', 'A', date(2026, 11, 29)),
        row('20261128000001', 'C', date(2026, 11, 28)),
    ]
    out = sc.select_candidates(rows, TERMS)
    assert [c['rcept_no'] for c in out] == ['20261201000001', '20261128000001']
    first = out[0]
    assert first['url'] == sc.DART_URL.format('20261201000001')
    assert first['rcept_dt'] == '2026-12-01'
    assert first['term_count'] == len(first['terms']) >= sc.MIN_TERMS
    assert first['items'][0] == '1. 신주의 종류와 수: 보통주식 (주) 2,000,000'
    assert sc.select_candidates(rows, TERMS, limit=1)[0]['rcept_no'] == '20261201000001'


def test_default_since_is_five_years_back():
    assert sc.default_since(date(2026, 12, 3)) == date(2021, 12, 3)
    assert sc.default_since(date(2028, 2, 29)) == date(2023, 2, 28)


def test_build_candidate_rejects_amendment_and_few_terms():
    assert sc.build_candidate(row('1', 'A', date(2026, 12, 1),
                                  report_nm='[기재정정]주요사항보고서(유상증자결정)'), TERMS) is None
    assert sc.build_candidate(row('2', 'B', date(2026, 12, 1), body='1. 증자방식 | 제3자배정증자'), TERMS) is None
    cand = sc.build_candidate(row('3', 'C', '2026-12-01'), TERMS)
    assert cand['rcept_dt'] == '2026-12-01'  # 문자열 날짜는 그대로
    assert set(cand) == {'rcept_no', 'corp_name', 'report_nm', 'rcept_dt', 'url', 'terms', 'term_count', 'items', 'notes'}


def test_positive_int_rejects_zero_and_negative():
    assert sc.positive_int('5') == 5
    for bad in ('0', '-1'):
        try:
            sc.positive_int(bad)
        except sc.argparse.ArgumentTypeError:
            continue
        raise AssertionError(bad)


# ---------------------------------------------------------------- 하위 분류별 공시 (시가총액 순)

def test_subcategory_report_patterns():
    cases = {
        'capital': ['주요사항보고서(유상증자결정)', '주요사항보고서 (자기주식처분결정)', '주요사항보고서(감자결정)'],
        'finance': ['감사보고서제출'],
        'governance': ['주요사항보고서(회사합병결정)', '최대주주변경', '최대주주변경을수반하는주식양수도계약체결'],
        'notice': ['불성실공시법인지정', '불성실공시법인지정예고 (공시번복)', '조회공시요구(풍문또는보도)(감사의견 비적정설)'],
    }
    for kind, names in cases.items():
        assert all(sc.matches_kind(n, kind) for n in names), kind
    assert not sc.matches_kind('감사보고서제출(자회사의 주요경영사항)', 'finance')
    assert not sc.matches_kind('최대주주변경을수반하는주식담보제공계약체결', 'governance')
    assert not sc.matches_kind('불성실공시법인미지정 (지정유예)', 'notice')
    assert not sc.matches_kind('주요사항보고서(자기주식취득신탁계약체결결정)', 'capital')


def test_report_type_groups_exchange_reasons():
    assert sc.report_type('불성실공시법인지정예고 (공시번복)') == '불성실공시법인지정예고'
    assert sc.report_type('주요사항보고서(감자결정)') == '주요사항보고서(감자결정)'


def test_caps_from_csv_reads_latest_file(tmp_path):
    (tmp_path / '20261201.csv').write_text('srtnCd,mrktTotAmt\n005930,1\n', encoding='utf-8-sig')
    (tmp_path / '20261202.csv').write_text('basDt,srtnCd,itmsNm,mrktTotAmt\n20261202,5930,가,300\n'
                                           '20261202,000660,나,200\n20261202,123456,다,\n', encoding='utf-8-sig')
    caps, day = sc.caps_from_csv(tmp_path)
    assert day == '2026-12-02' and caps == {'005930': 300, '000660': 200}
    assert sc.caps_from_csv(tmp_path / 'none') == ({}, None)


def ranked_row(no, corp, stock, day, report_nm='주요사항보고서(유상증자결정)'):
    return {'rcept_no': no, 'corp_code': corp, 'corp_name': f'회사{corp}', 'stock_code': stock,
            'report_nm': report_nm, 'rcept_dt': day}


def test_rank_by_market_cap_drops_unlisted_and_keeps_latest_first():
    rows = [ranked_row('1', 'A', '000001', date(2026, 1, 1)), ranked_row('2', 'B', '000002', date(2026, 2, 1)),
            ranked_row('3', 'A', '000001', date(2026, 3, 1)), ranked_row('4', 'C', '999999', date(2026, 4, 1))]
    out = sc.rank_by_market_cap(rows, {'000001': 100, '000002': 500})
    assert [r['rcept_no'] for r in out] == ['2', '3', '1']
    assert out[0]['market_cap'] == 500


def test_select_ranked_spreads_report_types_then_fills():
    '''1차: 같은 보고서 종류 2건까지, 모자라면 2차로 채움. 결과는 시가총액 순, 회사당 1건'''
    rows = [dict(ranked_row(str(i), c, f'00000{i}', date(2026, 1, i), r), market_cap=100 - i)
            for i, (c, r) in enumerate([('A', '주요사항보고서(유상증자결정)'), ('B', '주요사항보고서(유상증자결정)'),
                                        ('C', '주요사항보고서(유상증자결정)'), ('D', '주요사항보고서(감자결정)'),
                                        ('A', '주요사항보고서(감자결정)')], start=1)]
    fetched = []

    def fetch(no):
        fetched.append(no)
        return BODY
    out = sc.select_ranked(rows, TERMS, fetch, limit=4, min_chars=0)
    assert [c['rcept_no'] for c in out] == ['1', '2', '3', '4']   # C(3번째 유상증자)는 2차에서 채움
    assert out[0]['market_cap'] == 99 and fetched.count('3') == 1   # 본문은 한 번만 가져옴
    assert [c['rcept_no'] for c in sc.select_ranked(rows, TERMS, fetch, limit=3, min_chars=0)] == ['1', '2', '4']


def test_select_ranked_skips_short_sources_and_single_type_has_no_cap():
    rows = [dict(ranked_row(str(i), c, f'00000{i}', date(2026, 1, i), '감사보고서제출'), market_cap=10 - i)
            for i, c in enumerate('ABC', start=1)]
    assert len(sc.select_ranked(rows, TERMS, lambda no: BODY, limit=3, min_chars=0)) == 3
    assert sc.select_ranked(rows, TERMS, lambda no: BODY, limit=3, min_chars=10_000) == []


def test_disclosure_source_fields_match_set_source_names():
    cand = sc.build_candidate(row('20261201000001', 'A', date(2026, 12, 1)), TERMS)
    out = sc.disclosure_source_fields(cand, '자본 변동')
    assert out['source_type'] == 'disclosure' and out['source_key'] == '20261201000001'
    assert out['title'] == cand['report_nm'] and out['publisher'] == cand['corp_name']
    assert out['published_at'] == '2026-12-01' and out['subcategory'] == '자본 변동'


# ---------------------------------------------------------------- 보도자료 (탑재 후 사용)

PRESS_BODY = '\n'.join([
    '금융위원회는 공매도 제도 개선 방안을 발표했다.',
    '앞으로 기관투자자와 개인투자자의 공매도 상환 기간을 같게 하고, 대차거래 정보를 공개한다.',
    '구분 | 기관 | 개인',
    '짧은 줄',
    '앞으로 기관투자자와 개인투자자의 공매도 상환 기간을 같게 하고, 대차거래 정보를 공개한다.',
])


def test_press_paragraphs_keep_sentences_only():
    out = sc.press_paragraphs(PRESS_BODY)
    assert out == ['앞으로 기관투자자와 개인투자자의 공매도 상환 기간을 같게 하고, 대차거래 정보를 공개한다.'] or \
        out[-1].startswith('앞으로')
    assert all(' | ' not in p and len(p) >= sc.PARAGRAPH_MIN_LEN for p in out)
    assert len(out) == len(set(out))


def test_press_subcategory_majority_then_first():
    subs = {'공매도': '매매·거래제도', '대차거래': '매매·거래제도', '기관투자자': '수급·투자 주체'}
    assert sc.press_subcategory(['기관투자자', '공매도', '대차거래'], subs) == '매매·거래제도'
    assert sc.press_subcategory(['기관투자자', '공매도'], subs) == '수급·투자 주체'
    assert sc.press_subcategory(['유상증자'], subs) is None


def test_build_press_candidate_fields():
    terms = [(t, sc.term_pattern(t)) for t in ['공매도', '기관투자자', '개인투자자', '대차거래']]
    subs = {'공매도': '매매·거래제도', '대차거래': '매매·거래제도', '기관투자자': '수급·투자 주체',
            '개인투자자': '수급·투자 주체'}
    row_ = {'source': 'fsc', 'source_key': '123', 'title': '공매도 제도 개선', 'publisher': '금융위원회',
            'published_at': date(2026, 11, 1), 'url': 'https://www.fsc.go.kr/x', 'body': PRESS_BODY}
    cand = sc.build_press_candidate(row_, terms, subs)
    assert cand['source_type'] == 'press' and cand['source_key'] == 'fsc:123'
    assert cand['published_at'] == '2026-11-01' and cand['subcategory'] in subs.values()
    assert cand['term_count'] >= sc.MIN_TERMS and cand['paragraphs']
    assert sc.build_press_candidate(dict(row_, body='짧은 줄'), terms, subs) is None


def test_press_sources_exclude_krx():
    assert 'krx' not in sc.PRESS_SOURCES
