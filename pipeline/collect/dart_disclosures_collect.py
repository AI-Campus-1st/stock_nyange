"""DART 공시 목록·원문 수집 (최근 5년, API 키 2개 병행)

- 기간: 2021-12-01 ~ 오늘 (월 단위로 나눠 조회. 회사 지정 없는 목록 조회는 3개월 제한)
- 1단계 공시 목록 (`list.json`)
  - 상장사(유가 Y, 코스닥 K, 코넥스 N): 공시 유형 A~J 전체
  - 기타(E): 상장폐지 회사의 과거 공시가 E로 조회되므로 주요사항(B)·거래소(I)만 조회하고
    `corp_codes.csv`의 종목코드 보유 회사(4,021개)만 남김
  - 목록 응답에 유형이 없으므로 조회한 유형(`pblntf_ty`)을 함께 저장
- 2단계 공시 원문 (`document.xml`, 공시 1건당 1회 호출, ZIP 응답)
  - 대상: 주요사항보고서(B) 전체 + 거래소 공시(I) 중 제목에 위험 관련 단어가 있는 공시
  - 최신 공시부터 수집 (RAG는 최근 2~3년을 먼저 사용)
- 결과: `data/raw/dart/disclosures/` (git 미포함)
  - `list.jsonl`: 공시 목록 1건당 1줄, `list_done.jsonl`: 조회를 마친 (시장, 유형, 월)
  - `documents/YYYY/<접수번호>.zip`: 원문, `doc_status.jsonl`: 원문이 없는 공시의 응답 상태
  - `call_count.json`: 날짜·키별 호출 수 (키 값은 기록하지 않고 KEY_1, KEY_2로 표기)
- 키: `.env`의 `DART_API_KEY_1`, `DART_API_KEY_2`. 키마다 작업 스레드 1개가 같은 작업 대기열에서 작업을 가져감
- 일일 한도: 키마다 19,000회. 두 키가 모두 한도에 닿으면 다음 날 0시 5분(한국 시간)까지 대기
- 재시작: 끝난 목록 구간과 받은 원문은 건너뜀
- 증분 수집 (`run_all.py --schedule daily`)
  - 최근 7일과 겹치는 월은 "끝난 구간"이어도 매번 다시 조회 (이번 달은 매일 새 공시가 추가되므로). 이미 저장한 접수번호는 다시 저장하지 않음
  - 원문 단계는 새로 추가된 목록 중 원문이 없는 공시만 호출
  - 원문이 접수보다 늦게 올라오는 공시가 있어, 최근 7일 안에 접수된 공시는 '원문 없음' 응답이 있어도 다시 요청
  - 한도에 닿으면 다음 날까지 대기하지 않고 종료 (`wait_on_limit=False`), 다음 실행 때 이어서 수집
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/dart_disclosures_collect.py`
  - `--stage list` 또는 `--stage docs`로 단계 지정, 시험 실행은 `--max-calls 20`
"""
import argparse
import csv
import json
import queue
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
ENV = dotenv_values(ROOT / '.env')
KEYS = {name: ENV.get(f'DART_API_{name}') for name in ('KEY_1', 'KEY_2')}
BASE_URL = 'https://opendart.fss.or.kr/api'

CORP_PATH = ROOT / 'data' / 'raw' / 'dart' / 'corp_codes.csv'
OUT_DIR = ROOT / 'data' / 'raw' / 'dart' / 'disclosures'
LIST_PATH = OUT_DIR / 'list.jsonl'
LIST_DONE_PATH = OUT_DIR / 'list_done.jsonl'
DOC_DIR = OUT_DIR / 'documents'
DOC_STATUS_PATH = OUT_DIR / 'doc_status.jsonl'
COUNT_PATH = OUT_DIR / 'call_count.json'

START = date(2021, 12, 1)
REFRESH_DAYS = 7  # 오늘부터 이 일수 이전과 겹치는 월은 매번 다시 조회. 원문이 없던 공시를 다시 요청하는 기간도 같음
LISTED_CLASSES = ('Y', 'K', 'N')
ALL_TYPES = tuple('ABCDEFGHIJ')
DELISTED_TYPES = ('B', 'I')  # 기타(E) 법인은 주요사항·거래소 공시만 조회
DAILY_LIMIT = 19000  # 키당 안내 한도 20,000회에서 여유분 제외
CALL_INTERVAL = 0.2
KST = timezone(timedelta(hours=9))

# 거래소 공시(I) 중 원문을 받을 위험 관련 제목 단어
RISK_WORDS = (
    '관리종목', '상장적격성', '상장폐지', '불성실공시', '매매거래정지', '거래정지', '투자주의환기',
    '투자경고', '투자위험', '감사의견', '감사보고서', '회생', '파산', '부도', '횡령', '배임',
    '해산', '영업정지', '자본잠식', '최대주주변경', '최대주주 변경', '공시번복', '공시불이행',
)

lock = threading.Lock()


class LimitReached(Exception):
    """이 키의 오늘 호출 한도 도달"""


class KeyDisabled(Exception):
    """인증키 오류로 이 키 사용 중지"""


def log(message):
    """시각을 붙여 출력 (백그라운드 로그 파일에 바로 기록되도록 flush)"""
    print(f'[{datetime.now(KST):%Y-%m-%d %H:%M:%S}] {message}', flush=True)


def today():
    return datetime.now(KST).strftime('%Y-%m-%d')


def load_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def append(path, record):
    """여러 스레드가 같은 파일에 쓰므로 잠금 후 1줄 추가"""
    with lock, open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')


def read_jsonl(path):
    if not path.exists():
        return []
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


class Counter:
    """날짜·키별 호출 수 기록. 시험 실행용 전체 호출 상한 포함"""

    def __init__(self, max_calls=None):
        self.counts = load_json(COUNT_PATH, {})
        self.max_calls = max_calls
        self.session_calls = 0

    def used(self, name):
        return self.counts.get(today(), {}).get(name, 0)

    def take(self, name):
        """호출 1회를 기록. 한도면 LimitReached, 시험 상한이면 SystemExit"""
        with lock:
            if self.max_calls is not None and self.session_calls >= self.max_calls:
                raise SystemExit
            if self.used(name) >= DAILY_LIMIT:
                raise LimitReached
            day = self.counts.setdefault(today(), {})
            day[name] = day.get(name, 0) + 1
            self.session_calls += 1
            COUNT_PATH.write_text(json.dumps(self.counts, ensure_ascii=False, indent=1), encoding='utf-8')


def request(counter, name, endpoint, params, raw=False):
    """API 1회 호출 (일시 오류는 최대 5회 재시도). raw=True면 응답 바이트를 돌려줌"""
    params = {**params, 'crtfc_key': KEYS[name]}
    for attempt in range(5):
        counter.take(name)
        try:
            res = requests.get(f'{BASE_URL}/{endpoint}', params=params, timeout=60)
            content = res.content
        except requests.RequestException as error:
            log(f'{name} 요청 실패({attempt + 1}/5): {error}')
            time.sleep(30 * (attempt + 1))
            continue
        finally:
            time.sleep(CALL_INTERVAL)
        if raw and content[:2] == b'PK':  # ZIP 파일 = 원문 정상 응답
            return '000', content
        if raw:
            match = re.search(rb'<status>(\d+)</status>', content)
            status = match.group(1).decode() if match else 'unknown'
            data = None
        else:
            data = res.json()
            status = data.get('status')
        if status == '020':
            raise LimitReached
        if status in ('010', '011', '012', '901'):
            raise KeyDisabled(status)
        if status in ('800', '900'):  # 시스템 점검, 정의되지 않은 오류
            log(f'{name} status {status}. 10분 후 재시도')
            time.sleep(600)
            continue
        return status, (content if raw else data)
    raise RuntimeError(f'{endpoint} 5회 연속 실패: {params.get("rcept_no") or params.get("bgn_de")}')


def months(start, end):
    """수집 기간을 월 단위 (시작일, 종료일) 문자열로 나눔"""
    cur = start
    while cur <= end:
        nxt = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        yield cur.strftime('%Y%m%d'), min(nxt - timedelta(days=1), end).strftime('%Y%m%d')
        cur = nxt


def list_tasks(done, end, refresh_from):
    '''조회할 (시장, 유형, 월 시작일, 월 종료일) 목록

    - done: 이미 끝난 (시장, 유형, 월 시작일)
    - refresh_from 이후 날짜가 포함된 월은 done이어도 다시 조회
    '''
    refresh = refresh_from.strftime('%Y%m%d')
    return [(cls, ty, bgn, last) for bgn, last in months(START, end)
            for cls in LISTED_CLASSES + ('E',)
            for ty in (ALL_TYPES if cls != 'E' else DELISTED_TYPES)
            if (cls, ty, bgn) not in done or last >= refresh]


def load_targets():
    """종목코드가 있는 회사의 DART 고유번호 (상장사 + 상장폐지사)"""
    with open(CORP_PATH, encoding='utf-8-sig', newline='') as f:
        return {r['corp_code'] for r in csv.DictReader(f) if r['stock_code'].strip()}


def list_task(counter, name, task, state):
    """(시장, 유형, 월) 1개 구간의 모든 페이지를 받아 저장"""
    cls, ty, bgn, end = task
    page, total_page = 1, 1
    while page <= total_page:
        status, data = request(counter, name, 'list.json', {
            'bgn_de': bgn, 'end_de': end, 'corp_cls': cls, 'pblntf_ty': ty,
            'page_no': page, 'page_count': 100,
        })
        if status == '013':  # 조회 결과 없음
            break
        if status != '000':
            raise RuntimeError(f'list status {status}: {task}')
        total_page = data.get('total_page', 1)
        for item in data.get('list', []):
            if cls == 'E' and item['corp_code'] not in state['targets']:
                continue
            with lock:
                if item['rcept_no'] in state['seen']:
                    continue
                state['seen'].add(item['rcept_no'])
            append(LIST_PATH, {**item, 'pblntf_ty': ty, 'query_cls': cls})
        page += 1
    append(LIST_DONE_PATH, {'cls': cls, 'ty': ty, 'bgn': bgn})


def doc_task(counter, name, item, state):
    """공시 1건 원문 저장. 원문이 없으면 상태만 기록"""
    status, content = request(counter, name, 'document.xml', {'rcept_no': item['rcept_no']}, raw=True)
    if status == '000':
        path = DOC_DIR / item['rcept_dt'][:4] / f"{item['rcept_no']}.zip"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    elif item['rcept_no'] not in state['no_doc']:  # 다시 요청한 공시는 이미 기록되어 있음
        append(DOC_STATUS_PATH, {'rcept_no': item['rcept_no'], 'status': status})


def worker(name, tasks, run, counter, state, stopped):
    """키 1개로 대기열의 작업을 처리. 한도에 닿으면 작업을 되돌려 놓고 종료"""
    while True:
        try:
            task = tasks.get_nowait()
        except queue.Empty:
            return
        try:
            run(counter, name, task, state)
        except LimitReached:
            tasks.put(task)
            log(f'{name} 오늘 한도 도달 (오늘 {counter.used(name)}회)')
            return
        except KeyDisabled as error:
            tasks.put(task)
            stopped.add(name)
            log(f'{name} 인증키 오류 status {error}. 이 키 사용 중지')
            return
        except SystemExit:
            tasks.put(task)
            return
        with lock:
            state['done'] += 1
            if state['done'] % 500 == 0:
                used = ', '.join(f'{n} {counter.used(n)}' for n in KEYS)
                log(f'{state["label"]} 진행 {state["done"]}/{state["total"]}, 오늘 호출 {used}')


def run_stage(label, task_list, run, counter, state, wait_on_limit=True):
    """작업 목록을 두 키로 처리. 두 키가 모두 한도에 닿으면 다음 날까지 대기 후 이어서 처리 (wait_on_limit=False면 종료)"""
    tasks = queue.Queue()
    for task in task_list:
        tasks.put(task)
    state.update({'label': label, 'done': 0, 'total': len(task_list)})
    stopped = set()
    log(f'{label} 시작: {len(task_list)}건')
    while not tasks.empty():
        active = [n for n in KEYS if KEYS[n] and n not in stopped and counter.used(n) < DAILY_LIMIT]
        if not active:
            if len(stopped) == len(KEYS):
                raise SystemExit('사용 가능한 키 없음')
            if not wait_on_limit:
                log(f'두 키 모두 오늘 한도 도달로 종료: {label} {tasks.qsize()}건 남음. 다음 실행 때 이어서 수집')
                return
            now = datetime.now(KST)
            resume = (now + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
            log(f'두 키 모두 오늘 한도 도달. {resume:%m-%d %H:%M}까지 대기')
            time.sleep((resume - now).total_seconds())
            continue
        threads = [threading.Thread(target=worker, args=(n, tasks, run, counter, state, stopped)) for n in active]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if counter.max_calls is not None and counter.session_calls >= counter.max_calls:
            log(f'시험 실행 종료: {counter.session_calls}회 호출, {label} {state["done"]}건 처리')
            raise SystemExit
    log(f'{label} 완료: {state["done"]}건')


def stage_list(counter, wait_on_limit=True):
    done = {(r['cls'], r['ty'], r['bgn']) for r in read_jsonl(LIST_DONE_PATH)}
    end = datetime.now(KST).date()
    tasks = list_tasks(done, end, end - timedelta(days=REFRESH_DAYS))
    state = {'targets': load_targets(), 'seen': {r['rcept_no'] for r in read_jsonl(LIST_PATH)}}
    run_stage('공시 목록', tasks, list_task, counter, state, wait_on_limit)


def doc_targets(items, saved, no_doc, retry_from):
    '''원문을 요청할 공시 목록 (최신 접수번호부터)

    - items: 공시 목록, saved: 원문을 받은 접수번호, no_doc: 원문이 없다고 응답한 접수번호
    - no_doc이어도 retry_from 이후 접수된 공시는 다시 요청 (원문이 접수보다 늦게 올라오는 경우)
    '''
    retry = retry_from.strftime('%Y%m%d')
    targets = [r for r in items
               if (r['pblntf_ty'] == 'B' or (r['pblntf_ty'] == 'I' and any(w in r['report_nm'] for w in RISK_WORDS)))
               and r['rcept_no'] not in saved
               and (r['rcept_no'] not in no_doc or r['rcept_dt'] >= retry)]
    return sorted(targets, key=lambda r: r['rcept_no'], reverse=True)


def stage_docs(counter, wait_on_limit=True):
    saved = {p.stem for p in DOC_DIR.glob('*/*.zip')}
    no_doc = {r['rcept_no'] for r in read_jsonl(DOC_STATUS_PATH)}
    retry_from = datetime.now(KST).date() - timedelta(days=REFRESH_DAYS)
    items = doc_targets(read_jsonl(LIST_PATH), saved, no_doc, retry_from)
    run_stage('공시 원문', items, doc_task, counter, {'no_doc': no_doc}, wait_on_limit)


def run(stage='all', max_calls=None, wait_on_limit=True):
    '''공시 목록·원문 수집

    - stage: list(목록만), docs(원문만), all(목록 후 원문)
    - max_calls: 시험 실행용 최대 호출 수 (두 키 합계)
    - wait_on_limit: 두 키가 모두 한도에 닿으면 다음 날까지 대기(True) 또는 종료(False)
    '''
    if not all(KEYS.values()):
        raise SystemExit('.env에 DART_API_KEY_1, DART_API_KEY_2가 모두 있어야 함')
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    counter = Counter(max_calls)
    try:
        if stage in ('list', 'all'):
            stage_list(counter, wait_on_limit)
        if stage in ('docs', 'all'):
            stage_docs(counter, wait_on_limit)
        log('수집 완료')
    except SystemExit as exit_:
        if exit_.code:
            log(str(exit_.code))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', choices=('list', 'docs', 'all'), default='all')
    parser.add_argument('--max-calls', type=int, default=None, help='시험 실행용 최대 호출 수 (두 키 합계)')
    args = parser.parse_args()
    run(args.stage, args.max_calls)
