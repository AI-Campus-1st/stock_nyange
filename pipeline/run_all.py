'''전체 파이프라인 순차 실행 진입점

- 실행 주기(schedule)별 단계 목록(`STEPS`)을 위에서부터 순서대로 실행
  - daily: 매일 cron 실행 (시세, 금감원 보도자료, 국고채 금리, 공시 목록·원문, 각 적재, 공시 본문 추출)
  - weekly: 매주 cron 실행 (고유번호, 기업기본정보, 재무제표·감사의견과 그 적재, 단어 문항 용례 후보 증분 추출)
  - local: KIND가 클라우드 IP를 차단하므로 팀원 PC에서 수동 실행 (관리종목 지정 공시, 상장폐지사유 감사의견)
- 한 단계가 실패해도 기록 후 다음 단계를 계속 실행하고, 실패한 단계가 있으면 종료 코드 1로 끝냄
- 로그: 단계 시작·완료·실패를 화면과 `data/logs/run_all.log`에 함께 기록 (실패 시 오류 내용 전체 포함)
  - 각 단계의 진행 출력은 화면에만 나오므로 cron에서는 출력을 파일로 넘겨 보관
- 각 단계는 단독 실행 가능하며, 재실행해도 이미 받은 데이터는 건너뛰고 DB에는 upsert로 중복 없이 적재
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/run_all.py --schedule daily`
  - 일부 단계만: `--only collect_prices load_disclosures`
'''
import argparse
import logging
import sys
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / 'data' / 'logs' / 'run_all.log'

# 수집 스크립트끼리 같은 폴더 기준으로 import하므로 collect·process 폴더를 경로에 추가
sys.path.insert(0, str(Path(__file__).resolve().parent / 'collect'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'process'))

import dart_audit_opinions  # noqa: E402
import dart_corp_codes  # noqa: E402
import dart_disclosures_collect  # noqa: E402
import dart_full_collect  # noqa: E402
import disclosure_body  # noqa: E402
import ecos_rates  # noqa: E402
import extract_term_examples  # noqa: E402
import fsc_corp_info  # noqa: E402
import fsc_daily_prices  # noqa: E402
import fss_press  # noqa: E402
import kind_managed_disclosures  # noqa: E402
import load_raw  # noqa: E402

# (단계 이름, 실행 함수). cron 실행은 한도에 닿으면 대기하지 않고 종료해 다음 실행과 겹치지 않게 함
STEPS = {
    'daily': [
        ('collect_prices', fsc_daily_prices.run),
        ('collect_press_fss', fss_press.run),
        ('load_press', partial(load_raw.run, ['press'])),
        ('collect_rates', ecos_rates.run),
        ('load_rates', partial(load_raw.run, ['indicators'])),
        ('collect_disclosures', partial(dart_disclosures_collect.run, wait_on_limit=False)),
        ('load_disclosures', partial(load_raw.run, ['disclosures'])),
        ('extract_disclosure_body', disclosure_body.run),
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
    'local': [
        ('collect_kind', kind_managed_disclosures.run),
        ('collect_delisting_audit', dart_audit_opinions.run),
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


def run_steps(steps):
    '''단계를 순서대로 실행하고 실패한 단계 이름 목록을 반환

    - SystemExit(키 없음 등 스크립트가 직접 중단한 경우)도 실패로 기록하고 다음 단계 진행
    - KeyboardInterrupt(Ctrl+C)는 전체 실행을 멈춤
    '''
    failed = []
    for name, step in steps:
        logger.info(f'{name} 시작')
        try:
            step()
        except (Exception, SystemExit) as error:
            failed.append(name)
            logger.exception(f'{name} 실패: {error!r}')
            continue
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
    logger.info(f'--schedule {args.schedule} 시작: {", ".join(name for name, _ in steps)}')
    failed = run_steps(steps)
    if failed:
        logger.error(f'--schedule {args.schedule} 종료: 실패 {len(failed)}단계 ({", ".join(failed)})')
        return 1
    logger.info(f'--schedule {args.schedule} 종료: 전체 성공')
    return 0


if __name__ == '__main__':
    sys.exit(main())
