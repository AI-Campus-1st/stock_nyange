'''보고서명 키워드 규칙 판정 테스트'''
import importlib.util
from pathlib import Path

import pandas as pd

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'disclosure_rule_labels.py'
spec = importlib.util.spec_from_file_location('disclosure_rule_labels', MODULE_PATH)
drl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drl)


def test_label_title_examples():
    assert drl.label_title('주요사항보고서(유상증자결정)')[:2] == ('자금조달', 'risk')
    assert drl.label_title('[기재정정]주요사항보고서 (회사합병결정)')[:2] == ('지배구조', 'risk')
    assert drl.label_title('대표이사(대표집행임원)변경(안내공시)')[:2] == ('지배구조', 'risk')
    # 위험 유형이 해당 없음보다 먼저
    assert drl.label_title('사업보고서제출기한연장신고서')[:2] == ('감사·회계', 'risk')
    assert drl.label_title('사업보고서 (2025.12)')[:2] == ('해당 없음', 'distractor')
    # 신주인수권 행사(희석)와 행사가액 조정은 다르게
    assert drl.label_title('신주인수권행사')[1] == 'risk'
    assert drl.label_title('전환가액ㆍ신주인수권행사가액ㆍ교환가액의조정')[1] == 'distractor'
    # 후속·반응 공시, 오답 제외, 본문 판정
    assert drl.label_title('투자설명서(일괄신고)')[1] == 'excluded'
    assert drl.label_title('조회공시요구(현저한시황변동)')[1] == 'excluded'
    assert drl.label_title('연결재무제표기준영업(잠정)실적(공정공시)')[1] == 'no_distractor'
    assert drl.label_title('자기주식취득결과보고서')[1] == 'distractor'
    assert drl.label_title('주요사항보고서(자기주식취득결정)')[1] == 'no_distractor'
    assert drl.label_title('매출액또는손익구조30%(대규모법인은15%)이상변경')[1] == 'needs_body'
    assert drl.label_title('감사보고서제출')[1] == 'audit'
    assert drl.label_title('아무 데도 없는 제목')[1] == 'unmatched'


def test_audit_resolution():
    disclosures = pd.DataFrame({
        'rcept_no': ['1', '2', '3'], 'corp_code': ['A', 'B', 'C'],
        'rcept_dt': pd.to_datetime(['2024-03-10', '2024-03-12', '2024-03-15']),
        'report_nm': ['감사보고서제출'] * 3,
    })
    opinions = pd.DataFrame({'corp_code': ['A', 'B', 'B'], 'bsns_year': [2023, 2023, 2023],
                             'opinion_group': ['적정', '적정', '의견거절']})
    out = drl.label_all(disclosures, opinions).set_index('rcept_no')
    assert out.loc['1', 'use'] == 'distractor'
    assert (out.loc['2', 'risk_type'], out.loc['2', 'use']) == ('감사·회계', 'risk')  # 하나라도 비적정이면 위험
    assert out.loc['3', 'use'] == 'needs_body'  # 감사의견 없음
