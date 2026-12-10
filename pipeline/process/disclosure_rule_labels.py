'''보고서명 키워드 규칙으로 공시 위험 유형 1차 판정 (LLM 분류 전 단계)

- 규칙: 2026-12-09 사용자 확정 키워드 (위험 유형 후보 + '검토' 45개 권장안). LLM 분류(6-1의 6단계 `classify_disclosures`)와
  사람 검수 전의 1차 판정이며, 결과는 `mart_disclosure_labels`가 아닌 파일로만 저장
- 판정 결과 `use` (급변일 원인 후보와 `jump_cause` 오답 보기 선정에 쓰는 구분)
  - `risk`: 위험 유형 공시. 원인 후보로 셈
  - `distractor`: 해당 없음. 오답 보기로 쓸 수 있음
  - `no_distractor`: 해당 없음이지만 주가를 움직일 수 있는 공시(실적·배당·공급계약 등). 오답 보기에서 뺌
  - `excluded`: 같은 사건의 후속 서류이거나 급변·보도의 결과로 나오는 공시. 원인 후보와 오답 보기 모두에서 뺌
  - `needs_body`: 보고서명만으로 정할 수 없어 본문(LLM) 판정이 필요
  - `unmatched`: 어느 키워드에도 걸리지 않음
- 적용 순서: RULES 위에서부터 처음 걸린 규칙 (위험 유형 → 본문 판정 → 후속·반응 → 오답 제외 → 해당 없음)
  - 예: '사업보고서제출기한연장신고서'는 '사업보고서'(해당 없음)보다 감사·회계가 먼저 걸림
- 비교 전에 제목의 공백과 앞머리([기재정정]·[첨부정정]·[발행조건확정] 등)를 제거
- 감사보고서(`audit` 규칙): `raw_audit_opinions`의 당기 감사의견으로 판정. 적정이면 해당 없음(distractor),
  한정·부적정·의견거절이 하나라도 있으면 감사·회계(risk), 의견이 없거나 확인 불가면 needs_body
- 결과: `data/processed/disclosure_rule_labels.csv` (`rcept_no`, `risk_type`, `use`, `rule`, git 미포함)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/disclosure_rule_labels.py`
- 본문 판정 (`--body`, LLM 미사용): `price_jumps.py --link`가 남긴 대상(`body_targets.csv`, 급변일 구간의 needs_body 공시)만
  - 본문: `raw_disclosures.body`가 있으면 사용, 없으면(거래소 공시) KIND 공시 뷰어에서 받아 `data/raw/kind/bodies/`에 보관
  - 손익구조 변동(`매출액또는손익구조`): 당해 연도 영업이익 또는 당기순이익이 음수(적자 전환·지속)면 감사·회계 risk, 아니면 no_distractor
  - 자기주식처분결정: 처분목적이 자금 조달·교환사채 발행이면 자금조달 risk, 임직원 보상·교환청구 교부면 no_distractor
  - 그 밖(기타경영사항, 투자판단관련주요경영사항 등)과 규칙으로 정하지 못한 공시는 사람 검수 목록으로 내보냄
  - 결과: `disclosure_body_labels.csv`(판정된 공시), `needs_body_review.csv`(검수 목록: 제목, 본문 앞부분, 빈 검수 칸)
'''
import argparse
import time
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
OUT_PATH = ROOT / 'data' / 'processed' / 'disclosure_rule_labels.csv'
BODY_TARGETS_PATH = ROOT / 'data' / 'processed' / 'body_targets.csv'
BODY_LABELS_PATH = ROOT / 'data' / 'processed' / 'disclosure_body_labels.csv'
REVIEW_PATH = ROOT / 'data' / 'processed' / 'needs_body_review.csv'
TIMES_PATH = ROOT / 'data' / 'processed' / 'disclosure_times.csv'
BODY_CACHE_DIR = ROOT / 'data' / 'raw' / 'kind' / 'bodies'
KIND_INTERVAL = 1.0  # KIND 요청 간격(초)

NONE = '해당 없음'

# (정규식, 위험 유형, use). 위에서부터 처음 걸린 규칙을 적용
RULES = [
    # 부정적 처분의 효력 정지(집행정지 인용)는 위험 해제라 위험 유형으로 보지 않음 (영업정지 규칙보다 먼저)
    ('영업정지.*(집행정지|인용)|(집행정지|인용).*영업정지', NONE, 'no_distractor'),
    # 위험 유형: 자금조달
    ('유상증자결정', '자금조달', 'risk'),
    ('전환사채권발행결정', '자금조달', 'risk'),
    ('신주인수권부사채권발행결정', '자금조달', 'risk'),
    ('교환사채권발행결정', '자금조달', 'risk'),
    ('자본으로인정되는채무증권발행결정', '자금조달', 'risk'),
    ('상각형조건부자본증권발행결정', '자금조달', 'risk'),
    ('자기전환사채매도결정', '자금조달', 'risk'),
    ('단기차입금증가결정', '자금조달', 'risk'),
    ('사채원리금미지급발생', '자금조달', 'risk'),
    ('대출원리금연체사실발생', '자금조달', 'risk'),
    ('부도발생', '자금조달', 'risk'),
    ('채권은행등의관리절차개시', '자금조달', 'risk'),
    ('기한의이익상실', '자금조달', 'risk'),
    ('감자결정', '자금조달', 'risk'),
    ('신주인수권행사(?!가액)', '자금조달', 'risk'),  # '신주인수권행사가액의조정'은 가액 조정(해당 없음)
    ('전환청구권행사', '자금조달', 'risk'),
    # 위험 유형: 감사·회계
    ('반기검토의견부적정', '감사·회계', 'risk'),
    ('자본잠식', '감사·회계', 'risk'),
    ('매출액50억원미만', '감사·회계', 'risk'),
    ('매출액미달사실발생', '감사·회계', 'risk'),
    ('회계처리기준위반', '감사·회계', 'risk'),
    ('관리종목지정', '감사·회계', 'risk'),
    ('감사전재무제표기한내미제출', '감사·회계', 'risk'),
    ('사업보고서제출기한연장', '감사·회계', 'risk'),
    ('손상차손', '감사·회계', 'risk'),
    ('파생상품거래손실발생', '감사·회계', 'risk'),
    # 위험 유형: 지배구조
    ('최대주주변경', '지배구조', 'risk'),
    ('경영권변경등에관한계약', '지배구조', 'risk'),
    ('주요주주변경', '지배구조', 'risk'),
    ('대표이사.*변경', '지배구조', 'risk'),
    ('대표집행임원변경', '지배구조', 'risk'),
    ('회사합병결정', '지배구조', 'risk'),
    ('회사분할결정', '지배구조', 'risk'),
    ('회사분할합병결정', '지배구조', 'risk'),
    ('주식교환ㆍ이전결정', '지배구조', 'risk'),
    ('공개매수', '지배구조', 'risk'),
    ('횡령ㆍ배임', '지배구조', 'risk'),
    ('상장폐지승인을위한의안상정', '지배구조', 'risk'),
    # 위험 유형: 영업·법적
    ('소송등의', '영업·법적', 'risk'),
    ('증권관련집단소송', '영업·법적', 'risk'),
    ('영업정지', '영업·법적', 'risk'),
    ('생산중단', '영업·법적', 'risk'),
    ('거래처와의거래중단', '영업·법적', 'risk'),
    ('단일판매ㆍ공급계약해지', '영업·법적', 'risk'),
    ('벌금등의부과', '영업·법적', 'risk'),
    ('중대재해', '영업·법적', 'risk'),
    ('재해발생', '영업·법적', 'risk'),
    ('회생절차', '영업·법적', 'risk'),
    ('파산', '영업·법적', 'risk'),
    ('해산사유발생', '영업·법적', 'risk'),
    ('불성실공시법인지정', '영업·법적', 'risk'),
    ('상장적격성실질심사', '영업·법적', 'risk'),
    ('상장폐지결정', '영업·법적', 'risk'),
    # 본문 판정
    ('감사보고서제출', '', 'audit'),
    ('^감사보고서|^연결감사보고서', '', 'audit'),
    ('매출액또는손익구조', '', 'needs_body'),  # 적자 전환·지속이면 감사·회계, 그 밖이면 오답 제외
    ('자기주식처분결정', '', 'needs_body'),  # 자금 조달 목적이면 자금조달, 보상 등이면 오답 제외
    ('기타경영사항', '', 'needs_body'),
    ('투자판단관련주요경영사항', '', 'needs_body'),
    ('기타시장안내', '', 'needs_body'),
    # 후속·반응 공시: 원인 후보와 오답 모두 제외
    ('유상증자최종발행가액확정', NONE, 'excluded'),
    ('유상증자1차발행가액결정', NONE, 'excluded'),
    ('유상증자신주발행가액', NONE, 'excluded'),
    ('유상증자또는주식관련사채등의(발행|청약)결과', NONE, 'excluded'),
    ('투자설명서', NONE, 'excluded'),
    ('증권신고서', NONE, 'excluded'),
    ('조회공시요구', NONE, 'excluded'),
    ('풍문또는보도에대한해명', NONE, 'excluded'),
    ('투자유의안내', NONE, 'excluded'),
    ('주권매매거래정지', NONE, 'excluded'),
    # 해당 없음, 오답 보기에서 뺌 (주가를 움직일 수 있는 비위험 공시)
    ('영업\\(잠정\\)실적', NONE, 'no_distractor'),
    ('현금ㆍ현물배당', NONE, 'no_distractor'),
    ('단일판매ㆍ공급계약체결', NONE, 'no_distractor'),
    ('자기주식취득(?!결과)', NONE, 'no_distractor'),  # 취득 결과 보고서는 아래 해당 없음
    ('타법인주식및출자증권(취득|처분|양수|양도)결정', NONE, 'no_distractor'),
    ('주식소각결정', NONE, 'no_distractor'),
    ('기업가치제고계획', NONE, 'no_distractor'),
    ('유형자산(양수|양도|취득|처분)결정', NONE, 'no_distractor'),
    ('신규시설투자', NONE, 'no_distractor'),
    ('영업양수결정', NONE, 'no_distractor'),
    ('영업양도결정', NONE, 'no_distractor'),
    ('주식(병합|분할)결정', NONE, 'no_distractor'),
    # 해당 없음, 오답 보기로 쓸 수 있음
    ('분기보고서', NONE, 'distractor'),
    ('반기보고서', NONE, 'distractor'),
    ('사업보고서', NONE, 'distractor'),
    ('임원ㆍ주요주주특정증권등', NONE, 'distractor'),
    ('주식등의대량보유상황보고서', NONE, 'distractor'),
    ('최대주주등소유주식변동신고서', NONE, 'distractor'),
    ('의결권대리행사권유', NONE, 'distractor'),
    ('주주총회소집', NONE, 'distractor'),
    ('주주총회결과', NONE, 'distractor'),
    ('주주명부폐쇄', NONE, 'distractor'),
    ('기업설명회', NONE, 'distractor'),
    ('결산실적공시예고', NONE, 'distractor'),
    ('기업지배구조보고서공시', NONE, 'distractor'),
    ('지속가능경영보고서', NONE, 'distractor'),
    ('공정거래자율준수프로그램', NONE, 'distractor'),
    ('정보보호현황', NONE, 'distractor'),
    ('이사회의성별구성', NONE, 'distractor'),
    ('가족친화인증', NONE, 'distractor'),
    ('독립이사의선임', NONE, 'distractor'),
    ('주식매수선택권부여', NONE, 'distractor'),
    ('대규모기업집단현황공시', NONE, 'distractor'),
    ('특수관계인', NONE, 'distractor'),
    ('계열금융회사', NONE, 'distractor'),
    ('동일인등출자계열회사', NONE, 'distractor'),
    ('증권발행실적보고서', NONE, 'distractor'),
    ('일괄신고추가서류', NONE, 'distractor'),
    ('권리락', NONE, 'distractor'),
    ('배당락', NONE, 'distractor'),
    ('주주총회집중일개최사유신고', NONE, 'distractor'),
    ('증권발행결과', NONE, 'distractor'),
    ('(처분|취득)결과보고서|신탁계약해지결과보고서|취득상황보고서', NONE, 'distractor'),
    ('합병등종료보고서', NONE, 'distractor'),
    ('본점소재지변경', NONE, 'distractor'),
    ('전환가액', NONE, 'distractor'),
    ('타인(에대한|을위한)(채무보증|담보제공)결정', NONE, 'distractor'),
    ('금전대여결정', NONE, 'distractor'),
    ('지주회사의자회사편입', NONE, 'distractor'),
    ('자산재평가', NONE, 'distractor'),
    ('외부감사인선임', NONE, 'distractor'),
    ('소속부변경', NONE, 'distractor'),
    ('사채취득', NONE, 'distractor'),
]
COMPILED = [(re.compile(p), t, u, p) for p, t, u in RULES]
SEVERE_OPINIONS = {'한정', '부적정', '의견거절'}


def norm_title(report_nm):
    '''공백과 앞머리 [기재정정] 등 제거'''
    return re.sub(r'^\[[^\]]*\]', '', re.sub(r'\s+', '', str(report_nm)))


def label_title(report_nm):
    '''보고서명 하나를 (위험 유형, use, 규칙)으로 판정'''
    title = norm_title(report_nm)
    for pattern, risk_type, use, raw in COMPILED:
        if pattern.search(title):
            return risk_type, use, raw
    return '', 'unmatched', ''


def audit_year(rcept_dt):
    '''감사보고서 접수일 -> 대상 사업연도

    shortcut: 상반기 접수는 전년, 하반기 접수는 그해 사업연도로 봄. 12월 결산이 아닌 회사의 연초 제출은 틀릴 수 있어 비중이 커지면 결산월로 계산
    '''
    return rcept_dt.year - 1 if rcept_dt.month <= 6 else rcept_dt.year


def resolve_audit(rows, opinions):
    '''audit 규칙 행을 감사의견으로 판정. rows: rcept_no, corp_code, rcept_dt / opinions: corp_code, bsns_year, opinion_group'''
    groups = opinions.groupby(['corp_code', 'bsns_year'])['opinion_group'].apply(set).to_dict()
    out = []
    for r in rows.itertuples(index=False):
        found = groups.get((r.corp_code, audit_year(pd.Timestamp(r.rcept_dt))), set())
        if found & SEVERE_OPINIONS:
            out.append(('감사·회계', 'risk'))
        elif '적정' in found:
            out.append((NONE, 'distractor'))
        else:
            out.append(('', 'needs_body'))
    return out


def label_all(disclosures, opinions):
    '''disclosures: rcept_no, corp_code, rcept_dt, report_nm -> 판정 표'''
    by_name = {n: label_title(n) for n in disclosures['report_nm'].unique()}  # 같은 보고서명은 한 번만 판정
    labels = pd.DataFrame([by_name[n] for n in disclosures['report_nm']], columns=['risk_type', 'use', 'rule'])
    df = pd.concat([disclosures[['rcept_no', 'corp_code', 'rcept_dt']].reset_index(drop=True), labels], axis=1)
    audit = df['use'] == 'audit'
    if audit.any():
        df.loc[audit, ['risk_type', 'use']] = resolve_audit(df[audit], opinions)
    return df[['rcept_no', 'risk_type', 'use', 'rule']]


NUMBER = r'(-?[\d,]+(?:\.\d+)?)'
FUND_PURPOSE = re.compile(r'교환사채.*발행|발행.*교환사채|자금|재원|운영|재무구조|유동성')
PAY_PURPOSE = re.compile(r'임직원|직원|상여|보상|성과|우리사주|주식매수선택권|스톡옵션|양도제한|장려금|사외이사|교환청구|교환권|임금|단주')


def current_profit(text, item):
    '''손익구조 변동 표에서 항목의 당해 연도 값 (예: "- 영업이익 1,485,848,917 1,117,119,054 ...")'''
    found = re.search(rf'-\s*{item}\s+{NUMBER}', text)
    return float(found.group(1).replace(',', '')) if found else None


def judge_body(rule, text):
    '''본문 규칙 판정 -> (위험 유형, use, 규칙 이름). 정하지 못하면 None'''
    if not text:
        return None
    if rule == '매출액또는손익구조':
        values = [current_profit(text, item) for item in ('영업이익', '당기순이익')]
        if all(v is None for v in values):
            return None
        if any(v is not None and v < 0 for v in values):
            return '감사·회계', 'risk', 'body:손익 적자'
        return NONE, 'no_distractor', 'body:손익 흑자'
    if rule == '자기주식처분결정':
        found = re.search(r'처분\s*목적\s*(.*?)\s*\d+\.\s*처분\s*방법', text)
        if not found:
            return None
        purpose = found.group(1)
        if PAY_PURPOSE.search(purpose):  # 보상·교환청구 교부를 먼저 봄 ('교환사채 교환청구'가 조달로 잡히지 않게)
            return NONE, 'no_distractor', 'body:처분목적 보상·교부'
        if FUND_PURPOSE.search(purpose):
            return '자금조달', 'risk', 'body:처분목적 조달'
    return None


def fetch_kind_body(session, acpt_no, cache_dir=BODY_CACHE_DIR):
    '''KIND 본문 (보관 파일이 있으면 재사용)'''
    import kind_managed_disclosures as kmd
    path = cache_dir / f'{acpt_no}.txt'
    if path.exists():
        return path.read_text(encoding='utf-8')
    text = kmd.fetch_body_text(session, acpt_no)
    time.sleep(KIND_INTERVAL)
    if text:
        cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    return text


REVIEW_COLUMNS = ['rcept_no', 'stock_code', 'corp_name', 'rcept_dt', 'report_nm', 'body_excerpt', 'risk_type', 'use', 'note', 'reviewer']
REVIEW_INPUTS = ['risk_type', 'use', 'note', 'reviewer']  # 사람이 채우는 칸


def keep_review_input(review, old_path=REVIEW_PATH):
    '''검수 목록을 다시 만들 때 기존 파일에서 같은 공시의 검수 칸을 옮겨 옴 (검수 내용 보존)'''
    if not old_path.exists():
        return review
    old = pd.read_csv(old_path, dtype=str).reindex(columns=['rcept_no'] + REVIEW_INPUTS)
    if not old['rcept_no'].str.fullmatch(r'\d{14}').all():  # 깨진 번호로 맞추면 검수 내용이 모두 지워짐
        raise ValueError(f'{old_path}의 rcept_no가 14자리 숫자가 아님. Excel로 저장하면 공시번호가 지수 표기(2.02E+13)로 바뀌므로 메모장 등 텍스트 편집기로 수정')
    old = old.set_index('rcept_no')
    review = review.set_index('rcept_no')
    for col in REVIEW_INPUTS:
        review[col] = old[col].reindex(review.index).fillna('')
    return review.reset_index()


def run_body():
    '''급변일 구간 needs_body 공시를 본문 규칙으로 판정하고, 남은 공시를 검수 목록으로 저장'''
    import load_raw
    import requests
    targets = pd.read_csv(BODY_TARGETS_PATH, dtype=str)
    acpt = dict(pd.read_csv(TIMES_PATH, dtype=str)[['rcept_no', 'acpt_no']].dropna().values)
    with load_raw.connect() as conn:
        conn.read_only = True
        rows = pd.DataFrame(conn.execute(
            'SELECT rcept_no, stock_code, corp_name, rcept_dt, report_nm, body FROM raw_disclosures WHERE rcept_no = ANY(%s)',
            (list(targets['rcept_no']),)).fetchall(), columns=['rcept_no', 'stock_code', 'corp_name', 'rcept_dt', 'report_nm', 'body'])
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0'
    judged, review = [], []
    for r in rows.itertuples(index=False):
        has_body = isinstance(r.body, str) and r.body.strip()  # 본문이 없으면 pandas가 NaN(float)으로 채움
        text = r.body if has_body else (fetch_kind_body(session, acpt[r.rcept_no]) if r.rcept_no in acpt else None)
        rule = label_title(r.report_nm)[2]
        result = judge_body(rule, text)
        if result:
            judged.append((r.rcept_no, *result))
        else:
            excerpt = re.sub(r'\s+', ' ', text or '')
            start = excerpt.find('1. 제목')
            review.append({'rcept_no': r.rcept_no, 'stock_code': r.stock_code, 'corp_name': r.corp_name, 'rcept_dt': r.rcept_dt,
                           'report_nm': r.report_nm, 'body_excerpt': excerpt[max(start, 0):max(start, 0) + 400],
                           'risk_type': '', 'use': '', 'note': '', 'reviewer': ''})
    pd.DataFrame(judged, columns=['rcept_no', 'risk_type', 'use', 'rule']).to_csv(BODY_LABELS_PATH, index=False, encoding='utf-8-sig')
    review = keep_review_input(pd.DataFrame(review, columns=REVIEW_COLUMNS))
    review.to_csv(REVIEW_PATH, index=False, encoding='utf-8-sig')
    print(f'본문 판정 대상 {len(rows):,}건: 규칙 판정 {len(judged):,}건 -> {BODY_LABELS_PATH}, 검수 목록 {len(review):,}건 -> {REVIEW_PATH}')
    print(pd.DataFrame(judged, columns=['rcept_no', 'risk_type', 'use', 'rule'])['rule'].value_counts().to_dict())


def load_inputs():
    import load_raw
    with load_raw.connect() as conn:
        conn.read_only = True
        disclosures = pd.DataFrame(conn.execute('SELECT rcept_no, corp_code, rcept_dt, report_nm FROM raw_disclosures').fetchall(),
                                   columns=['rcept_no', 'corp_code', 'rcept_dt', 'report_nm'])
        # 당기 의견만 (term이 비어 있는 행은 기수 표기가 없는 응답이라 함께 사용)
        opinions = pd.DataFrame(conn.execute(
            "SELECT corp_code, bsns_year, opinion_group FROM raw_audit_opinions WHERE term = '당기' OR term IS NULL").fetchall(),
            columns=['corp_code', 'bsns_year', 'opinion_group'])
    return disclosures, opinions


def run(out_path=OUT_PATH):
    labels = label_all(*load_inputs())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    labels.to_csv(out_path, index=False, encoding='utf-8-sig')
    print(f'저장: {out_path} ({len(labels):,}건)')
    print(labels.groupby(['use', 'risk_type']).size().to_string())
    return labels


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='보고서명 키워드 규칙 판정 / 급변일 구간 본문 판정')
    parser.add_argument('--body', action='store_true', help='보고서명 판정 대신 본문 판정 실행 (price_jumps.py --link 이후)')
    if parser.parse_args().body:
        run_body()
    else:
        run()
