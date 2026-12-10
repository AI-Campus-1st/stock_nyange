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
    # 영업정지 집행정지 인용은 위험 해제
    assert drl.label_title('기타경영사항(자율공시)(철근.콘크리트공사업 영업정지 8개월에 대한 집행정지 인용 결정)')[:2] == ('해당 없음', 'no_distractor')
    assert drl.label_title('영업정지')[1] == 'risk'


PNL = ('2. 매출액 또는 손익구조 변동내용(단위:천원) 당해사업연도 직전사업연도 증감금액 증감비율(%) '
       '- 매출액(재화의 판매 및 용역의 제공에 따른 수익액에 한함) 9,016,824,391 7,606,224,079 1,410,600,312 18.5 '
       '- 영업이익 {op} 108,918,119 1 1 - 법인세비용차감전계속사업이익 1 1 1 1 - 당기순이익 {net} -230,018,635 1 흑자전환')


def test_judge_body_profit():
    assert drl.judge_body('매출액또는손익구조', PNL.format(op='1,417,968,550', net='531,358,018'))[:2] == ('해당 없음', 'no_distractor')
    assert drl.judge_body('매출액또는손익구조', PNL.format(op='-12,000', net='531,358,018'))[:2] == ('감사·회계', 'risk')
    assert drl.judge_body('매출액또는손익구조', '표가 없는 본문') is None


def test_judge_body_treasury_purpose():
    body = '4. 처분예정기간 시작일 2022.05.02 5. 처분목적 {p} 6. 처분방법 시장을 통한 매도(주) -'
    assert drl.judge_body('자기주식처분결정', body.format(p='직원에 대한 상여금 지급'))[1] == 'no_distractor'
    assert drl.judge_body('자기주식처분결정', body.format(p='교환사채 발행에 따른 교환대상 주식'))[:2] == ('자금조달', 'risk')
    assert drl.judge_body('자기주식처분결정', body.format(p='교환사채 교환청구에 따른 자기주식 교부'))[1] == 'no_distractor'
    assert drl.judge_body('자기주식처분결정', body.format(p='운영자금 확보'))[1] == 'risk'
    assert drl.judge_body('자기주식처분결정', body.format(p='주주가치 제고')) is None
    assert drl.judge_body('기타경영사항', '1. 제목 전자투표제 도입') is None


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


def test_keep_review_input(tmp_path):
    old = tmp_path / 'review.csv'
    pd.DataFrame({'rcept_no': ['20240101000001', '20240101000009'], 'risk_type': ['지배구조', '해당 없음'], 'use': ['risk', 'distractor'],
                  'note': ['최대주주 변경', ''], 'reviewer': ['kim', '']}).to_csv(old, index=False)
    new = pd.DataFrame([{c: '' for c in drl.REVIEW_COLUMNS} | {'rcept_no': no} for no in ['20240101000001', '20240101000002']])
    out = drl.keep_review_input(new, old).set_index('rcept_no')
    assert tuple(out.loc['20240101000001', ['risk_type', 'use', 'note', 'reviewer']]) == ('지배구조', 'risk', '최대주주 변경', 'kim')
    assert out.loc['20240101000002', 'use'] == ''  # 새 공시는 빈 칸
    assert '20240101000009' not in out.index  # 목록에서 빠진 공시는 제거


def test_keep_review_input_rejects_excel_numbers(tmp_path):
    import pytest
    old = tmp_path / 'review.csv'
    pd.DataFrame({'rcept_no': ['2.02402E+13'], 'risk_type': [''], 'use': [''], 'note': [''], 'reviewer': ['']}).to_csv(old, index=False)
    with pytest.raises(ValueError):
        drl.keep_review_input(pd.DataFrame(columns=drl.REVIEW_COLUMNS), old)
