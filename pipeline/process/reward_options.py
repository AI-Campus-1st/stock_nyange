'''수료 보상 지급 종목 갱신 (F-39, 배치 `reward_options`)

- 기준: 최신 기준일 `mart_sector_leaders`의 업종별 시가총액 1위 (rank 1, 시장·업종마다 1종목)
- 갱신: 기존 종목은 모두 사용 안 함(active = FALSE)으로 바꾸고 이번 1위 종목만 사용(TRUE)으로 넣음
  - 이미 지급한 종목(`user_mock_holdings`가 참조)이 있어 행을 지우지 않음
- 업종 대장주가 없으면(KRICS 파일 미적재) 아무것도 바꾸지 않음
- `run_all.py` daily의 `sector_trend` 다음 단계
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/process/reward_options.py`
'''
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'collect'))

from load_raw import connect, log  # noqa: E402


def selection_rule(market, sector, base_date):
    return f'{market} {sector} 시가총액 1위 ({base_date.isoformat()})'


def run():
    with connect() as conn:
        base_date = conn.execute('SELECT max(base_date) FROM mart_sector_leaders').fetchone()[0]
        if base_date is None:
            log('업종 대장주 없음. 지급 종목을 바꾸지 않음')
            return
        leaders = conn.execute('''SELECT stock_code, market, sector_name FROM mart_sector_leaders
                                  WHERE base_date = %s AND rank = 1''', (base_date,)).fetchall()
        conn.execute('UPDATE reward_stock_options SET active = FALSE')
        for code, market, sector in leaders:
            conn.execute('''INSERT INTO reward_stock_options (stock_code, selection_rule, active) VALUES (%s, %s, TRUE)
                            ON CONFLICT (stock_code) DO UPDATE SET selection_rule = EXCLUDED.selection_rule, active = TRUE''',
                         (code, selection_rule(market, sector, base_date)))
    log(f'지급 종목 {len(leaders)}개 갱신 (기준일 {base_date})')


if __name__ == '__main__':
    run()
