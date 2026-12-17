'''수집 스크립트 증분 수집 계산 테스트 (API 호출 없이 날짜·대상 계산만 확인)'''
import importlib.util
import json
import sys
from datetime import date, datetime
from pathlib import Path

COLLECT_DIR = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'
sys.path.insert(0, str(COLLECT_DIR))


def load(name):
    spec = importlib.util.spec_from_file_location(name, COLLECT_DIR / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fsc = load('fsc_daily_prices')
krx = load('krx_daily_prices')
load_raw = load('load_raw')
full = load('dart_full_collect')
disc = load('dart_disclosures_collect')


def test_next_start_after_latest_file(tmp_path):
    for name in ('20261120.csv', '20261124.csv', 'notes.csv'):
        (tmp_path / name).write_text('x', encoding='utf-8')
    assert fsc.next_start(tmp_path) == date(2026, 11, 25)


def test_next_start_without_files(tmp_path):
    assert fsc.next_start(tmp_path) is None


def test_run_with_nothing_new_makes_no_call(tmp_path, monkeypatch):
    (tmp_path / '20261124.csv').write_text('x', encoding='utf-8')
    monkeypatch.setattr(fsc, 'API_KEY', 'test')
    monkeypatch.setattr(fsc, 'fetch_day', lambda bas_dt: (_ for _ in ()).throw(AssertionError('호출되면 안 됨')))
    fsc.run(end=date(2026, 11, 24), out_dir=tmp_path)


def test_target_years_until_last_year():
    years = full.target_years(datetime(2026, 12, 2, tzinfo=full.KST))
    assert (years[0], years[-1]) == (2015, 2025)


def write_jsonl(path, records):
    path.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
    return path


def test_load_done_rechecks_no_data_in_recent_year(tmp_path):
    path = write_jsonl(tmp_path / 'audit.jsonl', [
        {'corp_code': 'A', 'bsns_year': 2025, 'status': '013'},  # 최근 연도 데이터 없음 → 다시 확인
        {'corp_code': 'B', 'bsns_year': 2025, 'status': '000'},
        {'corp_code': 'C', 'bsns_year': 2020, 'status': '013'},  # 지난 연도 데이터 없음 → 완료
        {'corp_code': 'D', 'bsns_year': 2025, 'status': 'skipped_no_report'},
    ])
    assert full.load_done(path, recheck_years=(2025,)) == {('B', 2025), ('C', 2020)}
    assert len(full.load_done(path)) == 4


def test_load_done_keeps_later_success(tmp_path):
    path = write_jsonl(tmp_path / 'fs.jsonl', [
        {'corp_code': 'A', 'bsns_year': 2025, 'status': 'skipped_no_report'},
        {'corp_code': 'A', 'bsns_year': 2025, 'status': '000'},  # 다시 확인해서 받은 경우
    ])
    assert full.load_done(path, recheck_years=(2025,)) == {('A', 2025)}


def test_months_split_until_end():
    assert list(disc.months(date(2026, 10, 15), date(2026, 12, 2))) == [
        ('20261015', '20261031'), ('20261101', '20261130'), ('20261201', '20261202')]


def test_list_tasks_refresh_recent_month_only(monkeypatch):
    monkeypatch.setattr(disc, 'START', date(2026, 10, 1))
    monkeypatch.setattr(disc, 'LISTED_CLASSES', ('Y',))
    monkeypatch.setattr(disc, 'ALL_TYPES', ('A',))
    monkeypatch.setattr(disc, 'DELISTED_TYPES', ('B',))
    done = {(cls, ty, bgn) for cls, ty in (('Y', 'A'), ('E', 'B')) for bgn in ('20261001', '20261101', '20261201')}

    tasks = disc.list_tasks(done, date(2026, 12, 2), refresh_from=date(2026, 11, 25))
    # 10월은 끝난 구간이라 제외, 11월(최근 7일과 겹침)·12월(이번 달)은 다시 조회
    assert sorted((cls, bgn) for cls, _, bgn, _ in tasks) == [
        ('E', '20261101'), ('E', '20261201'), ('Y', '20261101'), ('Y', '20261201')]


def test_list_tasks_includes_unfinished_old_month(monkeypatch):
    monkeypatch.setattr(disc, 'START', date(2026, 10, 1))
    monkeypatch.setattr(disc, 'LISTED_CLASSES', ('Y',))
    monkeypatch.setattr(disc, 'ALL_TYPES', ('A',))
    tasks = disc.list_tasks(set(), date(2026, 10, 31), refresh_from=date(2026, 10, 24))
    assert ('Y', 'A', '20261001', '20261031') in tasks


def test_krx_run_with_nothing_new_makes_no_call(tmp_path, monkeypatch):
    (tmp_path / '20261202.csv').write_text('x', encoding='utf-8')
    monkeypatch.setattr(krx, 'API_KEY', 'test')
    monkeypatch.setattr(krx, 'fetch_day', lambda bas_dd: (_ for _ in ()).throw(AssertionError('호출되면 안 됨')))
    assert krx.run(end=date(2026, 12, 2), out_dir=tmp_path) == 0


def test_krx_run_skips_holiday_without_file(tmp_path, monkeypatch):
    import pandas as pd
    monkeypatch.setattr(krx, 'API_KEY', 'test')
    monkeypatch.setattr(krx, 'time', type('T', (), {'sleep': staticmethod(lambda s: None)}))
    days = {'20261201': pd.DataFrame([{'BAS_DD': '20261201', 'ISU_CD': '005930'}], columns=krx.COLUMNS)}
    monkeypatch.setattr(krx, 'fetch_day', lambda bas_dd: days.get(bas_dd, pd.DataFrame()))
    assert krx.run(start=date(2026, 12, 1), end=date(2026, 12, 2), out_dir=tmp_path) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ['20261201.csv']  # 12-02 0건은 파일 없음


def test_price_rows_from_krx_csv(tmp_path):
    path = tmp_path / '20261202.csv'
    path.write_text(
        ','.join(krx.COLUMNS) + '\n'
        '20261202,005930,삼성전자,KOSPI,,55000,100,0.18,54900,55500,54800,1000,55000000,328000000000000,5969782550\n'
        '20261202,000040,거래정지,KOSDAQ,,1000,0,0.00,0,0,0,0,0,10000000,10000\n',
        encoding='utf-8-sig')
    rows = list(load_raw.price_rows(path))
    assert rows[0][:3] == ('005930', date(2026, 12, 2), 'krx')
    assert rows[0][6] == 55000 and rows[0][-1] == 'KOSPI'
    assert rows[1][3] == 0 and rows[1][7] == 0  # 거래정지일은 원본대로 0


def test_krx_frame_from_fsc_items_keeps_kospi_kosdaq_only():
    items = [
        {'basDt': '20261215', 'srtnCd': '005930', 'isinCd': 'KR7005930003', 'itmsNm': '삼성전자', 'mrktCtg': 'KOSPI',
         'clpr': '55000', 'vs': '100', 'fltRt': '.18', 'mkp': '54900', 'hipr': '55500', 'lopr': '54800', 'trqu': '1000',
         'trPrc': '55000000', 'lstgStCnt': '5969782550', 'mrktTotAmt': '328000000000000'},
        {'basDt': '20261215', 'srtnCd': '0061P0', 'itmsNm': '코넥스종목', 'mrktCtg': 'KONEX', 'clpr': '2065'},
    ]
    frame = krx.to_krx_frame(items)
    assert list(frame.columns) == krx.COLUMNS
    assert len(frame) == 1  # 코넥스 제외
    row = frame.iloc[0]
    assert (row['BAS_DD'], row['ISU_CD'], row['MKT_NM'], row['SECT_TP_NM']) == ('20261215', '005930', 'KOSPI', '')
    assert (row['TDD_CLSPRC'], row['TDD_OPNPRC'], row['MKTCAP'], row['LIST_SHRS']) == (
        '55000', '54900', '328000000000000', '5969782550')


def test_krx_frame_empty_for_holiday():
    assert krx.to_krx_frame([]).empty
    assert krx.to_krx_frame([{'mrktCtg': 'KONEX', 'srtnCd': '0061P0'}]).empty


def test_krx_saved_file_loads_as_raw_prices(tmp_path):
    items = [{'basDt': '20261215', 'srtnCd': '005930', 'itmsNm': '삼성전자', 'mrktCtg': 'KOSPI', 'clpr': '55000',
              'vs': '100', 'fltRt': '.18', 'mkp': '54900', 'hipr': '55500', 'lopr': '54800', 'trqu': '1000',
              'trPrc': '55000000', 'lstgStCnt': '5969782550', 'mrktTotAmt': '328000000000000'}]
    path = tmp_path / '20261215.csv'
    krx.to_krx_frame(items).to_csv(path, index=False, encoding='utf-8-sig')
    (row,) = load_raw.price_rows(path)
    assert row == ('005930', date(2026, 12, 15), 'krx', 54900, 55500, 54800, 55000, 1000, 55000000,
                   328000000000000, 5969782550, 'KOSPI')
