'''실데이터 도전 문항 자동 생성·자동 검사·적재 (docs/quiz/quiz_pipeline_spec.md, Issue #358)

- 현재 유형: 3장 `jump_cause` 주가 급변일에 발표된 공시 고르기 (명세 4장)
  - 사례: `mart_price_jumps`의 `usable = TRUE` 급변일 (`price_jumps.py`, `load_realdata_inputs.py`로 적재)
  - 정답: 원인 후보 공시(`cause_rcept_no`)의 보고서명
  - 오답: 같은 종목의 급변일 전후 20거래일 안 `use_type = 'distractor'` 공시 3건 (원인 후보 구간 밖)
    - 정정 표시(`[기재정정]` 등)를 뗀 보고서명이 같으면 하나만, 정답과 같은 보고서명은 제외
    - 3건을 고르는 순서와 정답 위치는 사례 키 + 규칙 버전으로 시드를 정해 재실행해도 같음
  - 원인 공시 라벨의 검수 완료 조건은 두지 않고 문항 단위 검수로 대신함. `evidence.cause`에 라벨 출처(`label_model`)와 검수 여부 기록
  - 제시 차트: 급변일 앞 40거래일 ~ 뒤 20거래일, 급변일 표시 (`materials`)
    - backend 차트 계산(`challenge.py` `chart_of`) 형식에 맞춰 끝 날을 `base_date`, 거래일 수를 `period_days`로 저장
- 자동 검사 (명세 6장): 오류가 있으면 적재하지 않고 탈락 사유를 출력. 경고는 적재하고 `auto_check`에 기록
- 적재 (명세 8장): `question_key` 기준 upsert, `reviewed = FALSE`
  - 내용이 바뀌지 않았고 검수 기록(`reviewed_at`)이 있으면 검수 상태 유지 (`word_questions.py`와 같은 규칙)
  - 이번 생성에서 빠진 같은 유형 문항은 지우지 않고 `reviewed = FALSE` (풀이 기록 보존)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/build_questions.py [--load]`
  - `--load` 없이 실행하면 생성·검사 결과만 출력하고 `data/processed/questions_jump_cause.jsonl`에 저장 (DB는 읽기만)
'''
import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
sys.path.insert(0, str(ROOT / 'pipeline' / 'process'))
import price_jumps  # noqa: E402 - 원인 후보 구간 계산 규칙을 그대로 사용

GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
OUT_PATH = ROOT / 'data' / 'processed' / 'questions_jump_cause.jsonl'
RULE_VERSION = 'jump-cause-1'  # 기준값이나 템플릿을 바꾸면 올림
JUMPS_RULE_VERSION = 'rule-v1'  # 사용할 mart_price_jumps.rule_version
GENERATOR = 'template:jump_cause'
CHART_BEFORE, CHART_AFTER = 40, 20  # 제시 차트의 급변일 앞뒤 거래일 수
CHOICE_TOTAL_LIMIT = 150  # 선택지 4개 글자 수 합계가 이 값 이상이면 오류
LONG_ANSWER_RATIO = 1.5  # 정답 길이가 오답 평균의 이 배수를 넘으면 경고
META = {'purpose': 'challenge', 'qtype': 'jump_cause', 'chapter_no': 3, 'category': '기업·공시', 'subcategory': '공시 제도',
        'level': '고수', 'stage': '해석', 'prereq_terms': ['공시', '주요사항보고서']}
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
    pos = cal.searchsorted(jump.jump_date)
    first_pos, last_pos = max(pos - CHART_BEFORE, 0), min(pos + CHART_AFTER, len(cal) - 1)
    question = {
        **META,
        'question_key': f'R3-jump-{jump.stock_code}-{jump.jump_date.date()}',
        'case_key': case_key,
        'prompt': f'{jump.corp_name} 차트에 표시한 날 발표되었을 것으로 추측되는 공시로 적절한 것은?',
        'materials': {'chart': 'line', 'stock': jump.stock_code, 'corp_name': jump.corp_name,
                      'base_date': str(cal[last_pos].date()), 'period_days': int(last_pos - first_pos + 1),
                      'mark_date': str(jump.jump_date.date())},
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
        'stock_code': None,
        'generator': GENERATOR, 'rule_version': RULE_VERSION,
    }
    return question, None


def read_glossary(path=GLOSSARY_PATH):
    '''용어 → 챕터 번호, 하위 분류 목록'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    terms = {r['용어'].strip(): int(re.match(r'\s*(\d+)', r['챕터']).group(1)) for r in rows if re.match(r'\s*\d', r['챕터'] or '')}
    return terms, {r['하위 분류'].strip() for r in rows}


def check(q, glossary):
    '''자동 검사 (명세 6장 jump_cause·공통) → (오류 목록, 경고 목록)'''
    terms, subcategories = glossary
    errors, warnings = [], []
    choices, answer = q['choices'], q['answer']
    if len(choices) != 4 or len(set(choices)) != 4:
        errors.append('선택지 4개가 아니거나 중복')
    if not 1 <= answer <= 4:
        errors.append('정답 번호 범위 밖')
    if sum(len(c) for c in choices) >= CHOICE_TOTAL_LIMIT:
        errors.append(f'선택지 합계 {sum(len(c) for c in choices)}자 ({CHOICE_TOTAL_LIMIT}자 이상)')
    if len(q['evidence']['distractors']) < 3:
        errors.append('오답 공시 3건 미만')
    wrong = [len(c) for i, c in enumerate(choices, start=1) if i != answer]
    if wrong and len(choices[answer - 1]) > LONG_ANSWER_RATIO * sum(wrong) / len(wrong):
        warnings.append('정답 길이가 오답 평균의 1.5배 초과')
    if any(re.search(r'\d', c) for c in choices):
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
    calendar = pd.DatetimeIndex(pd.to_datetime([r[0] for r in conn.execute(price_jumps.KOSPI_QUERY).fetchall()]))
    jumps['jump_date'] = pd.to_datetime(jumps['jump_date'])
    jumps['prev_date'] = jumps['jump_date'].map(lambda day: calendar[calendar.searchsorted(day) - 1])
    disclosures['rcept_dt'] = pd.to_datetime(disclosures['rcept_dt'])
    return jumps, disclosures, calendar


def build_all(jumps, disclosures, calendar, glossary):
    '''급변일마다 문항 생성·검사 → (통과 문항 목록, 탈락 [(사례 키, 사유)])'''
    by_stock = dict(tuple(disclosures.groupby('stock_code')))
    passed, dropped = [], []
    for jump in jumps.itertuples(index=False):
        q, reason = build_jump_cause(jump, by_stock.get(jump.stock_code, disclosures.iloc[0:0]), calendar)
        if q is None:
            dropped.append((f'jump:{jump.stock_code}:{jump.jump_date.date()}', reason))
            continue
        errors, warnings = check(q, glossary)
        if errors:
            dropped.append((q['case_key'], '; '.join(errors)))
            continue
        q['auto_check'] = {'rule_version': RULE_VERSION, 'usable': True, 'distractors': len(q['evidence']['distractors']),
                           'warnings': warnings}
        passed.append(q)
    return passed, dropped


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


def load(conn, questions):
    '''문항 upsert와, 이번 생성에서 빠진 jump_cause 문항 출제 제외를 한 트랜잭션으로 처리'''
    keys = [q['question_key'] for q in questions]
    with conn.cursor() as cur:
        cur.executemany(upsert_sql(), [row_of(q) for q in questions])
        cur.execute('''UPDATE learn_questions SET reviewed = FALSE
                       WHERE qtype = 'jump_cause' AND purpose = 'challenge' AND reviewed AND NOT (question_key = ANY(%s))''',
                    (keys,))
        hidden = cur.rowcount
    conn.commit()
    return {'questions': len(keys), 'hidden': hidden}


def run(do_load=False):
    import load_raw
    with load_raw.connect() as conn:
        jumps, disclosures, calendar = load_inputs(conn)
        passed, dropped = build_all(jumps, disclosures, calendar, read_glossary())
        print(f'jump_cause: usable 급변일 {len(jumps)}건 -> 통과 {len(passed)}건, 탈락 {len(dropped)}건')
        for key, reason in dropped:
            print(f'  탈락 {key}: {reason}')
        warned = [q for q in passed if q['auto_check']['warnings']]
        print(f'  경고 문항 {len(warned)}건:', {w for q in warned for w in q['auto_check']['warnings']})
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(OUT_PATH, 'w', encoding='utf-8') as f:
            for q in passed:
                f.write(json.dumps(q, ensure_ascii=False) + '\n')
        print(f'저장: {OUT_PATH}')
        if do_load:
            print('적재:', load(conn, passed))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='실데이터 도전 문항 생성 (현재 jump_cause)')
    parser.add_argument('--load', action='store_true', help='검사 통과 문항을 learn_questions에 적재')
    run(parser.parse_args().load)
