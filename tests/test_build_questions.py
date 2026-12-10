'''실데이터 문항 생성기 jump_cause 테스트 (DB 접속 없음)'''
import importlib.util
import json
from types import SimpleNamespace
from pathlib import Path

import pandas as pd

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'build_questions.py'
spec = importlib.util.spec_from_file_location('build_questions', MODULE_PATH)
bq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bq)

CAL = pd.bdate_range('2024-01-01', '2024-04-30')
JUMP = SimpleNamespace(stock_code='000500', corp_name='가온전선', jump_date=pd.Timestamp('2024-02-15'),
                       prev_date=pd.Timestamp('2024-02-14'), daily_return=-0.1276, vol_120=0.0264,
                       cause_rcept_no='20240214000001')
GLOSSARY = ({'공시': 3, '주요사항보고서': 3}, {'공시 제도'})


def disclosures(rows):
    cols = ['rcept_no', 'report_nm', 'rcept_dt', 'rcept_time', 'risk_type', 'use', 'label_model', 'label_reviewed']
    d = pd.DataFrame(rows, columns=cols)
    d['rcept_dt'] = pd.to_datetime(d['rcept_dt'])
    return d


BASE = [
    ('20240214000001', '주요사항보고서(유상증자결정)', '2024-02-14', '17:25', '자금조달', 'risk', 'rule:keyword', False),
    ('20240205000002', '사업보고서 (2023.12)', '2024-02-05', '10:00', '해당 없음', 'distractor', 'rule:keyword', False),
    ('20240206000003', '[기재정정]사업보고서 (2023.12)', '2024-02-06', '10:00', '해당 없음', 'distractor', 'rule:keyword', False),
    ('20240220000004', '정기주주총회결과', '2024-02-20', '10:00', '해당 없음', 'distractor', 'rule:keyword', False),
    ('20240221000005', '감사보고서제출', '2024-02-21', '10:00', '해당 없음', 'distractor', 'rule:keyword', False),
    ('20240215000006', '최대주주등소유주식변동신고서', '2024-02-15', '11:00', '해당 없음', 'distractor', 'rule:keyword', False),  # 구간 안
    ('20240101000007', '동일인등출자계열회사와의상품ㆍ용역거래', '2024-01-02', '10:00', '해당 없음', 'distractor', 'rule:keyword', False),  # 20거래일 밖
]


def test_build_jump_cause():
    q, reason = bq.build_jump_cause(JUMP, disclosures(BASE), CAL)
    assert reason is None
    assert q['choices'][q['answer'] - 1] == '주요사항보고서(유상증자결정)'
    wrong = {c for i, c in enumerate(q['choices'], start=1) if i != q['answer']}
    # 정정 표시만 다른 사업보고서는 하나만, 구간 안·20거래일 밖 공시는 제외
    assert wrong == {'사업보고서 (2023.12)', '정기주주총회결과', '감사보고서제출'}
    assert q['question_key'] == 'R3-jump-000500-2024-02-15'
    assert '전 거래일 장 마감 후(17:25)' in q['explanation'] and '12.8% 내려' in q['explanation']
    # 차트: 급변일 뒤 20거래일까지, 앞쪽은 거래일 목록 처음(2024-01-01, 앞 33거래일)에서 잘림
    assert q['materials']['mark_date'] == '2024-02-15'
    assert q['materials']['base_date'] == '2024-03-14' and q['materials']['period_days'] == 54
    json.dumps(q, ensure_ascii=False)  # numpy 정수 등 JSON으로 저장할 수 없는 값이 없는지 확인
    assert q['evidence']['cause']['label_model'] == 'rule:keyword'
    errors, warnings = bq.check(q, GLOSSARY)
    assert errors == [] and '선택지에 숫자 포함' in warnings
    # 같은 입력이면 같은 문항 (시드 고정)
    assert bq.build_jump_cause(JUMP, disclosures(BASE), CAL)[0] == q


def test_too_few_distractors():
    q, reason = bq.build_jump_cause(JUMP, disclosures(BASE[:3]), CAL)
    assert q is None and '3건 미만' in reason


def test_check_catches_errors():
    q, _ = bq.build_jump_cause(JUMP, disclosures(BASE), CAL)
    bad = {**q, 'choices': q['choices'][:3] + [q['choices'][0]], 'prompt': q['prompt'].rstrip('?') + '이다.'}
    errors, _ = bq.check(bad, GLOSSARY)
    assert any('중복' in e for e in errors) and any('물음표' in e for e in errors) and any('~다' in e for e in errors)


def test_norm_title():
    assert bq.norm_title('[첨부정정]감사보고서제출') == bq.norm_title('감사보고서제출')
    assert bq.norm_title('[기재정정][첨부추가] 사업보고서 (2023.12)') == '사업보고서(2023.12)'
