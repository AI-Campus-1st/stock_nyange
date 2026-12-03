'''금융위원회 기업기본정보(기업개요) 수집

- API: 공공데이터포털 `GetCorpBasicInfoService_V2/getCorpOutline_V2` (`.env`의 `DATA_GO_KR_API_KEY`)
  - 공공데이터포털에서 이 서비스의 활용신청이 따로 필요 (안 하면 403 SERVICE_KEY_IS_NOT_REGISTERED_ERROR)
- 대상 회사를 지정해 조회하려면 법인등록번호(crno)가 필요하고 회사명 조회는 부분 일치라 부정확
  → 전체(약 130만 행)를 10,000행씩 받아 DART 대상 회사만 남김
  - 대상: `data/raw/dart/corp_codes.csv`에서 종목코드가 있는 회사 (DART 재무제표 수집 대상과 같음)
  - 연결 키: 응답의 `fssCorpUnqNo`(금융감독원 고유번호) = DART `corp_code`
- 한 회사에 날짜별 이력 행이 여러 개 있으므로 모두 저장하고, 적재 시 `lastOpegDt`가 가장 늦은 행 사용
- 결과: `data/raw/fsc/corp_outline.jsonl` (git 미포함). 다 받은 뒤 파일을 바꿔 써서 중간 실패 시 이전 파일 유지
- 소요: 131회 호출, 회당 5초 안팎 (약 10~15분)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/fsc_corp_info.py`
'''
import csv
import json
import time
from pathlib import Path
from urllib.parse import unquote

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
ENV = dotenv_values(ROOT / '.env')
URL = 'https://apis.data.go.kr/1160100/service/GetCorpBasicInfoService_V2/getCorpOutline_V2'
CORP_PATH = ROOT / 'data' / 'raw' / 'dart' / 'corp_codes.csv'
OUT_PATH = ROOT / 'data' / 'raw' / 'fsc' / 'corp_outline.jsonl'
PAGE_SIZE = 10_000


def target_codes(path=CORP_PATH):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return {r['corp_code'] for r in csv.DictReader(f) if r['stock_code'].strip()}


def fetch_page(page, key):
    params = {'serviceKey': key, 'resultType': 'json', 'numOfRows': PAGE_SIZE, 'pageNo': page}
    for attempt in range(4):
        try:
            res = requests.get(URL, params=params, timeout=120)
            res.raise_for_status()
            body = res.json()['response']['body']
            return body['totalCount'], (body.get('items') or {}).get('item', [])
        except (requests.RequestException, ValueError, KeyError):
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f'{page}쪽 호출 실패')


def run():
    key = unquote(ENV.get('DATA_GO_KR_API_KEY') or '')  # 포털의 인코딩 키를 그대로 넘기면 이중 인코딩
    if not key:
        raise SystemExit('.env에 DATA_GO_KR_API_KEY가 없음')
    targets = target_codes()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_PATH.with_suffix('.tmp')
    kept, page, pages, start = 0, 1, None, time.time()
    with open(tmp, 'w', encoding='utf-8') as f:
        while pages is None or page <= pages:
            total, items = fetch_page(page, key)
            pages = -(-total // PAGE_SIZE)  # 올림 나눗셈
            for it in items:
                if it.get('fssCorpUnqNo') in targets:
                    f.write(json.dumps(it, ensure_ascii=False) + '\n')
                    kept += 1
            if page % 10 == 0 or page == pages:
                print(f'{page}/{pages}쪽, 대상 행 {kept:,} ({time.time() - start:.0f}초)', flush=True)
            page += 1
            time.sleep(0.2)
    tmp.replace(OUT_PATH)
    print(f'완료: 전체 {total:,}행 중 대상 회사 행 {kept:,}', flush=True)


if __name__ == '__main__':
    run()
