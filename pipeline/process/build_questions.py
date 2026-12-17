'''실데이터 도전 문항 자동 생성·자동 검사·적재 (docs/tech_spec.md 6-7, Issue #358)

- 공통 틀: 유형마다 사례 → 사실 → 정답 → 오답 → 자료 → 검사 순서로 문항 1개를 만듦
  - 자료에는 정답을 정한 항목을 넣지 않고, 정답의 근거가 되는 항목만 넣음
  - 자동 검사(`check`)와 적재(`load`)는 모든 유형이 같음
- D형(사건-근거 맞추기) `jump_cause`: 3장 주가 급변일에 발표된 공시 고르기
  - 사례: `mart_price_jumps`의 `usable = TRUE` 급변일 (`price_jumps.py`, `load_realdata_inputs.py`로 적재)
  - 정답: 원인 후보 공시(`cause_rcept_no`)의 보고서명
  - 오답: 같은 종목의 급변일 전후 20거래일 안 `use_type = 'distractor'` 공시 3건 (원인 후보 구간 밖)
    - 정정 표시(`[기재정정]` 등)를 뗀 보고서명이 같으면 하나만, 정답과 같은 보고서명은 제외
    - 3건을 고르는 순서와 정답 위치는 사례 키 + 규칙 버전으로 시드를 정해 재실행해도 같음
  - 원인 공시 라벨의 검수 완료 조건은 두지 않고 문항 단위 검수로 대신함. `evidence.cause`에 라벨 출처(`label_model`)와 검수 여부 기록
  - 제시 차트: 급변일 앞 40거래일 ~ 뒤 20거래일, 급변일 표시 (`materials`)
    - backend 차트 계산(`challenge.py` `chart_of`) 형식에 맞춰 끝 날을 `base_date`, 거래일 수를 `period_days`로 저장
- B형(닫힌 라벨): 선택지가 정해진 라벨 4개이고 사례의 사실로 정답 라벨을 정함 (`LABEL_TYPES`)
  - 오답은 나머지 라벨이라 따로 고르지 않음. 오답 해설은 라벨별 뜻풀이
  - 정답 라벨이 한쪽에 몰리지 않게 라벨별로 최대 `PER_LABEL`개만 적재 (사례 키 해시 순서로 고정 선택)
  - 자료의 항목으로 정답을 다시 판정해 실제 값과 다르면 탈락 (자료만으로 풀 수 있는 사례만 사용)
- 자동 검사: 오류가 있으면 적재하지 않고 탈락 사유를 출력. 경고는 적재하고 `auto_check`에 기록
- 적재: `question_key` 기준 upsert, `reviewed = FALSE`
  - 내용이 바뀌지 않았고 검수 기록(`reviewed_at`)이 있으면 검수 상태 유지 (`word_questions.py`와 같은 규칙)
  - 이번 생성에서 빠진 같은 유형 문항은 지우지 않고 `reviewed = FALSE` (풀이 기록 보존)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/build_questions.py [--types 유형 ...] [--load]`
  - `--load` 없이 실행하면 생성·검사 결과만 출력하고 `data/processed/questions_<유형>.jsonl`에 저장 (DB는 읽기만)
'''
import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
sys.path.insert(0, str(ROOT / 'pipeline' / 'process'))
import price_jumps  # noqa: E402 - 원인 후보 구간 계산 규칙을 그대로 사용

GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
OUT_DIR = ROOT / 'data' / 'processed'
RULE_VERSION = 'jump-cause-1'  # 기준값이나 템플릿을 바꾸면 올림
JUMPS_RULE_VERSION = 'rule-v1'  # 사용할 mart_price_jumps.rule_version
GENERATOR = 'template:jump_cause'
CHART_BEFORE, CHART_AFTER = 40, 20  # 제시 차트의 표시일 앞뒤 거래일 수
CHOICE_TOTAL_LIMIT = 150  # 선택지 4개 글자 수 합계가 이 값 이상이면 오류
LONG_ANSWER_RATIO = 1.5  # 정답 길이가 오답 평균의 이 배수를 넘으면 경고
COMMON = {'purpose': 'challenge', 'level': '고수', 'stock_code': None}
META = {**COMMON, 'qtype': 'jump_cause', 'chapter_no': 3, 'category': '기업·공시', 'subcategory': '공시 제도',
        'stage': '해석', 'prereq_terms': ['공시', '주요사항보고서']}
PER_LABEL = 10  # B형 유형별·정답 라벨별 최대 적재 문항 수 (검수 분량 제한)
FIN_YEAR_FROM = 2023  # profit_turn 대상 사업연도 시작
MIN_PROFIT = 100_000_000  # profit_turn 영업이익 절댓값 하한 (0 근처 값은 흑자·적자 판단이 애매함)
LIMIT_RETURN = 0.295  # limit_event 상한가·하한가 판정 일 수익률 (가격제한폭 30%, 호가 단위 내림 여유)
BIN_MARGIN = 0.02  # 구간 라벨 경계와 이 값(비율)보다 가까운 사례는 탈락
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿️]')
DA_ENDING = re.compile(r'다\.?$|다\.\s')


def norm_title(title):
    '''오답 중복 판정용 보고서명: 공백과 앞쪽 정정 표시([기재정정], [첨부정정] 등) 제거'''
    return re.sub(r'^(\[[^\]]*\])+', '', re.sub(r'\s+', '', str(title)))


def show_title(title):
    '''선택지에 보일 보고서명: 연속 공백을 하나로'''
    return re.sub(r'\s+', ' ', str(title)).strip()


def dot_date(value):
    return pd.Timestamp(value).strftime('%Y.%m.%d')


def clock(value):
    '''접수 시각 'HH:MM' 또는 None (pandas 빈 값 NaN 포함)'''
    return value if isinstance(value, str) and value else None


def timing(cause, jump_date, prev_date):
    '''원인 후보 공시가 접수된 때를 해설용 말로'''
    rcept_dt = pd.Timestamp(cause['rcept_dt'])
    time = clock(cause['rcept_time'])
    if rcept_dt == prev_date:
        return f'전 거래일 장 마감 후({time})' if time else '전 거래일 장 마감 후'
    if rcept_dt == jump_date:
        if time and time < '09:00':
            return f'표시한 날 장 시작 전({time})'
        return f'표시한 날 장중({time})' if time else '표시한 날'
    return f'휴장일인 {dot_date(rcept_dt)}'


def chart_window(stock_code, day, cal):
    '''표시일 앞 40거래일 ~ 뒤 20거래일 차트 자료 (거래일 목록 처음이나 끝에 걸리면 그만큼 줄어듦)'''
    pos = cal.searchsorted(day)
    first_pos, last_pos = max(pos - CHART_BEFORE, 0), min(pos + CHART_AFTER, len(cal) - 1)
    return {'chart': 'line', 'stock': stock_code, 'base_date': str(cal[last_pos].date()),
            'period_days': int(last_pos - first_pos + 1), 'mark_date': str(pd.Timestamp(day).date())}


def build_jump_cause(jump, d, cal):
    '''급변일 1건 → (문항 dict, None) 또는 (None, 탈락 사유)

    - jump: stock_code, corp_name, jump_date, prev_date(Timestamp), daily_return, vol_120, cause_rcept_no
    - d: 그 종목 공시 (rcept_no, report_nm, rcept_dt, rcept_time, risk_type, use, label_model, label_reviewed)
    - cal: 거래일 DatetimeIndex
    '''
    case_key = f'jump:{jump.stock_code}:{jump.jump_date.date()}'
    in_window, _, near = price_jumps.window_masks(d, jump.jump_date, jump.prev_date, cal)
    causes = d[d['rcept_no'] == jump.cause_rcept_no]
    if causes.empty:
        return None, '원인 공시 없음'
    cause = causes.iloc[0]
    pool = d[near & ~in_window & (d['use'] == 'distractor')].sort_values(['rcept_dt', 'rcept_no'])
    pool = pool.assign(key=pool['report_nm'].map(norm_title))
    pool = pool[pool['key'] != norm_title(cause['report_nm'])].drop_duplicates('key')
    if len(pool) < price_jumps.MIN_DISTRACTORS:
        return None, f'오답 공시 {len(pool)}건 (3건 미만)'
    rng = random.Random(f'{case_key}:{RULE_VERSION}')
    wrongs = pool.iloc[sorted(rng.sample(range(len(pool)), 3))]
    options = [cause] + [w for _, w in wrongs.iterrows()]
    rng.shuffle(options)
    answer = next(i for i, o in enumerate(options, start=1) if o['rcept_no'] == cause['rcept_no'])

    ret, vol = float(jump.daily_return), float(jump.vol_120)
    move = f'{abs(ret) * 100:.1f}% {"올라" if ret > 0 else "내려"}'
    first = (f'표시한 날({dot_date(jump.jump_date)}) 주가는 {move} 평소 하루 변동폭(120거래일 변동성 {vol * 100:.1f}%)의 '
             f'약 {abs(ret) / vol:.1f}배였음. {timing(cause, jump.jump_date, jump.prev_date)} {cause["risk_type"]} 유형의 '
             f"'{show_title(cause['report_nm'])}' 공시가 접수되었음. "
             '같은 시기에 나온 공시라는 점까지만 확인할 수 있고 원인으로 단정할 수 없음')
    notes = {str(i): f'{dot_date(o["rcept_dt"])} 접수, 위험 유형 공시가 아님'
             for i, o in enumerate(options, start=1) if i != answer}
    question = {
        **META,
        'question_key': f'R3-jump-{jump.stock_code}-{jump.jump_date.date()}',
        'case_key': case_key,
        'prompt': f'{jump.corp_name} 차트에 표시한 날 발표되었을 것으로 추측되는 공시로 적절한 것은?',
        'materials': {**chart_window(jump.stock_code, jump.jump_date, cal), 'corp_name': jump.corp_name},
        'choices': [show_title(o['report_nm']) for o in options],
        'answer': answer,
        'explanation': '\n'.join([first, *(f'{n}번 {note}' for n, note in notes.items())]),
        'evidence': {
            'daily_return': round(ret, 5), 'vol_120': round(vol, 5), 'multiple': round(abs(ret) / vol, 2),
            'cause': {'rcept_no': cause['rcept_no'], 'report_nm': show_title(cause['report_nm']),
                      'rcept_dt': str(pd.Timestamp(cause['rcept_dt']).date()), 'rcept_time': clock(cause['rcept_time']),
                      'risk_type': cause['risk_type'], 'label_model': cause['label_model'],
                      'label_reviewed': bool(cause['label_reviewed'])},
            'distractors': [{'rcept_no': w['rcept_no'], 'rcept_dt': str(pd.Timestamp(w['rcept_dt']).date())}
                            for _, w in wrongs.iterrows()],
            'choice_notes': notes,
        },
        'generator': GENERATOR, 'rule_version': RULE_VERSION,
    }
    return question, None


# ---------- B형(닫힌 라벨) 공통 ----------

def label_question(spec, c):
    '''B형 사례 사실 c → 문항. 선택지는 spec['labels'] 그대로, 정답은 c['label']

    - c: case_key, question_key, label, prompt, materials, first(해설 첫 줄), evidence, notes(선택, 라벨별 해설 덮어쓰기)
    '''
    labels = spec['labels']
    answer = labels.index(c['label']) + 1
    notes = {str(i): c.get('notes', {}).get(label) or spec['notes'][label]
             for i, label in enumerate(labels, start=1) if i != answer}
    return {
        **COMMON, **spec['meta'], 'qtype': spec['qtype'],
        'question_key': c['question_key'], 'case_key': c['case_key'],
        'prompt': c['prompt'], 'materials': c['materials'], 'choices': list(labels), 'answer': answer,
        'explanation': '\n'.join([c['first'], *(f'{n}번 {note}' for n, note in notes.items())]),
        'evidence': {**c['evidence'], 'label': c['label'], 'choice_notes': notes},
        'generator': f'template:{spec["qtype"]}', 'rule_version': spec['rule_version'],
    }


def balance(questions, per_label=PER_LABEL):
    '''정답 번호별 최대 per_label개 (사례 키 + 규칙 버전 해시 순서로 고정 선택)'''
    def order(q):
        return hashlib.md5(f'{q["case_key"]}:{q["rule_version"]}'.encode()).hexdigest()
    seen, picked = Counter(), []
    for q in sorted(questions, key=order):
        if seen[q['answer']] < per_label:
            seen[q['answer']] += 1
            picked.append(q)
    return sorted(picked, key=lambda q: q['question_key'])


def field(text, label):
    '''공시 본문 `항목 | 값` 줄에서 값 (없거나 '-'면 None)'''
    m = re.search(re.escape(label) + r' \| ([^\n|]+)', text)
    value = m.group(1).strip() if m else ''
    return None if value in ('', '-') else value


def number(value):
    '''`1,234` 형식 정수 또는 None'''
    return int(value.replace(',', '')) if value and re.fullmatch(r'[\d,]+', value) else None


def short(text, limit=60):
    text = re.sub(r'\s+', ' ', text).strip()
    return text if len(text) <= limit else text[:limit - 1] + '…'


def section(body, heading):
    '''본문에서 heading부터 (정정 공시 머리말 등 앞부분 제외)'''
    i = body.find(heading)
    return body[i:] if i >= 0 else body


def table(columns, rows):
    return {'columns': columns, 'rows': rows}


def eok(amount):
    '''원 → 억 원 (반올림 정수)'''
    return int(round(float(amount) / 100_000_000))


# ---------- profit_turn: 2개년 영업이익 부호 ----------

PROFIT_TURN = {
    'qtype': 'profit_turn', 'rule_version': 'profit-turn-1',
    'meta': {'chapter_no': 3, 'category': '기업·공시', 'subcategory': '재무·실적', 'stage': '해석',
             'prereq_terms': ['흑자전환', '적자전환', '영업손실']},
    'labels': ['흑자전환', '적자전환', '흑자 지속', '적자 지속'],
    'notes': {'흑자전환': '흑자전환은 영업손실이던 회사가 영업이익을 낸 경우',
              '적자전환': '적자전환은 영업이익을 내던 회사가 영업손실로 바뀐 경우',
              '흑자 지속': '흑자 지속은 두 해 모두 영업이익을 낸 경우',
              '적자 지속': '적자 지속은 두 해 모두 영업손실인 경우'},
}


def profit_turn_cases(conn, cal):
    rows = conn.execute(
        '''SELECT f.bsns_year, c.stock_code, c.corp_name, f.account_id, max(f.thstrm_amount), max(f.frmtrm_amount)
           FROM raw_financials f
           JOIN raw_corp_codes c ON c.corp_code = f.corp_code
           JOIN raw_corp_info i ON i.corp_code = f.corp_code AND i.market IN ('KOSPI', 'KOSDAQ')
           WHERE f.reprt_code = '11011' AND f.fs_div = 'CFS' AND f.currency = 'KRW' AND f.bsns_year >= %s
             AND f.account_id IN ('ifrs-full_Revenue', 'dart_OperatingIncomeLoss')
           GROUP BY 1, 2, 3, 4''', (FIN_YEAR_FROM,)).fetchall()
    df = pd.DataFrame(rows, columns=['year', 'stock_code', 'corp_name', 'account', 'now', 'prev'])
    wide = df.pivot_table(index=['year', 'stock_code', 'corp_name'], columns='account', values=['now', 'prev'], aggfunc='first')
    for (year, stock_code, corp_name), r in wide.iterrows():
        yield {'year': int(year), 'stock_code': stock_code, 'corp_name': corp_name,
               'revenue': [r.get(('prev', 'ifrs-full_Revenue')), r.get(('now', 'ifrs-full_Revenue'))],
               'op': [r.get(('prev', 'dart_OperatingIncomeLoss')), r.get(('now', 'dart_OperatingIncomeLoss'))]}


def profit_turn_facts(row, cal):
    year, code = row['year'], row['stock_code']
    case_key = f'turn:{code}:{year}'
    if any(pd.isna(v) for v in row['revenue'] + row['op']):
        return case_key, None, '매출액·영업이익 값 없음'
    if min(abs(v) for v in row['op']) < MIN_PROFIT:
        return case_key, None, '영업이익 절댓값 1억 원 미만'
    o0, o1 = (eok(v) for v in row['op'])
    label = {(False, True): '흑자전환', (True, False): '적자전환', (True, True): '흑자 지속',
             (False, False): '적자 지속'}[(o0 > 0, o1 > 0)]
    return case_key, {
        'case_key': case_key, 'question_key': f'R3-turn-{code}-{year}', 'label': label,
        'prompt': f'{row["corp_name"]}의 연결 기준 영업실적 표에서 {year}년 영업이익 흐름을 나타내는 말로 적절한 것은?',
        'materials': {'corp_name': row['corp_name'], 'table': table(
            ['항목 (억 원)', f'{year - 1}년', f'{year}년'],
            [['매출액', *(eok(v) for v in row['revenue'])], ['영업이익', o0, o1]])},
        'first': f'영업이익이 {year - 1}년 {o0:,}억 원에서 {year}년 {o1:,}억 원이 되어 {label}에 해당함',
        'evidence': {'stock_code': code, 'bsns_year': year, 'fs_div': 'CFS',
                     'revenue': [int(v) for v in row['revenue']], 'operating_income': [int(v) for v in row['op']]},
    }, None


# ---------- 유상증자결정 본문: 증자방식, 신주 발행 규모 ----------

RIGHTS_METHODS = {'주주배정증자': '주주배정', '주주배정후 실권주 일반공모': '주주배정', '주주우선공모증자': '주주우선공모',
                  '일반공모증자': '일반공모', '제3자배정증자': '제3자배정'}
RIGHTS_METHOD = {
    'qtype': 'rights_method', 'rule_version': 'rights-method-1',
    'meta': {'chapter_no': 3, 'category': '기업·공시', 'subcategory': '자본 변동', 'stage': '해석',
             'prereq_terms': ['유상증자', '주주배정', '제3자배정', '일반공모']},
    'labels': ['주주배정', '주주우선공모', '일반공모', '제3자배정'],
    'notes': {'주주배정': '주주배정은 기존 주주에게 보유 주식 수에 비례해 신주를 배정하는 방식',
              '주주우선공모': '주주우선공모는 기존 주주가 먼저 청약하고 남은 주식을 일반 투자자에게 공모하는 방식',
              '일반공모': '일반공모는 기존 주주와 관계없이 불특정 다수 투자자에게 청약을 받는 방식',
              '제3자배정': '제3자배정은 회사가 정한 특정인에게 신주를 배정하는 방식으로 정관에 근거가 있어야 함'},
}
RIGHTS_FIRST = {
    '주주배정': '신주배정기준일과 1주당 신주배정주식수가 있어 기존 주주에게 보유 주식 수에 비례해 신주를 배정하는 주주배정에 해당함',
    '주주우선공모': '신주배정기준일은 있으나 1주당 신주배정주식수가 없어 기존 주주 청약 뒤 남은 주식을 공모하는 주주우선공모에 해당함',
    '일반공모': '신주배정기준일과 제3자배정 근거가 모두 없어 불특정 다수에게 청약을 받는 일반공모에 해당함',
    '제3자배정': '제3자배정에 대한 정관의 근거가 있어 회사가 정한 특정인에게 신주를 배정하는 제3자배정에 해당함',
}
DILUTION_BINS = [(0.10, '10% 미만'), (0.25, '10% 이상 25% 미만'), (0.50, '25% 이상 50% 미만'), (float('inf'), '50% 이상')]
RIGHTS_DILUTION = {
    'qtype': 'rights_dilution', 'rule_version': 'rights-dilution-1',
    'meta': {'chapter_no': 3, 'category': '기업·공시', 'subcategory': '자본 변동', 'stage': '적용',
             'prereq_terms': ['유상증자', '신주', '지분 희석']},
    'labels': [label for _, label in DILUTION_BINS],
    'notes': {},  # 사례마다 계산한 비율로 해설 (facts의 notes)
}


def disclosure_cases(kind):
    '''본문이 있는 상장사(유가·코스닥) 공시. 정정 공시는 원 공시와 같은 사례라 제외'''
    def cases(conn, cal):
        rows = conn.execute(
            '''SELECT rcept_no, corp_name, stock_code, rcept_dt, body FROM raw_disclosures
               WHERE body IS NOT NULL AND corp_cls IN ('Y', 'K') AND report_nm LIKE %s AND report_nm NOT LIKE '[%%'
               ORDER BY rcept_dt, rcept_no''', (f'%({kind})%',)).fetchall()
        for rcept_no, corp_name, stock_code, rcept_dt, body in rows:
            yield {'rcept_no': rcept_no, 'corp_name': corp_name, 'stock_code': stock_code, 'rcept_dt': rcept_dt,
                   'body': body}
    return cases


def disclosure_evidence(row, **values):
    return {'rcept_no': row['rcept_no'], 'stock_code': row['stock_code'], 'rcept_dt': str(row['rcept_dt']), **values}


def rights_method_facts(row, cal):
    b = section(row['body'], '유상증자 결정')
    case_key = f'rights_method:{row["rcept_no"]}'
    method = field(b, '증자방식')
    label = RIGHTS_METHODS.get(method)
    if label is None:
        return case_key, None, f'증자방식 라벨 없음: {method}'
    base_date, per_share = field(b, '신주배정기준일'), field(b, '1주당 신주배정주식수 (주)')
    charter = field(b, '제3자배정에 대한 정관의 근거')
    shown = ('제3자배정' if charter else '주주배정' if per_share else '주주우선공모' if base_date else '일반공모')
    if shown != label:
        return case_key, None, f'자료 항목 판정({shown})과 증자방식({label}) 불일치'
    return case_key, {
        'case_key': case_key, 'question_key': f'R3-rmethod-{row["rcept_no"]}', 'label': label,
        'prompt': f'{row["corp_name"]} 유상증자 결정 공시의 항목을 볼 때, 이 유상증자의 방식으로 적절한 것은?',
        'materials': {'corp_name': row['corp_name'], 'table': table(['항목', '내용'], [
            ['신주배정기준일', base_date or '없음'], ['1주당 신주배정주식수', per_share or '없음'],
            ['제3자배정에 대한 정관의 근거', short(charter) if charter else '없음']])},
        'first': RIGHTS_FIRST[label],
        'evidence': disclosure_evidence(row, method=method),
    }, None


def rights_dilution_facts(row, cal):
    b = section(row['body'], '유상증자 결정')
    case_key = f'rights_dilution:{row["rcept_no"]}'
    new = number(field(b, '신주의 종류와 수 | 보통주식 (주)'))
    before = number(field(b, '증자전 발행주식총수 (주) | 보통주식 (주)'))
    if not new or not before:
        return case_key, None, '보통주 신주 수·증자 전 주식 수 없음'
    ratio = new / before
    if any(abs(ratio - cut) < BIN_MARGIN for cut, _ in DILUTION_BINS[:-1]):
        return case_key, None, f'비율 {ratio:.3f}이 구간 경계와 가까움'
    label = next(name for cut, name in DILUTION_BINS if ratio < cut)
    pct = f'{ratio * 100:.1f}%'
    return case_key, {
        'case_key': case_key, 'question_key': f'R3-rdilute-{row["rcept_no"]}', 'label': label,
        'prompt': f'{row["corp_name"]} 유상증자로 새로 발행하는 보통주 수는 증자 전 발행주식총수의 어느 정도인가?',
        'materials': {'corp_name': row['corp_name'], 'table': table(['항목', '주식 수 (주)'], [
            ['신주의 수 (보통주식)', new], ['증자 전 발행주식총수 (보통주식)', before]])},
        'first': (f'신주 {new:,}주는 증자 전 발행주식총수 {before:,}주의 약 {pct}로 {label}에 해당함. '
                  '새로 발행하는 주식이 많을수록 증자에 참여하지 않은 기존 주주의 지분 희석이 커짐'),
        'notes': {name: f'{name} 구간은 계산한 비율 {pct}와 맞지 않음' for _, name in DILUTION_BINS},
        'evidence': disclosure_evidence(row, new_shares=new, shares_before=before, ratio=round(ratio, 4)),
    }, None


# ---------- 감자결정 본문: 무상감자·유상감자 ----------

REDUCTION_TYPE = {
    'qtype': 'reduction_type', 'rule_version': 'reduction-type-1',
    'meta': {'chapter_no': 3, 'category': '기업·공시', 'subcategory': '자본 변동', 'stage': '해석',
             'prereq_terms': ['감자', '무상감자', '유상감자']},
    'labels': ['무상감자', '유상감자', '주식병합', '액면분할'],
    'notes': {'무상감자': '무상감자는 주주에게 대가 없이 주식 수와 자본금을 줄여 결손금을 메우는 경우',
              '유상감자': '유상감자는 주주에게 대가를 지급하고 주식 수와 자본금을 줄이는 경우',
              '주식병합': '주식병합은 여러 주식을 하나로 합쳐 주식 수만 줄고 자본금은 그대로인 경우',
              '액면분할': '액면분할은 주식을 나눠 주식 수가 늘고 자본금은 그대로인 경우'},
}
REFUND = re.compile(r'(?:소각대금|환급금|감자대가|지급금액)[^\n]{0,20}?([\d,]+)\s*원')


def reduction_type_facts(row, cal):
    b = section(row['body'], '감자 결정')
    case_key = f'reduction_type:{row["rcept_no"]}'
    method, reason = field(b, '감자방법'), field(b, '감자사유')
    if not method or not reason or '자기주식' in method.replace(' ', ''):
        return case_key, None, '감자방법·감자사유 없음 또는 자기주식 소각'
    refund = REFUND.search(method)
    if '유상' in method:
        label = '유상감자'
    elif '무상' in method or ('병합' in method and any(w in reason for w in ('결손', '재무구조'))):
        label = '무상감자'
    else:
        return case_key, None, '감자방법에서 무상·유상 판정 불가'
    if (label == '유상감자') != bool(refund):
        return case_key, None, '1주당 지급 대금 유무가 감자 방식과 맞지 않음'
    m = re.search(r'감자전후 자본금[^\n]*\n([\d,]+) \| ([\d,]+)', b)
    ratio = field(b, '감자비율 | 보통주식 (%)')
    if not m or not ratio:
        return case_key, None, '감자 전후 자본금·감자비율 없음'
    before, after = number(m.group(1)), number(m.group(2))
    if not before or not after or after >= before:
        return case_key, None, '자본금이 줄지 않음'
    first = {'무상감자': '자본금이 줄었지만 주주에게 지급하는 대금이 없어 대가 없이 주식 수와 자본금을 줄이는 무상감자에 해당함',
             '유상감자': '자본금이 줄면서 주주에게 1주당 대금을 지급하므로 유상감자에 해당함'}[label]
    return case_key, {
        'case_key': case_key, 'question_key': f'R3-reduce-{row["rcept_no"]}', 'label': label,
        'prompt': f'{row["corp_name"]} 감자 결정 공시의 항목을 볼 때, 이 공시의 내용으로 적절한 것은?',
        'materials': {'corp_name': row['corp_name'], 'table': table(['항목', '내용'], [
            ['감자비율 (보통주식)', f'{ratio}%'], ['감자 전 자본금 (원)', before], ['감자 후 자본금 (원)', after],
            ['주주에게 지급하는 1주당 대금', f'{refund.group(1)}원' if refund else '없음'], ['감자사유', short(reason)]])},
        'first': first,
        'evidence': disclosure_evidence(row, method=short(method, 200), reason=short(reason, 200)),
    }, None


# ---------- 회사분할결정 본문: 인적분할·물적분할 ----------

SPLIT_LABELS = {'인적분할': '인적분할, 신설회사 주식은 기존 주주가 받음', '물적분할': '물적분할, 신설회사 주식은 존속회사가 가짐'}
SPLIT_TYPE = {
    'qtype': 'split_type', 'rule_version': 'split-type-1',
    'meta': {'chapter_no': 3, 'category': '기업·공시', 'subcategory': '주주·지배구조', 'stage': '해석',
             'prereq_terms': ['인적분할', '물적분할']},
    'labels': [SPLIT_LABELS['인적분할'], '인적분할, 신설회사 주식은 존속회사가 가짐',
               '물적분할, 신설회사 주식은 기존 주주가 받음', SPLIT_LABELS['물적분할']],
    'notes': {SPLIT_LABELS['인적분할']: '인적분할이면 신설회사 주식을 기존 주주에게 지분율대로 나눠 주고 신설회사가 재상장함',
              '인적분할, 신설회사 주식은 존속회사가 가짐': '인적분할에서는 신설회사 주식을 존속회사가 아닌 기존 주주가 받음',
              '물적분할, 신설회사 주식은 기존 주주가 받음': '물적분할에서는 신설회사 주식을 기존 주주가 아닌 존속회사가 가짐',
              SPLIT_LABELS['물적분할']: '물적분할이면 존속회사가 신설회사 주식을 모두 가져 신설회사가 자회사가 됨'},
}


def split_type_facts(row, cal):
    b = section(row['body'], '분할 결정')
    case_key = f'split_type:{row["rcept_no"]}'
    head = b[:b.find('6. 분할 후 존속회사')] if '6. 분할 후 존속회사' in b else b
    kinds = [k for k in ('인적분할', '물적분할') if k in head.replace(' ', '')]
    if len(kinds) != 1:
        return case_key, None, '분할방법에서 인적·물적 판정 불가'
    relist = field(b, '재상장신청 여부')
    if relist != {'인적분할': '예', '물적분할': '아니오'}[kinds[0]]:
        return case_key, None, f'재상장신청 여부({relist})가 {kinds[0]} 조건과 맞지 않음'
    alloc, prop = field(b, '신주배정조건'), field(b, '주주 주식수 비례여부 및 사유')
    first = {'인적분할': '분할설립회사가 재상장을 신청하고 기존 주주에게 신주를 배정하므로 인적분할에 해당함',
             '물적분할': '분할설립회사가 재상장을 신청하지 않고 기존 주주에게 배정하는 신주가 없으므로 존속회사가 신설회사 주식을 모두 갖는 물적분할에 해당함'}
    return case_key, {
        'case_key': case_key, 'question_key': f'R3-split-{row["rcept_no"]}', 'label': SPLIT_LABELS[kinds[0]],
        'prompt': f'{row["corp_name"]} 회사분할 결정 공시의 항목을 볼 때, 이 분할의 방식과 결과로 적절한 것은?',
        'materials': {'corp_name': row['corp_name'], 'table': table(['항목', '내용'], [
            ['분할설립회사 재상장신청 여부', relist], ['신주배정조건', short(alloc) if alloc else '없음'],
            ['주주 주식수 비례여부', short(prop) if prop else '없음']])},
        'first': first[kinds[0]],
        'evidence': disclosure_evidence(row, kind=kinds[0], relist=relist),
    }, None


# ---------- 차트 사건: 권리락·액면분할·주식병합, 상한가·하한가 ----------

PRICE_ROWS = '''WITH p AS (
    SELECT stock_code, trade_date, close, volume, listed_shares, market,
           lag(trade_date) OVER w AS prev_date, lag(close) OVER w AS prev_close,
           lag(volume) OVER w AS prev_volume, lag(listed_shares) OVER w AS prev_shares
    FROM raw_prices WHERE source = 'krx' WINDOW w AS (PARTITION BY stock_code ORDER BY trade_date))
'''
PRICE_COLUMNS = ['stock_code', 'trade_date', 'close', 'volume', 'listed_shares', 'market', 'prev_date', 'prev_close',
                 'prev_volume', 'prev_shares', 'corp_name']
NAME_JOIN = 'JOIN raw_corp_codes c ON c.stock_code = p.stock_code'
ADJUST_KINDS = {'split': '액면분할', 'merge': '주식병합', 'rights': '권리락'}
ADJUST_EVENT = {
    'qtype': 'adjust_event', 'rule_version': 'adjust-event-1',
    'meta': {'chapter_no': 3, 'category': '기업·공시', 'subcategory': '자본 변동', 'stage': '해석',
             'prereq_terms': ['액면분할', '주식병합', '권리락']},
    'labels': ['액면분할', '주식병합', '권리락', '하한가'],
    'notes': {'액면분할': '액면분할이면 상장주식수가 늘고 주가가 그 비율만큼 낮아짐',
              '주식병합': '주식병합이면 상장주식수가 줄고 주가가 그 비율만큼 높아짐',
              '권리락': '권리락은 신주를 받을 권리가 없어진 날 주가가 낮게 조정되는 것으로 그날 상장주식수는 변하지 않음',
              '하한가': '하한가는 하루 가격제한폭(30%)까지 떨어진 경우'},
}
LIMIT_EVENT = {
    'qtype': 'limit_event', 'rule_version': 'limit-event-1',
    'meta': {'chapter_no': 1, 'category': '주식·시장', 'subcategory': '매매·거래제도', 'stage': '해석',
             'prereq_terms': ['상한가', '하한가', '가격제한폭']},
    'labels': ['상한가', '하한가', '거래정지', '서킷브레이커'],
    'notes': {'상한가': '상한가는 하루에 오를 수 있는 한도(30%)까지 오른 경우',
              '하한가': '하한가는 하루에 내릴 수 있는 한도(30%)까지 내린 경우',
              '거래정지': '거래정지면 그날 거래량이 없음',
              '서킷브레이커': '서킷브레이커는 지수가 급락할 때 시장 전체 매매를 멈추는 제도로 한 종목의 주가 변동과 관계없음'},
}


def adjust_event_cases(conn, cal):
    rows = conn.execute(PRICE_ROWS + f'''SELECT p.*, c.corp_name, e.kind FROM mart_price_adjust_events e
        JOIN p ON p.stock_code = e.stock_code AND p.trade_date = e.event_date {NAME_JOIN}
        WHERE e.kind = ANY(%s) ORDER BY 2, 1''', (list(ADJUST_KINDS),)).fetchall()
    return [dict(zip(PRICE_COLUMNS + ['kind'], r)) for r in rows]


def limit_event_cases(conn, cal):
    rows = conn.execute(PRICE_ROWS + f'''SELECT p.*, c.corp_name FROM p {NAME_JOIN}
        WHERE p.market IN ('KOSPI', 'KOSDAQ') AND p.prev_close > 0 AND abs(p.close / p.prev_close - 1) >= %s
          AND NOT EXISTS (SELECT 1 FROM mart_price_adjust_events e WHERE e.stock_code = p.stock_code AND e.event_date = p.trade_date)
        ORDER BY 2, 1''', (LIMIT_RETURN,)).fetchall()
    return [dict(zip(PRICE_COLUMNS, r)) for r in rows]


def price_case(row, cal, prefix):
    '''차트 사건 공통 사실: (case_key, 값 dict) 또는 (case_key, 탈락 사유)'''
    day = pd.Timestamp(row['trade_date'])
    case_key = f'{prefix}:{row["stock_code"]}:{day.date()}'
    pos = cal.searchsorted(day)
    if row['prev_date'] is None or pos == 0 or cal[pos - 1] != pd.Timestamp(row['prev_date']):
        return case_key, '전 거래일 시세 없음'
    if not row['prev_shares'] or not row['listed_shares']:
        return case_key, '상장주식수 없음'
    c0, c1, s0, s1 = int(row['prev_close']), int(row['close']), int(row['prev_shares']), int(row['listed_shares'])
    return case_key, {'day': day, 'c0': c0, 'c1': c1, 's0': s0, 's1': s1, 'ret': c1 / c0 - 1, 'share_ratio': s1 / s0}


def price_table(v, extra=None):
    return table(['항목', '전 거래일', '표시한 날'], [['종가 (원)', v['c0'], v['c1']], *(extra or [])])


def adjust_event_facts(row, cal):
    case_key, v = price_case(row, cal, 'adjust')
    if isinstance(v, str):
        return case_key, None, v
    label = ADJUST_KINDS[row['kind']]
    ok = {'액면분할': v['share_ratio'] >= 1.5 and v['ret'] < 0,
          '주식병합': v['share_ratio'] <= 1 / 1.5 and v['ret'] > 0,
          '권리락': abs(v['share_ratio'] - 1) < 0.01 and -LIMIT_RETURN < v['ret'] <= -0.10}[label]
    if not ok:
        return case_key, None, f'주가·상장주식수 변화가 {label} 조건과 맞지 않음 (주가 {v["ret"]:+.3f}, 주식수 x{v["share_ratio"]:.3f})'
    moved = f'종가가 {v["c0"]:,}원에서 {v["c1"]:,}원으로 바뀜'
    first = {'액면분할': f'표시한 날 상장주식수가 약 {v["share_ratio"]:.0f}배로 늘고 {moved}. 주식을 나눈 액면분할에 해당함',
             '주식병합': f'표시한 날 상장주식수가 약 {1 / v["share_ratio"]:.0f}분의 1로 줄고 {moved}. 주식을 합친 주식병합에 해당함',
             '권리락': (f'표시한 날 상장주식수는 그대로이고 {moved}({v["ret"] * 100:.1f}%). '
                      '하한가(-30%)에 미치지 않고 신주를 받을 권리가 없어진 만큼 주가가 조정된 권리락에 해당함')}[label]
    return case_key, {
        'case_key': case_key, 'question_key': f'R3-adjust-{row["stock_code"]}-{v["day"].date()}', 'label': label,
        'prompt': f'{row["corp_name"]} 차트에 표시한 날 주가가 크게 바뀐 이유로 적절한 것은?',
        'materials': {**chart_window(row['stock_code'], v['day'], cal), 'corp_name': row['corp_name'],
                      'table': price_table(v, [['상장주식수 (주)', v['s0'], v['s1']]])},
        'first': first,
        'evidence': {'stock_code': row['stock_code'], 'event_date': str(v['day'].date()), 'kind': row['kind'],
                     'return': round(v['ret'], 5), 'shares_ratio': round(v['share_ratio'], 5)},
    }, None


def limit_event_facts(row, cal):
    case_key, v = price_case(row, cal, 'limit')
    if isinstance(v, str):
        return case_key, None, v
    if v['s0'] != v['s1'] or not row['volume']:
        return case_key, None, '상장주식수 변화 또는 거래량 없음'
    label = '상한가' if v['ret'] > 0 else '하한가'
    return case_key, {
        'case_key': case_key, 'question_key': f'R1-limit-{row["stock_code"]}-{v["day"].date()}', 'label': label,
        'prompt': f'{row["corp_name"]} 차트에 표시한 날 이 종목의 주가에 일어난 일로 적절한 것은?',
        'materials': {**chart_window(row['stock_code'], v['day'], cal), 'corp_name': row['corp_name'],
                      'table': price_table(v, [['거래량 (주)', int(row['prev_volume'] or 0), int(row['volume'])]])},
        'first': (f'표시한 날 종가가 {v["c0"]:,}원에서 {v["c1"]:,}원으로 {v["ret"] * 100:+.1f}% 움직여 '
                  f'하루 가격제한폭(30%) 끝까지 {"올라" if label == "상한가" else "내려"} {label}에 해당함'),
        'evidence': {'stock_code': row['stock_code'], 'trade_date': str(v['day'].date()), 'return': round(v['ret'], 5)},
    }, None


LABEL_TYPES = {spec['qtype']: (spec, cases, facts) for spec, cases, facts in [
    (PROFIT_TURN, profit_turn_cases, profit_turn_facts),
    (RIGHTS_METHOD, disclosure_cases('유상증자결정'), rights_method_facts),
    (RIGHTS_DILUTION, disclosure_cases('유상증자결정'), rights_dilution_facts),
    (REDUCTION_TYPE, disclosure_cases('감자결정'), reduction_type_facts),
    (SPLIT_TYPE, disclosure_cases('회사분할결정'), split_type_facts),
    (ADJUST_EVENT, adjust_event_cases, adjust_event_facts),
    (LIMIT_EVENT, limit_event_cases, limit_event_facts),
]}
TYPES = ['jump_cause', *LABEL_TYPES]


# ---------- 공통: 검사·적재 ----------

def read_glossary(path=GLOSSARY_PATH):
    '''용어 → 챕터 번호, 하위 분류 목록'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    terms = {r['용어'].strip(): int(re.match(r'\s*(\d+)', r['챕터']).group(1)) for r in rows if re.match(r'\s*\d', r['챕터'] or '')}
    return terms, {r['하위 분류'].strip() for r in rows}


def check(q, glossary, fixed=False):
    '''자동 검사 → (오류 목록, 경고 목록). fixed: 선택지가 정해진 라벨이라 길이·숫자 경고를 하지 않음'''
    terms, subcategories = glossary
    errors, warnings = [], []
    choices, answer = q['choices'], q['answer']
    if len(choices) != 4 or len(set(choices)) != 4:
        errors.append('선택지 4개가 아니거나 중복')
    if not 1 <= answer <= 4:
        errors.append('정답 번호 범위 밖')
    if sum(len(c) for c in choices) >= CHOICE_TOTAL_LIMIT:
        errors.append(f'선택지 합계 {sum(len(c) for c in choices)}자 ({CHOICE_TOTAL_LIMIT}자 이상)')
    if 'distractors' in q['evidence'] and len(q['evidence']['distractors']) < 3:
        errors.append('오답 공시 3건 미만')
    wrong = [len(c) for i, c in enumerate(choices, start=1) if i != answer]
    if not fixed and wrong and len(choices[answer - 1]) > LONG_ANSWER_RATIO * sum(wrong) / len(wrong):
        warnings.append('정답 길이가 오답 평균의 1.5배 초과')
    if not fixed and any(re.search(r'\d', c) for c in choices):
        warnings.append('선택지에 숫자 포함')
    if q['subcategory'] not in subcategories:
        errors.append(f'하위 분류 없음: {q["subcategory"]}')
    for term in q['prereq_terms']:
        if term not in terms or terms[term] > q['chapter_no']:
            errors.append(f'선수 용어 확인: {term}')
    if not q['prompt'].endswith('?'):
        errors.append('질문문 물음표 종결 아님')
    lines = q['explanation'].splitlines()
    refs = [re.match(r'^(\d)번', line).group(1) for line in lines[1:] if re.match(r'^(\d)번', line)]
    if sorted(refs) != sorted(str(i) for i in range(1, 5) if i != answer):
        errors.append('오답 해설 번호 불일치')
    for text in [q['prompt'], q['explanation'], *choices]:
        if EMOJI.search(text):
            errors.append('이모지 포함')
        if any(DA_ENDING.search(line.strip()) for line in text.splitlines()):
            errors.append("'~다' 종결 포함")
    return errors, warnings


def load_inputs(conn):
    '''usable 급변일, 대상 종목 공시(접수 시각·라벨), 거래일 목록'''
    jumps = pd.DataFrame(conn.execute(
        '''SELECT j.stock_code, d.corp_name, j.jump_date, j.daily_return, j.vol_120, j.cause_rcept_no
           FROM mart_price_jumps j JOIN raw_disclosures d ON d.rcept_no = j.cause_rcept_no
           WHERE j.usable AND j.rule_version = %s ORDER BY j.jump_date, j.stock_code''', (JUMPS_RULE_VERSION,)).fetchall(),
        columns=['stock_code', 'corp_name', 'jump_date', 'daily_return', 'vol_120', 'cause_rcept_no'])
    disclosures = pd.DataFrame(conn.execute(
        '''SELECT d.rcept_no, d.stock_code, d.report_nm, d.rcept_dt, to_char(d.rcept_time, 'HH24:MI'),
                  l.risk_type, l.use_type, l.llm_model, COALESCE(l.reviewed, FALSE)
           FROM raw_disclosures d LEFT JOIN mart_disclosure_labels l ON l.rcept_no = d.rcept_no
           WHERE d.stock_code = ANY(%s)''', (list(jumps['stock_code'].unique()),)).fetchall(),
        columns=['rcept_no', 'stock_code', 'report_nm', 'rcept_dt', 'rcept_time', 'risk_type', 'use', 'label_model',
                 'label_reviewed'])
    calendar = load_calendar(conn)
    jumps['jump_date'] = pd.to_datetime(jumps['jump_date'])
    jumps['prev_date'] = jumps['jump_date'].map(lambda day: calendar[calendar.searchsorted(day) - 1])
    disclosures['rcept_dt'] = pd.to_datetime(disclosures['rcept_dt'])
    return jumps, disclosures, calendar


def load_calendar(conn):
    return pd.DatetimeIndex(pd.to_datetime([r[0] for r in conn.execute(price_jumps.KOSPI_QUERY).fetchall()]))


def finish(built, glossary, fixed=False):
    '''[(사례 키, 문항 또는 None, 탈락 사유)] → 검사 통과 문항, 탈락 [(사례 키, 사유)]'''
    passed, dropped = [], []
    for case_key, q, reason in built:
        if q is None:
            dropped.append((case_key, reason))
            continue
        errors, warnings = check(q, glossary, fixed)
        if errors:
            dropped.append((q['case_key'], '; '.join(errors)))
            continue
        q['auto_check'] = {'rule_version': q['rule_version'], 'usable': True, 'warnings': warnings}
        if 'distractors' in q['evidence']:
            q['auto_check']['distractors'] = len(q['evidence']['distractors'])
        passed.append(q)
    return passed, dropped


def build_all(jumps, disclosures, calendar, glossary):
    '''급변일마다 문항 생성·검사 → (통과 문항 목록, 탈락 [(사례 키, 사유)])'''
    by_stock = dict(tuple(disclosures.groupby('stock_code')))
    built = []
    for jump in jumps.itertuples(index=False):
        q, reason = build_jump_cause(jump, by_stock.get(jump.stock_code, disclosures.iloc[0:0]), calendar)
        built.append((f'jump:{jump.stock_code}:{jump.jump_date.date()}', q, reason))
    return finish(built, glossary)


def build_labels(qtype, conn, calendar, glossary):
    '''B형 유형 1개: 사례마다 사실 → 문항 → 검사, 정답 라벨별 균형 선택 → (적재 문항, 탈락, 검사 통과 수)'''
    spec, cases, facts = LABEL_TYPES[qtype]
    built = []
    for row in cases(conn, calendar):
        case_key, c, reason = facts(row, calendar)
        built.append((case_key, c and label_question(spec, c), reason))
    passed, dropped = finish(built, glossary, fixed=True)
    return balance(passed), dropped, len(passed)


CONTENT = ['chapter_no', 'subcategory', 'level', 'stage', 'prereq_terms', 'qtype', 'prompt', 'materials', 'choices',
           'answer', 'explanation', 'evidence', 'case_key', 'stock_code']
JSON_COLUMNS = {'materials', 'choices', 'evidence', 'auto_check'}
COLUMNS = ['question_key', 'purpose', *CONTENT, 'generator', 'rule_version', 'auto_check']


def upsert_sql():
    '''내용이 같고 검수 기록이 있으면 검수 상태 유지, 아니면 reviewed = FALSE로 되돌림 (word_questions.py와 같은 규칙)'''
    values = ', '.join(f'%({c})s::jsonb' if c in JSON_COLUMNS else f'%({c})s' for c in COLUMNS)
    same = ' AND '.join(f'learn_questions.{c} IS NOT DISTINCT FROM EXCLUDED.{c}' for c in CONTENT)
    keep = f'({same}) AND learn_questions.reviewed_at IS NOT NULL'
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in [*CONTENT, 'generator', 'rule_version', 'auto_check'])
    reviews = ', '.join(f'{c} = CASE WHEN {keep} THEN learn_questions.{c} ELSE NULL END' for c in ['reviewed_by', 'reviewed_at'])
    return (f'INSERT INTO learn_questions ({", ".join(COLUMNS)}) VALUES ({values}) '
            f'ON CONFLICT (question_key) DO UPDATE SET {updates}, {reviews}, '
            f'reviewed = CASE WHEN {keep} THEN learn_questions.reviewed ELSE FALSE END')


def row_of(q):
    return {c: json.dumps(q[c], ensure_ascii=False) if c in JSON_COLUMNS else q[c]
            for c in COLUMNS} | {'answer': str(q['answer'])}


def load(conn, questions, qtype='jump_cause'):
    '''문항 upsert와, 이번 생성에서 빠진 같은 유형 문항 출제 제외를 한 트랜잭션으로 처리'''
    keys = [q['question_key'] for q in questions]
    with conn.cursor() as cur:
        cur.executemany(upsert_sql(), [row_of(q) for q in questions])
        cur.execute('''UPDATE learn_questions SET reviewed = FALSE
                       WHERE qtype = %s AND purpose = 'challenge' AND reviewed AND NOT (question_key = ANY(%s))''',
                    (qtype, keys))
        hidden = cur.rowcount
    conn.commit()
    return {'questions': len(keys), 'hidden': hidden}


def run(do_load=False, types=TYPES):
    import load_raw
    glossary = read_glossary()
    with load_raw.connect() as conn:
        calendar = load_calendar(conn)
        for qtype in types:
            if qtype == 'jump_cause':
                jumps, disclosures, calendar = load_inputs(conn)
                questions, dropped = build_all(jumps, disclosures, calendar, glossary)
                print(f'jump_cause: usable 급변일 {len(jumps)}건 -> 통과 {len(questions)}건, 탈락 {len(dropped)}건')
            else:
                questions, dropped, n_passed = build_labels(qtype, conn, calendar, glossary)
                answers = Counter(q['choices'][q['answer'] - 1] for q in questions)
                print(f'{qtype}: 사례 {n_passed + len(dropped)}건 -> 통과 {n_passed}건, 탈락 {len(dropped)}건, '
                      f'적재 대상 {len(questions)}건 {dict(answers)}')
            for reason, n in Counter(re.sub(r'[\d.,+\-x]+', '#', r) for _, r in dropped).most_common(5):
                print(f'  탈락 사유 {n}건: {reason}')
            warned = [q for q in questions if q['auto_check']['warnings']]
            if warned:
                print(f'  경고 문항 {len(warned)}건:', {w for q in warned for w in q['auto_check']['warnings']})
            path = OUT_DIR / f'questions_{qtype}.jsonl'
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                for q in questions:
                    f.write(json.dumps(q, ensure_ascii=False) + '\n')
            print(f'  저장: {path}')
            if do_load:
                print('  적재:', load(conn, questions, qtype))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='실데이터 도전 문항 생성')
    parser.add_argument('--types', nargs='+', choices=TYPES, default=TYPES, help='생성할 유형 (생략 시 전체)')
    parser.add_argument('--load', action='store_true', help='검사 통과 문항을 learn_questions에 적재')
    args = parser.parse_args()
    run(args.load, args.types)
