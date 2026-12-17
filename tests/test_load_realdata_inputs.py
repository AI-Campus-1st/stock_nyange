'''실데이터 문항 입력 적재 행 변환 테스트 (DB 접속 없음)'''
import importlib.util
from pathlib import Path

import pandas as pd

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'process' / 'load_realdata_inputs.py'
spec = importlib.util.spec_from_file_location('load_realdata_inputs', MODULE_PATH)
lri = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lri)


def test_label_rows_override_order(tmp_path):
    pd.DataFrame({'rcept_no': ['20240101000001', '20240101000002', '20240101000003', '20240101000004'], 'risk_type': ['해당 없음', None, None, '자금조달'],
                  'use': ['distractor', 'needs_body', 'unmatched', 'risk'], 'rule': ['a', 'b', 'c', 'd']}
                 ).to_csv(tmp_path / 'disclosure_rule_labels.csv', index=False)
    pd.DataFrame({'rcept_no': ['20240101000002'], 'risk_type': ['감사·회계'], 'use': ['risk'], 'rule': ['body:손익 적자']}
                 ).to_csv(tmp_path / 'disclosure_body_labels.csv', index=False)
    pd.DataFrame({'rcept_no': ['20240101000003', '20240101000004', '20240101000001'], 'risk_type': ['해당 없음', '', '지배구조'], 'use': ['no_distractor', '', 'risk'],
                  'reviewer': ['kim', '', '']}
                 ).to_csv(tmp_path / 'needs_body_review.csv', index=False)
    rows = {r[0]: r for r in lri.label_rows(tmp_path)}
    assert rows['20240101000001'][2:4] == ('distractor', 'rule:keyword')  # 검수자 없는 초안은 반영 안 함
    assert rows['20240101000002'][1:4] == ('감사·회계', 'risk', 'rule:body')
    assert rows['20240101000003'][3:] == ('human', 'v1', True, 'kim')  # 검수 결과가 마지막에 덮어씀
    assert rows['20240101000004'][2:4] == ('risk', 'rule:keyword')  # 검수 칸이 비어 있으면 규칙 라벨 유지


def test_jump_rows_join(tmp_path):
    pd.DataFrame({'stock_code': ['000660'], 'jump_date': ['2024-01-05'], 'prev_date': ['2024-01-04'], 'candidate_count': [1],
                  'cause_rcept_no': ['20240105000001'], 'usable_rule': [True]}).to_csv(tmp_path / 'price_jumps_candidates.csv', index=False)
    pd.DataFrame({'stock_code': ['000660'], 'jump_date': ['2024-01-05'], 'daily_return': [-0.081234567], 'vol_120': [0.0212345]}
                 ).to_csv(tmp_path / 'price_jumps_dates.csv', index=False)
    assert lri.jump_rows(tmp_path) == [('000660', '2024-01-05', -0.08123, 0.02123, '20240105000001', 1, True, lri.RULE_VERSION)]
