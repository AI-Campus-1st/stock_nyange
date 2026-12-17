'''KIND 투자유의사항 관리종목 현재 목록 수집 (일 스냅샷)

- 용도: 실데이터 문항 출제 대상에서 관리종목 제외 (`docs/quiz/quiz_pipeline_spec.md` 3장)
- 출처: KIND 투자유의사항 > 관리종목 (`docs/data_spec.md` 4-5 "KIND 관리종목")
  - 화면 목록(`forward=adminissue_sub`)에는 종목코드가 없어 엑셀 다운로드 응답(`forward=adminissue_down`)을 사용
  - 엑셀 응답은 EUC-KR HTML 표 (종목명, 종목코드, 지정일, 지정사유)이며 시장 열이 없어 시장별(1 유가, 2 코스닥)로 따로 요청
  - 현재 지정 종목만 제공. 과거 지정·해제 이력은 이 메뉴로 재구성할 수 없으므로 매일 스냅샷을 쌓아 이력으로 사용
- KIND는 클라우드 IP를 차단하므로 국내 IP(팀원 PC)에서 실행 (`run_all.py --schedule local`)
- 결과: `data/raw/kind/market_actions/managed_<스냅샷일>.csv` (git 미포함)
  - 열: `stock_code`, `corp_name`, `market`, `action_type`(managed), `designated_on`, `reason_raw`, `snapshot_on`
  - `raw_market_actions` 테이블 열과 같은 이름. 같은 날 다시 실행하면 파일을 덮어씀
- 수집 원문(지정 사유)은 서비스 화면에 그대로 재게시하지 않음 (`docs/data_spec.md` KIND 이용 조건)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/kind_market_actions.py`
'''
import html
import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

URL = 'https://kind.krx.co.kr/investwarn/adminissue.do'
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'data' / 'raw' / 'kind' / 'market_actions'
MARKETS = {'1': 'KOSPI', '2': 'KOSDAQ'}  # KIND marketType 코드 -> raw_prices.market 표기
INTERVAL = 1.0  # 요청 간격(초)
COLUMNS = ['stock_code', 'corp_name', 'market', 'action_type', 'designated_on', 'reason_raw', 'snapshot_on']

# 엑셀 응답의 데이터 행: 종목명, 종목코드, 지정일, 지정사유 순서의 td 4개
ROW_PATTERN = re.compile(
    r'<tr>\s*<td[^>]*>(?P<name>[^<]*)</td>\s*<td[^>]*>(?P<code>[0-9A-Z]{6})</td>\s*'
    r'<td[^>]*>(?P<date>\d{4}-\d{2}-\d{2})</td>\s*<td[^>]*>(?P<reason>[^<]*)</td>\s*</tr>',
    re.S,
)
TOTAL_PATTERN = re.compile(r'전체 <em>([\d,]+)</em>건')


def request(session, market_code, forward):
    '''관리종목 목록 요청. 빈 값 파라미터도 함께 보내야 정상 응답'''
    data = {
        'method': 'searchAdminIssueSub', 'forward': forward, 'currentPageSize': '3000', 'pageIndex': '1',
        'orderMode': '', 'orderStat': '', 'searchMode': '', 'searchCodeType': '',
        'marketType': market_code, 'repIsuSrtCd': '', 'searchCorpName': '',
    }
    res = session.post(URL, data=data, timeout=30)
    res.raise_for_status()
    # 응답 헤더의 charset 기준으로 디코딩 (화면은 UTF-8, 엑셀은 EUC-KR)
    text = res.content.decode(res.encoding or 'utf-8', errors='replace')
    if '잠시 후 다시 이용해 주세요' in text:
        raise RuntimeError(f'marketType={market_code}: KIND 접속 제한 응답')
    return text


def parse_rows(text, market, snapshot_on):
    rows = []
    for m in ROW_PATTERN.finditer(text):
        rows.append({
            'stock_code': m.group('code'), 'corp_name': html.unescape(m.group('name')).strip(),
            'market': market, 'action_type': 'managed', 'designated_on': m.group('date'),
            'reason_raw': html.unescape(m.group('reason')).strip(), 'snapshot_on': snapshot_on,
        })
    return rows


def screen_total(session, market_code):
    '''화면 목록의 전체 건수 (엑셀 파싱 누락 확인용)'''
    found = TOTAL_PATTERN.search(request(session, market_code, 'adminissue_sub'))
    return int(found.group(1).replace(',', '')) if found else None


def collect(snapshot_on=None):
    snapshot_on = snapshot_on or date.today().isoformat()
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0'
    rows = []
    for code, market in MARKETS.items():
        parsed = parse_rows(request(session, code, 'adminissue_down'), market, snapshot_on)
        time.sleep(INTERVAL)
        total = screen_total(session, code)
        time.sleep(INTERVAL)
        if total is not None and total != len(parsed):
            print(f'  경고: {market} 화면 {total}건, 엑셀 파싱 {len(parsed)}건')
        print(f'{market} 관리종목 {len(parsed)}건')
        rows.extend(parsed)
    return pd.DataFrame(rows, columns=COLUMNS)


def run(snapshot_on=None, out_dir=OUT_DIR):
    df = collect(snapshot_on)
    if df.empty:
        raise RuntimeError('관리종목 목록이 비어 있음: KIND 응답 형식 변경 또는 접속 차단 확인 필요')
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f'managed_{df["snapshot_on"].iloc[0]}.csv'
    df.to_csv(path, index=False, encoding='utf-8-sig')
    print(f'저장: {path} ({len(df)}건)')
    return path


if __name__ == '__main__':
    run()
