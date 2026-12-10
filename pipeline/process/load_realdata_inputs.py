'''실데이터 문항 입력 데이터 DB 적재 (Issue #270, 마이그레이션 0011 이후)

- 대상 테이블과 원본
  - `raw_market_actions`: `data/raw/kind/market_actions/managed_<날짜>.csv` 중 최신 파일 (KIND 관리종목 목록)
  - `raw_disclosures.rcept_time`: `data/processed/disclosure_times.csv` (접수 시각을 찾은 공시만 UPDATE)
  - `mart_price_adjust_events`: `data/processed/price_adjust_events.csv`
  - `mart_disclosure_labels`: 보고서명 규칙 판정(`rule:keyword`), 본문 판정(`rule:body`), 사람 검수(`needs_body_review.csv`의 use와 reviewer를 채운 행, reviewed=TRUE)
    - needs_body·unmatched로 남은 공시는 적재하지 않음
    - 이미 있는 LLM 라벨과 검수 완료 라벨은 규칙 라벨로 덮어쓰지 않음
  - `mart_price_jumps`: `price_jumps_candidates.csv` + `price_jumps_dates.csv` (KOSPI 상위 200 대상 급변일, usable은 규칙 기준)
- 방식: 임시 테이블에 COPY 후 기본 키 기준 upsert. 재실행해도 중복 없음
- 접속: `.env`의 POSTGRES_* 값 (`load_raw.connect`)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/load_realdata_inputs.py [대상 ...]`
  - 대상: market_actions, rcept_time, adjust_events, labels, jumps (생략 시 전체)
'''
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))
PROCESSED = ROOT / 'data' / 'processed'
MARKET_ACTIONS_DIR = ROOT / 'data' / 'raw' / 'kind' / 'market_actions'
RULE_VERSION = 'rule-v1'  # mart_price_jumps.rule_version
LABEL_USES = {'risk', 'distractor', 'no_distractor', 'excluded'}


def upsert(conn, table, columns, key, rows, where=None):
    '''rows를 임시 테이블에 COPY 후 기본 키 기준 upsert (where: 덮어쓸 기존 행 조건). 처리 행 수 반환'''
    if not rows:
        return 0
    cols = ', '.join(columns)
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in columns if c not in key)
    with conn.cursor() as cur:
        cur.execute(f'CREATE TEMP TABLE IF NOT EXISTS tmp_{table} (LIKE {table} INCLUDING DEFAULTS) ON COMMIT DELETE ROWS')
        with cur.copy(f'COPY tmp_{table} ({cols}) FROM STDIN') as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute(f'INSERT INTO {table} ({cols}) SELECT DISTINCT ON ({", ".join(key)}) {cols} FROM tmp_{table} '
                    f'ON CONFLICT ({", ".join(key)}) DO UPDATE SET {updates}' + (f' WHERE {where}' if where else ''))
        count = cur.rowcount
    conn.commit()
    return count


def nullable(value):
    '''pandas 빈 값(NaN, 빈 문자열)을 None으로'''
    return None if pd.isna(value) or value == '' else value


def market_action_rows():
    files = sorted(MARKET_ACTIONS_DIR.glob('managed_*.csv'))
    if not files:
        return []
    df = pd.read_csv(files[-1], dtype=str)
    return [(r.stock_code, r.action_type, r.designated_on, nullable(r.reason_raw), r.snapshot_on) for r in df.itertuples(index=False)]


def load_market_actions(conn):
    import load_raw
    return load_raw.upsert(conn, 'raw_market_actions', ['stock_code', 'action_type', 'designated_on', 'reason_raw', 'snapshot_on'],
                           ['stock_code', 'action_type', 'designated_on'], market_action_rows())


def load_rcept_time(conn):
    df = pd.read_csv(PROCESSED / 'disclosure_times.csv', dtype=str).dropna(subset=['rcept_time'])
    with conn.cursor() as cur:
        cur.execute('CREATE TEMP TABLE IF NOT EXISTS tmp_rcept_time (rcept_no CHAR(14), rcept_time TIME) ON COMMIT DELETE ROWS')
        with cur.copy('COPY tmp_rcept_time (rcept_no, rcept_time) FROM STDIN') as copy:
            for r in df.itertuples(index=False):
                copy.write_row((r.rcept_no, r.rcept_time))
        cur.execute('UPDATE raw_disclosures d SET rcept_time = t.rcept_time FROM tmp_rcept_time t '
                    'WHERE d.rcept_no = t.rcept_no AND d.rcept_time IS DISTINCT FROM t.rcept_time')
        count = cur.rowcount
    conn.commit()
    return count


def adjust_event_rows():
    df = pd.read_csv(PROCESSED / 'price_adjust_events.csv', dtype={'stock_code': str})
    return [(r.stock_code, r.event_date, r.kind, round(r.factor, 6), nullable(r.shares_ratio), nullable(r.raw_return))
            for r in df.itertuples(index=False)]


def load_adjust_events(conn):
    columns = ['stock_code', 'event_date', 'kind', 'factor', 'shares_ratio', 'raw_return']
    return upsert(conn, 'mart_price_adjust_events', columns + ['computed_at'], ['stock_code', 'event_date'],
                  [row + ('now',) for row in adjust_event_rows()])


def label_rows(processed=PROCESSED):
    '''규칙 판정 → 본문 판정 → 사람 검수 순으로 덮어쓴 라벨 행
    (rcept_no, risk_type, use_type, llm_model, prompt_version, reviewed, reviewed_by)'''
    sources = [('disclosure_rule_labels.csv', 'rule:keyword'), ('disclosure_body_labels.csv', 'rule:body'),
               ('needs_body_review.csv', 'human')]
    labels = {}
    for name, model in sources:
        path = processed / name
        if not path.exists():
            continue
        df = pd.read_csv(path, dtype=str)
        if not df['rcept_no'].str.fullmatch(r'\d{14}').all():
            raise ValueError(f'{path}의 rcept_no가 14자리 숫자가 아님. Excel로 저장하면 공시번호가 지수 표기(2.02E+13)로 바뀌므로 메모장 등 텍스트 편집기로 수정')
        df = df[df['use'].isin(LABEL_USES) & df['risk_type'].notna() & (df['risk_type'] != '')]
        if model == 'human':
            df = df[df['reviewer'].fillna('') != '']  # 초안(검수자 미기재)은 적재하지 않음
        for r in df.itertuples(index=False):
            human = model == 'human'
            labels[r.rcept_no] = (r.rcept_no, r.risk_type, r.use, model, 'v1', human, nullable(r.reviewer) if human else None)
    return list(labels.values())


def load_labels(conn):
    columns = ['rcept_no', 'risk_type', 'use_type', 'llm_model', 'prompt_version', 'reviewed', 'reviewed_by']
    rows = label_rows()
    human = [r for r in rows if r[5]]
    rule = [r for r in rows if not r[5]]
    # 규칙 라벨은 기존 규칙 라벨(미검수)만 덮어씀. LLM 라벨과 검수 완료 라벨은 유지
    count = upsert(conn, 'mart_disclosure_labels', columns, ['rcept_no'], rule,
                   where="mart_disclosure_labels.llm_model LIKE 'rule:%' AND NOT mart_disclosure_labels.reviewed")
    return count + upsert(conn, 'mart_disclosure_labels', columns, ['rcept_no'], human)


def jump_rows(processed=PROCESSED):
    cands = pd.read_csv(processed / 'price_jumps_candidates.csv', dtype={'stock_code': str, 'cause_rcept_no': str})
    dates = pd.read_csv(processed / 'price_jumps_dates.csv', dtype={'stock_code': str})
    df = cands.merge(dates[['stock_code', 'jump_date', 'daily_return', 'vol_120']], on=['stock_code', 'jump_date'], how='left')
    assert df['daily_return'].notna().all(), '급변일 파일과 원인 후보 파일의 날짜가 맞지 않음'
    return [(r.stock_code, r.jump_date, round(r.daily_return, 5), round(r.vol_120, 5), nullable(r.cause_rcept_no),
             int(r.candidate_count), bool(r.usable_rule), RULE_VERSION) for r in df.itertuples(index=False)]


def load_jumps(conn):
    columns = ['stock_code', 'jump_date', 'daily_return', 'vol_120', 'cause_rcept_no', 'candidate_count', 'usable', 'rule_version']
    return upsert(conn, 'mart_price_jumps', columns, ['stock_code', 'jump_date', 'rule_version'], jump_rows())


LOADERS = {'market_actions': load_market_actions, 'rcept_time': load_rcept_time, 'adjust_events': load_adjust_events,
           'labels': load_labels, 'jumps': load_jumps}


def run(targets=None):
    import load_raw
    with load_raw.connect() as conn:
        for name in targets or LOADERS:
            print(f'{name}: {LOADERS[name](conn):,}행', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('targets', nargs='*', choices=list(LOADERS), help='생략 시 전체')
    run(parser.parse_args().targets)
