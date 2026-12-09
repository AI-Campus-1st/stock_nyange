'''KIND 접수 시각과 DART 접수번호 대응 테스트 (네트워크·DB 접속 없이)'''
import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
spec = importlib.util.spec_from_file_location('kind_disclosure_times', ROOT / 'pipeline' / 'collect' / 'kind_disclosure_times.py')
kdt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kdt)


def test_match_rules():
    kind = pd.DataFrame([
        ['005930', '2024-03-07', '20240306000004', '2024-03-06 07:44', '연결재무제표기준영업(잠정)실적(공정공시)'],
        ['005930', '2024-03-07', '20240306000822', '2024-03-06 16:37', '증권신고서(채무증권)'],
        ['005930', '2024-03-07', '20240306000817', '2024-03-06 16:36', '증권신고서(채무증권)'],
        ['005930', '2024-03-07', '', '', ''],  # 결과 0건 구간 표시 행
    ], columns=kdt.RAW_COLUMNS)
    dart = pd.DataFrame([
        ['20240306800004', '005930', '2024-03-06', '연결재무제표기준영업(잠정)실적(공정공시)'],
        ['20240306000543', '005930', '2024-03-06', '[기재정정]증권신고서(채무증권)'],
        ['20240306000550', '005930', '2024-03-06', '[발행조건확정]증권신고서 (채무증권)'],
        ['20240306000999', '005930', '2024-03-06', '주주총회소집공고'],
    ], columns=['rcept_no', 'stock_code', 'rcept_dt', 'report_nm'])
    dart['rcept_dt'] = pd.to_datetime(dart['rcept_dt'])
    out = kdt.match(kind, dart).set_index('rcept_no')
    assert out.loc['20240306800004', 'match_rule'] == 'exchange'
    assert out.loc['20240306800004', 'rcept_time'] == '07:44'
    # 같은 날 같은 제목 2건은 번호 순서대로 짝지음 (작은 번호끼리)
    assert out.loc['20240306000543', 'acpt_no'] == '20240306000817'
    assert out.loc['20240306000550', 'acpt_no'] == '20240306000822'
    assert out.loc['20240306000550', 'match_rule'] == 'title'
    assert out.loc['20240306000999', 'match_rule'] == ''  # KIND에 없으면 대응 없음
    assert pd.isna(out.loc['20240306000999', 'rcept_time'])


def test_norm_title_dart_kind_forms():
    assert kdt.norm_title('주요사항보고서(자기주식처분결정)') == kdt.norm_title('자기주식 처분 결정')
    assert kdt.norm_title('[기재정정]주요사항보고서(유상증자결정)') == kdt.norm_title('유상증자결정')
    assert kdt.norm_title('사업보고서 (2021.12)') == kdt.norm_title('사업보고서(일반법인)')
    assert kdt.norm_title('투자설명서(일괄신고)') == kdt.norm_title('투자설명서[일괄신고-사채]')
    assert kdt.norm_title('영업정지') != kdt.norm_title('매매거래정지 및 정지해제(중요내용공시)')


def test_direct_filing_number_not_matched_by_number():
    # DART 직접 제출 공시 번호가 우연히 다른 공시의 KIND 번호와 같아도 번호로 짝짓지 않음
    kind = pd.DataFrame([
        ['000660', '2024-03-07', '20240306000543', '2024-03-06 16:00', '단일판매ㆍ공급계약체결'],
    ], columns=kdt.RAW_COLUMNS)
    dart = pd.DataFrame([
        ['20240306000543', '000660', '2024-03-06', '주식등의대량보유상황보고서(일반)'],
    ], columns=['rcept_no', 'stock_code', 'rcept_dt', 'report_nm'])
    dart['rcept_dt'] = pd.to_datetime(dart['rcept_dt'])
    out = kdt.match(kind, dart)
    assert out.iloc[0]['match_rule'] == ''
