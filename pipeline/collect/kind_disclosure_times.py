'''급변일 원인 후보 구간의 공시 접수 시각 수집 (KIND 공시 상세검색)

- 용도: 급변일 원인 후보를 "전 거래일 15:30 초과 ~ 급변일 15:30 미만" 접수 공시로 가르기 (`docs/quiz/quiz_pipeline_spec.md` 5장)
  - `raw_disclosures`(DART)에는 접수일만 있고 시각이 없음. KIND 검색 결과에는 분 단위 접수 시각이 있음
- 대상: `price_jumps.py` 결과 중 제외 사유 없음, 공시 수집 기간, KOSPI 시가총액 상위 200개 종목이고,
  구간(직전 거래일 ~ 급변일) 안에 DART 공시가 1건 이상 있는 급변일 (DART 공시가 없으면 원인 후보가 생길 수 없음)
- 수집: 급변일마다 종목 한정 검색 1회 (`kind_managed_disclosures.search`, 결과가 100건을 넘으면 다음 쪽까지)
  - 중간에 멈춰도 다시 실행하면 이미 받은 급변일은 건너뜀. 결과가 0건인 급변일도 빈 행으로 남겨 다시 조회하지 않음
  - KIND는 클라우드 IP를 차단하므로 국내 IP(팀원 PC)에서 실행
- DART 접수번호와 대응 (`match`)
  - `exchange`: 거래소 수시공시는 DART 접수번호 9번째 자리가 8이고, 그 자리를 0으로 바꾸면 KIND 접수번호와 같음
  - `title`: 그 밖의 공시(DART 직접 제출)는 번호 체계가 달라 같은 접수일·같은 보고서명(공백 제거)끼리,
    같은 날 같은 제목이 여러 건이면 번호 순서대로 짝지음
- 결과 (git 미포함)
  - `data/raw/kind/disclosure_times.csv`: KIND 검색 결과 원본 (`stock_code`, `jump_date`, `acpt_no`, `time`, `title`)
  - `data/processed/disclosure_times.csv`: `rcept_no`, `stock_code`, `rcept_dt`, `rcept_time`, `acpt_no`, `match_rule`
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/kind_disclosure_times.py [--limit N]`
  - `--match-only`: 수집 없이 이미 받은 원본으로 대응만 다시 계산
'''
import argparse
import math
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kind_managed_disclosures as kmd  # noqa: E402
import load_raw  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
JUMPS_PATH = ROOT / 'data' / 'processed' / 'price_jumps_dates.csv'
RAW_PATH = ROOT / 'data' / 'raw' / 'kind' / 'disclosure_times.csv'
OUT_PATH = ROOT / 'data' / 'processed' / 'disclosure_times.csv'
INTERVAL = 1.0  # 요청 간격(초)
RAW_COLUMNS = ['stock_code', 'jump_date', 'acpt_no', 'time', 'title']
OUT_COLUMNS = ['rcept_no', 'stock_code', 'rcept_dt', 'rcept_time', 'acpt_no', 'match_rule']


def load_targets():
    '''수집 대상 급변일과 그 구간의 DART 공시'''
    jumps = pd.read_csv(JUMPS_PATH, dtype={'stock_code': str}, parse_dates=['jump_date', 'prev_date'])
    jumps = jumps[jumps['date_usable'] & jumps['disclosure_covered'] & jumps['kospi_top200']]
    with load_raw.connect() as conn:
        conn.read_only = True
        dart = pd.DataFrame(conn.execute(
            'SELECT rcept_no, stock_code, rcept_dt, report_nm FROM raw_disclosures '
            'WHERE stock_code = ANY(%s) AND rcept_dt BETWEEN %s AND %s',
            (list(jumps['stock_code'].unique()), jumps['prev_date'].min().date(), jumps['jump_date'].max().date()),
        ).fetchall(), columns=['rcept_no', 'stock_code', 'rcept_dt', 'report_nm'])
    dart['rcept_dt'] = pd.to_datetime(dart['rcept_dt'])
    pairs = jumps[['stock_code', 'prev_date', 'jump_date']].merge(dart, on='stock_code')
    in_window = pairs[(pairs['rcept_dt'] >= pairs['prev_date']) & (pairs['rcept_dt'] <= pairs['jump_date'])]
    targets = in_window[['stock_code', 'prev_date', 'jump_date']].drop_duplicates().reset_index(drop=True)
    dart = dart[dart['rcept_no'].isin(in_window['rcept_no'])].reset_index(drop=True)
    return targets, dart


def fetch_window(session, stock_code, from_date, to_date):
    '''한 구간의 KIND 검색 결과 전체 (쪽 넘김 포함)'''
    first = kmd.search(session, '', from_date, to_date, 1, stock_code=stock_code)
    found = kmd.TOTAL_PATTERN.search(first)
    total = int(found.group(1).replace(',', '')) if found else 0
    rows = kmd.parse_rows(first)
    for page in range(2, math.ceil(total / 100) + 1):
        time.sleep(INTERVAL)
        rows.extend(kmd.parse_rows(kmd.search(session, '', from_date, to_date, page, stock_code=stock_code)))
    if len(rows) != total:
        print(f'  경고: {stock_code} {from_date}~{to_date} 전체 {total}건 중 {len(rows)}건만 파싱')
    return rows


def collect(targets, raw_path=RAW_PATH, limit=None):
    '''급변일 구간마다 KIND 검색. 결과는 구간마다 파일 끝에 덧붙임 (중단 후 이어 받기)'''
    done = set()
    if raw_path.exists():
        prev = pd.read_csv(raw_path, dtype=str)
        done = set(zip(prev['stock_code'], prev['jump_date']))
    todo = [t for t in targets.itertuples(index=False) if (t.stock_code, t.jump_date.date().isoformat()) not in done]
    if limit:
        todo = todo[:limit]
    print(f'대상 {len(targets):,}건, 이미 받음 {len(done):,}건, 이번 수집 {len(todo):,}건')
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0'
    for i, t in enumerate(todo, 1):
        jump = t.jump_date.date().isoformat()
        rows = fetch_window(session, t.stock_code, t.prev_date.date().isoformat(), jump)
        out = [[t.stock_code, jump, r['acpt_no'], r['time'], r['title']] for r in rows] or [[t.stock_code, jump, '', '', '']]
        pd.DataFrame(out, columns=RAW_COLUMNS).to_csv(
            raw_path, mode='a', header=not raw_path.exists(), index=False, encoding='utf-8-sig')
        if i % 100 == 0:
            print(f'  {i:,}/{len(todo):,}')
        time.sleep(INTERVAL)


def norm_title(title):
    '''DART·KIND 제목을 같은 비교 키로 정리

    - 공백과 앞머리 [기재정정]·[발행조건확정] 등 제거 (KIND 제목에는 이 머리말이 없음)
    - DART "주요사항보고서(유상증자결정)"는 KIND에 괄호 안 이름("유상증자 결정")만 나오므로 안쪽 이름 사용
    - 첫 괄호부터 뒤는 버림: DART "사업보고서 (2021.12)"와 KIND "사업보고서(일반법인)"처럼 괄호 안 표기가 서로 다름
    '''
    t = re.sub(r'^\[[^\]]*\]', '', re.sub(r'\s+', '', str(title)))
    inner = re.match(r'^주요사항보고서\((.+?)\)', t)
    if inner:
        t = inner.group(1)
    return re.split(r'[\(\[]', t, maxsplit=1)[0]


def match(kind, dart):
    '''KIND 검색 결과와 DART 공시를 짝지어 접수 시각 부여. 대응하지 못한 DART 공시는 rcept_time이 빈 값'''
    kind = kind[kind['acpt_no'].notna() & (kind['acpt_no'] != '')].drop_duplicates('acpt_no').copy()
    kind['date'] = pd.to_datetime(kind['time'].str[:10])
    dart = dart.copy()
    # 거래소 공시(9번째 자리 8)만 8 -> 0으로 바꿔 번호로 대응. 그 밖의 공시는 번호 체계가 달라 우연히 같은 번호와 짝지어지지 않게 비워 둠
    exchange = dart['rcept_no'].str[8] == '8'
    dart['kind_no'] = (dart['rcept_no'].str[:8] + '0' + dart['rcept_no'].str[9:]).where(exchange)
    by_no = dart.merge(kind[['stock_code', 'acpt_no', 'time']], left_on=['stock_code', 'kind_no'],
                       right_on=['stock_code', 'acpt_no'], how='left')
    by_no['match_rule'] = by_no['acpt_no'].notna().map({True: 'exchange', False: ''})
    # 나머지: 같은 종목·접수일·제목끼리 번호 순서로 짝짓기
    rest_d = by_no[by_no['acpt_no'].isna()].drop(columns=['acpt_no', 'time'])
    rest_k = kind[~kind['acpt_no'].isin(by_no['acpt_no'])]
    rest_d = rest_d.assign(t=rest_d['report_nm'].map(norm_title)).sort_values('rcept_no')
    rest_k = rest_k.assign(t=rest_k['title'].map(norm_title)).sort_values('acpt_no')
    key = ['stock_code', 'date', 't', 'n']
    rest_d = rest_d.assign(date=rest_d['rcept_dt'], n=rest_d.groupby(['stock_code', 'rcept_dt', 't']).cumcount())
    rest_k = rest_k.assign(n=rest_k.groupby(['stock_code', 'date', 't']).cumcount())
    by_title = rest_d.merge(rest_k[key + ['acpt_no', 'time']], on=key, how='left')
    by_title['match_rule'] = by_title['acpt_no'].notna().map({True: 'title', False: ''})
    out = pd.concat([by_no[by_no['match_rule'] != ''], by_title], ignore_index=True)
    out['rcept_time'] = out['time'].str[11:16]
    out['rcept_dt'] = out['rcept_dt'].dt.date
    return out[OUT_COLUMNS].sort_values('rcept_no').reset_index(drop=True)


def run(limit=None, match_only=False):
    targets, dart = load_targets()
    if not match_only:
        collect(targets, limit=limit)
    kind = pd.read_csv(RAW_PATH, dtype=str)
    # 수집을 끝낸 급변일 구간의 DART 공시만 대응 대상
    done = kind[['stock_code', 'jump_date']].drop_duplicates().astype({'jump_date': 'datetime64[ns]'})
    windows = targets.merge(done, on=['stock_code', 'jump_date'])
    pairs = windows.merge(dart, on='stock_code')
    dart_done = dart[dart['rcept_no'].isin(pairs.loc[(pairs['rcept_dt'] >= pairs['prev_date']) & (pairs['rcept_dt'] <= pairs['jump_date']), 'rcept_no'])]
    out = match(kind, dart_done)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_PATH, index=False, encoding='utf-8-sig')
    print(f'저장: {OUT_PATH} (DART 공시 {len(out):,}건)')
    print(out['match_rule'].replace('', '대응 없음').value_counts().to_string())
    return out


def main():
    parser = argparse.ArgumentParser(description='급변일 구간 공시 접수 시각 수집 (KIND)')
    parser.add_argument('--limit', type=int, default=None, help='이번에 수집할 급변일 수 (시험용)')
    parser.add_argument('--match-only', action='store_true', help='수집 없이 대응만 다시 계산')
    args = parser.parse_args()
    run(args.limit, args.match_only)


if __name__ == '__main__':
    main()
