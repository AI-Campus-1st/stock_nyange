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


# ---------- B형(닫힌 라벨) ----------

B_GLOSSARY = ({t: 3 for t in ['흑자전환', '적자전환', '영업손실', '유상증자', '주주배정', '제3자배정', '일반공모', '신주',
                              '지분 희석', '감자', '무상감자', '유상감자', '인적분할', '물적분할', '액면분할', '주식병합',
                              '권리락']} | {'상한가': 1, '하한가': 1, '가격제한폭': 1},
              {'재무·실적', '자본 변동', '주주·지배구조', '매매·거래제도'})


def b_question(qtype, row, cal=CAL):
    spec, _, facts = bq.LABEL_TYPES[qtype]
    case_key, c, reason = facts(row, cal)
    if c is None:
        return None, reason
    q = bq.label_question(spec, c)
    assert bq.check(q, B_GLOSSARY, fixed=True) == ([], [])
    json.dumps(q, ensure_ascii=False)
    return q, None


def answer_of(q):
    return q['choices'][q['answer'] - 1]


def test_profit_turn():
    row = {'year': 2024, 'stock_code': '000001', 'corp_name': '가나', 'revenue': [1e11, 1.2e11], 'op': [-3e9, 5e9]}
    q, _ = b_question('profit_turn', row)
    assert answer_of(q) == '흑자전환' and q['materials']['table']['rows'][1] == ['영업이익', -30, 50]
    assert b_question('profit_turn', {**row, 'op': [5e7, 5e9]}) == (None, '영업이익 절댓값 1억 원 미만')


RIGHTS_BODY = '''유상증자 결정
1. 신주의 종류와 수 | 보통주식 (주) | 2,000,000
3. 증자전 발행주식총수 (주) | 보통주식 (주) | 10,000,000
5. 증자방식 | {method}
8. 신주배정기준일 | {base}
9. 1주당 신주배정주식수 (주) | {per}
8. 제3자배정에 대한 정관의 근거 | {charter}'''
DISC = {'rcept_no': '20240101000001', 'corp_name': '가나', 'stock_code': '000001', 'rcept_dt': '2024-01-01'}


def test_rights_method():
    def run(method, base='-', per='-', charter='-'):
        body = RIGHTS_BODY.format(method=method, base=base, per=per, charter=charter)
        return b_question('rights_method', {**DISC, 'body': body})
    assert answer_of(run('주주배정증자', base='2024년 02월 01일', per='0.2')[0]) == '주주배정'
    assert answer_of(run('주주우선공모증자', base='2024년 02월 01일')[0]) == '주주우선공모'
    assert answer_of(run('일반공모증자')[0]) == '일반공모'
    q, _ = run('제3자배정증자', charter='정관 제10조')
    assert answer_of(q) == '제3자배정' and '제3자배정증자' not in json.dumps(q['materials'], ensure_ascii=False)
    assert '불일치' in run('제3자배정증자')[1]  # 자료 항목만으로 풀 수 없는 사례는 탈락


def test_rights_dilution():
    body = RIGHTS_BODY.format(method='일반공모증자', base='-', per='-', charter='-')
    q, _ = b_question('rights_dilution', {**DISC, 'body': body})
    assert answer_of(q) == '10% 이상 25% 미만' and '20.0%' in q['explanation']
    near = body.replace('2,000,000', '2,450,000')  # 24.5%: 25% 경계와 2%p 안
    assert '경계' in b_question('rights_dilution', {**DISC, 'body': near})[1]


REDUCTION_BODY = '''감자 결정
3. 감자전후 자본금 | 감자전 (원) | 감자후 (원)
5,000,000,000 | 1,000,000,000
5. 감자비율 | 보통주식 (%) | 80.00
7. 감자방법 | {method}
8. 감자사유 | {reason}'''


def test_reduction_type():
    def run(method, reason='결손금 보전'):
        return b_question('reduction_type', {**DISC, 'body': REDUCTION_BODY.format(method=method, reason=reason)})
    assert answer_of(run('무상균등감자')[0]) == '무상감자'
    assert answer_of(run('기명식 보통주 5주를 1주로 병합')[0]) == '무상감자'
    q, _ = run('강제 유상소각 유상소각대금 : 1주당 600원', '주주가치 제고')
    assert answer_of(q) == '유상감자' and ['주주에게 지급하는 1주당 대금', '600원'] in q['materials']['table']['rows']
    assert run('유상소각')[0] is None  # 지급 대금이 없으면 자료로 판정 불가
    assert run('자기주식 소각')[0] is None


SPLIT_BODY = '''분할 결정
1. 분할방법 | {kind} 방식으로 분할
6. 분할 후 존속회사 | 회사명 | 가나
재상장신청 여부 | {relist}
신주배정조건 | {alloc}'''


def test_split_type():
    def run(kind, relist, alloc='-'):
        return b_question('split_type', {**DISC, 'body': SPLIT_BODY.format(kind=kind, relist=relist, alloc=alloc)})
    assert answer_of(run('인적분할', '예', '주주 주식수 비례')[0]).startswith('인적분할, 신설회사 주식은 기존 주주')
    assert answer_of(run('단순·물적분할', '아니오')[0]).startswith('물적분할, 신설회사 주식은 존속회사')
    assert '조건과 맞지 않음' in run('인적분할', '아니오')[1]


def price_row(close, shares, **extra):
    return {'stock_code': '000001', 'corp_name': '가나', 'trade_date': CAL[60].date(), 'prev_date': CAL[59].date(),
            'prev_close': 10000, 'close': close, 'prev_shares': 1000, 'listed_shares': shares,
            'prev_volume': 100, 'volume': 500, **extra}


def test_adjust_event():
    q, _ = b_question('adjust_event', price_row(2000, 5000, kind='split'))
    assert answer_of(q) == '액면분할' and q['materials']['mark_date'] == str(CAL[60].date())
    assert answer_of(b_question('adjust_event', price_row(8500, 1000, kind='rights'))[0]) == '권리락'
    assert b_question('adjust_event', price_row(9800, 1000, kind='rights'))[0] is None  # 2% 하락은 차트로 구분 어려움
    gap = price_row(2000, 5000, kind='split', prev_date=CAL[57].date())  # 전 거래일 시세 없음(거래정지 뒤)
    assert b_question('adjust_event', gap) == (None, '전 거래일 시세 없음')


def test_limit_event():
    q, _ = b_question('limit_event', price_row(7010, 1000))
    assert answer_of(q) == '하한가' and q['question_key'].startswith('R1-limit-') and q['chapter_no'] == 1
    assert b_question('limit_event', price_row(13000, 1200))[0] is None  # 상장주식수 변화


def test_balance():
    qs = [{'case_key': f'k{i}', 'rule_version': 'v', 'answer': 1 if i < 30 else 2, 'question_key': f'q{i}'} for i in range(35)]
    picked = bq.balance(qs, per_label=10)
    assert sorted(q['answer'] for q in picked) == [1] * 10 + [2] * 5
    assert bq.balance(list(reversed(qs)), per_label=10) == picked  # 입력 순서와 관계없이 같은 선택


def test_jump_cause_explanation_has_no_causal_claim():
    '''해설은 같은 시기에 나온 공시라고만 적고 원인으로 단정하지 않음. 상승·하락 모두 확인 (T-15)'''
    for daily_return in (-0.1276, 0.1276):
        jump = SimpleNamespace(**{**vars(JUMP), 'daily_return': daily_return})
        q, _ = bq.build_jump_cause(jump, disclosures(BASE), CAL)
        assert q['evidence']['cause']['rcept_no'] == JUMP.cause_rcept_no
        assert '원인으로 단정할 수 없음' in q['explanation']
        rest = q['explanation'].replace('원인으로 단정할 수 없음', '')
        for phrase in ('원인', '때문', '인해', '영향으로', '탓'):
            assert phrase not in rest
