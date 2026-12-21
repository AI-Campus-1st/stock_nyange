'''전체 파이프라인 순차 실행 진입점

- 실행 주기(schedule)별 단계 목록(`STEPS`)을 위에서부터 순서대로 실행
  - daily: 매일 cron 실행 (한국거래소 시세·KOSPI·KOSDAQ 지수(공공데이터포털 금융위원회 API), 금감원 보도자료 API, 금융위·정책브리핑·소비자경보 보도자료 크롤링, 국고채 금리,
    공시 목록·원문, 각 적재, 공시 본문 추출, 업종 대장주·트렌드 계산과 적재, 미래에셋증권 애널리스트 의견 목록과 적재, 업계 분석 LLM 요약본,
    챗봇 검색 자료 증분 임베딩)
  - weekly: 매주 cron 실행 (고유번호, 기업기본정보, 재무제표·감사의견과 그 적재, 단어 문항 용례 후보 증분 추출)
  - community: 30분 간격 cron 실행 (커뮤니티 글·댓글 DB 스캔 재판별). 잠금이 schedule별이라 daily와 겹쳐도 함께 실행
  - news: 매일 08:00 KST cron 실행 (오늘의 뉴스 카드와 오늘의 문제 LLM 생성). daily보다 먼저 실행해 장 시작 전에 카드 준비
  - local: KIND·한국거래소 홈페이지가 클라우드 IP를 차단하므로 팀원 PC에서 수동 실행
    (관리종목 지정 공시, 관리종목 현재 목록, 상장폐지사유 감사의견, 한국거래소 보도자료)
  - 보류: pykrx KOSPI 투자지표(PER·PBR·배당수익률, `pykrx_collect.py fundamental`, `load_raw.py pykrx_indicators`)는
    현재 출처(금융위원회 데이터셋)에 없고 사용하는 곳이 없어 daily에서 제외. 필요하면 수동 실행
  - 미등록: docs/tech_spec.md 6-1의 5 build_corp_master, 6 classify_disclosures, 9 price_jumps, 10 build_questions는
    단계별 모듈이 준비되면 등록 (5·6은 모듈 없음 또는 파일 결과만 만드는 시제품, 9·10은 수동 실행 적재이며 10은 jump_cause만 구현)
- 한 단계가 실패해도 기록 후 다음 단계를 계속 실행하고, 실패한 단계가 있으면 종료 코드 1로 끝냄
- 중복 실행 방지: 같은 schedule이 이미 실행 중이면(`data/logs/run_all_<schedule>.lock` 잠금) 바로 종료 코드 2로 끝냄
  - 운영체제 파일 잠금이라 프로세스가 비정상 종료되어도 잠금이 자동으로 풀림
- 로그: 단계 시작·완료·실패를 화면과 `data/logs/run_all.log`에 함께 기록 (실패 시 오류 내용 전체 포함)
  - 각 단계의 진행 출력은 화면에만 나오므로 cron에서는 출력을 파일로 넘겨 보관 (`pipeline/crontab.example`)
- 실행 기록: 단계마다 DB `pipeline_runs`에 시작·종료 시각과 성공 여부 기록 (데이터 갱신 지연 표시 근거)
  - DB에 기록하지 못해도 수집은 계속 진행 (로그에만 경고)
- 각 단계는 단독 실행 가능하며, 재실행해도 이미 받은 데이터는 건너뛰고 DB에는 upsert로 중복 없이 적재
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/run_all.py --schedule daily`
  - 일부 단계만: `--only collect_prices load_disclosures`
'''
import argparse
import logging
import sys
from contextlib import contextmanager
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / 'data' / 'logs' / 'run_all.log'

# 수집 스크립트끼리 같은 폴더 기준으로 import하므로 collect·process 폴더를 경로에 추가
sys.path.insert(0, str(Path(__file__).resolve().parent / 'collect'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'process'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'llm'))

import analyst_summary  # noqa: E402
import dart_audit_opinions  # noqa: E402
import dart_corp_codes  # noqa: E402
import dart_disclosures_collect  # noqa: E402
import dart_full_collect  # noqa: E402
import disclosure_body  # noqa: E402
import ecos_rates  # noqa: E402
import extract_term_examples  # noqa: E402
import fsc_corp_info  # noqa: E402
import fsc_index  # noqa: E402
import fss_press  # noqa: E402
import kind_managed_disclosures  # noqa: E402
import kind_market_actions  # noqa: E402
import krx_daily_prices  # noqa: E402
import load_raw  # noqa: E402
import mirae_analyst  # noqa: E402
import press_collect  # noqa: E402
import pykrx_collect  # noqa: E402
import rag_index  # noqa: E402
import reward_options  # noqa: E402
import scan_community  # noqa: E402
import news_brief  # noqa: E402
import sector_trend  # noqa: E402

# (단계 이름, 실행 함수). cron 실행은 한도에 닿으면 대기하지 않고 종료해 다음 실행과 겹치지 않게 함
STEPS = {
    'daily': [
        ('collect_prices', krx_daily_prices.run),  # 한국거래소 일별 시세 (금융위원회_주식시세정보)
        ('load_prices', partial(load_raw.run, ['prices'])),
        ('collect_index', fsc_index.run),  # KOSPI·KOSDAQ 지수 (금융위원회_지수시세정보)
        ('load_index', partial(load_raw.run, ['market_index'])),
        ('sector_trend', sector_trend.run),  # KRICS 업종 파일(data/raw/krx/krics) 필요
        ('reward_options', reward_options.run),  # 수료 보상 지급 종목 = 업종별 시가총액 1위
        ('collect_press_fss', fss_press.run),
        ('load_press', partial(load_raw.run, ['press'])),
        ('collect_press_crawl', press_collect.run),
        ('collect_rates', ecos_rates.run),
        ('load_rates', partial(load_raw.run, ['indicators'])),
        ('collect_disclosures', partial(dart_disclosures_collect.run, wait_on_limit=False)),
        ('load_disclosures', partial(load_raw.run, ['disclosures'])),
        ('extract_disclosure_body', disclosure_body.run),
        ('collect_analyst', mirae_analyst.run),  # 심화 F-54. 첫 실행은 최근 1개월치
        ('load_analyst', partial(load_raw.run, ['analyst'])),
        ('summarize_analyst', analyst_summary.run),  # 심화 F-54. 업계 분석 LLM 요약본 (하루 1회)
        ('embed_documents', rag_index.run),  # 6-1의 11단계. 공시 본문·보도자료 적재 뒤, 바뀐 문서만 임베딩
    ],
    'weekly': [
        ('collect_corp_codes', dart_corp_codes.run),
        ('load_corp_codes', partial(load_raw.run, ['corp_codes'])),
        ('collect_corp_info', fsc_corp_info.run),
        ('load_corp_info', partial(load_raw.run, ['corp_info'])),
        ('collect_financials', partial(dart_full_collect.run, wait_on_limit=False)),
        ('load_financials', partial(load_raw.run, ['financials', 'audit'])),
        ('scan_term_examples', extract_term_examples.run),  # 단어 문항 용례 후보 증분 추출 (매일 적재한 공시·보도자료 반영)
    ],
    'community': [
        ('scan_community', scan_community.run),  # 심화 F-48·F-49. 커뮤니티 글·댓글 재판별 (30분 간격)
    ],
    'news': [
        ('build_news_briefs', news_brief.run),  # 필수 F-57. 오늘의 뉴스 카드·오늘의 문제 (매일 08:00 KST)
    ],
    'local': [
        ('collect_kind', kind_managed_disclosures.run),
        ('collect_kind_managed_list', kind_market_actions.run),  # 관리종목 현재 목록 스냅샷 (실데이터 문항 출제 대상 제외)
        ('collect_delisting_audit', dart_audit_opinions.run),
        ('collect_press_krx', partial(press_collect.run, ['krx'])),
    ],
}

logger = logging.getLogger('run_all')


def setup_logging(log_path=LOG_PATH):
    '''화면과 로그 파일에 같은 내용을 기록'''
    log_path.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter('[%(asctime)s] %(levelname)s %(message)s', '%Y-%m-%d %H:%M:%S')
    logger.handlers.clear()
    for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_path, encoding='utf-8')):
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # 라이브러리(pykrx 등)가 루트 로거에 기본 출력을 붙여도 같은 줄이 두 번 나오지 않게 함


@contextmanager
def schedule_lock(schedule, lock_dir=LOG_PATH.parent):
    '''같은 schedule의 동시 실행을 막는 파일 잠금. 이미 잠겨 있으면 False를 넘김

    - Linux(EC2·Docker)는 fcntl.flock, Windows는 msvcrt.locking 사용
    - 잠금은 열린 파일에 걸리므로 프로세스가 끝나면(비정상 종료 포함) 운영체제가 해제
    '''
    lock_dir.mkdir(parents=True, exist_ok=True)
    handle = open(lock_dir / f'run_all_{schedule}.lock', 'a+')
    try:
        try:
            if sys.platform == 'win32':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        handle.close()


class RunRecorder:
    '''단계별 실행 기록을 DB pipeline_runs에 남김. DB 연결이 안 되면 기록만 건너뜀'''

    def __init__(self, schedule):
        self.schedule = schedule
        try:
            self.conn = load_raw.connect()
            self.conn.autocommit = True
        except Exception as error:  # noqa: BLE001 - 기록 실패가 수집을 막지 않게
            logger.warning(f'실행 기록 DB 연결 실패, 기록 없이 진행: {error!r}')
            self.conn = None

    def start(self, step):
        if self.conn is None:
            return None
        try:
            return self.conn.execute('INSERT INTO pipeline_runs (schedule, step) VALUES (%s, %s) RETURNING run_id',
                                     (self.schedule, step)).fetchone()[0]
        except Exception as error:  # noqa: BLE001
            logger.warning(f'{step} 실행 기록 실패: {error!r}')
            return None

    def finish(self, run_id, error=None):
        if self.conn is None or run_id is None:
            return
        try:
            self.conn.execute('UPDATE pipeline_runs SET status = %s, finished_at = now(), error = %s WHERE run_id = %s',
                              ('failed' if error else 'success', error, run_id))
        except Exception as db_error:  # noqa: BLE001
            logger.warning(f'실행 기록 갱신 실패: {db_error!r}')

    def close(self):
        if self.conn is not None:
            self.conn.close()


def run_steps(steps, recorder=None):
    '''단계를 순서대로 실행하고 실패한 단계 이름 목록을 반환

    - SystemExit(키 없음 등 스크립트가 직접 중단한 경우)도 실패로 기록하고 다음 단계 진행
    - KeyboardInterrupt(Ctrl+C)는 전체 실행을 멈춤
    - recorder가 있으면 단계마다 DB에 시작·종료 기록 (오류는 앞 500자만)
    '''
    failed = []
    for name, step in steps:
        logger.info(f'{name} 시작')
        run_id = recorder.start(name) if recorder else None
        try:
            step()
        except (Exception, SystemExit) as error:
            failed.append(name)
            logger.exception(f'{name} 실패: {error!r}')
            if recorder:
                recorder.finish(run_id, repr(error)[:500])
            continue
        if recorder:
            recorder.finish(run_id)
        logger.info(f'{name} 완료')
    return failed


def main(argv=None):
    parser = argparse.ArgumentParser(description='파이프라인 단계 순차 실행')
    parser.add_argument('--schedule', choices=list(STEPS), required=True, help='실행 주기')
    parser.add_argument('--only', nargs='+', metavar='STEP', help='지정한 단계만 실행 (단계 이름)')
    args = parser.parse_args(argv)

    steps = STEPS[args.schedule]
    if args.only:
        unknown = set(args.only) - {name for name, _ in steps}
        if unknown:
            parser.error(f'{args.schedule}에 없는 단계: {", ".join(sorted(unknown))}')
        steps = [(name, step) for name, step in steps if name in args.only]

    setup_logging()
    with schedule_lock(args.schedule) as acquired:
        if not acquired:
            logger.warning(f'--schedule {args.schedule} 이미 실행 중이라 이번 실행은 건너뜀')
            return 2
        logger.info(f'--schedule {args.schedule} 시작: {", ".join(name for name, _ in steps)}')
        recorder = RunRecorder(args.schedule)
        try:
            failed = run_steps(steps, recorder)
        finally:
            recorder.close()
    if failed:
        logger.error(f'--schedule {args.schedule} 종료: 실패 {len(failed)}단계 ({", ".join(failed)})')
        return 1
    logger.info(f'--schedule {args.schedule} 종료: 전체 성공')
    return 0


if __name__ == '__main__':
    sys.exit(main())
