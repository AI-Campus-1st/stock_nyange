'''주식시세·금감원 보도자료·국고채 금리·기업기본정보 수집과 적재 변환 테스트 (API·DB 호출 없음)'''
import importlib.util
from datetime import date
from pathlib import Path

COLLECT = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'


def load(name):
    spec = importlib.util.spec_from_file_location(name, COLLECT / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ecos = load('ecos_rates')
lr = load('load_raw')


def test_press_row_prefers_pdf_text():
    item = {'contentId': '250103', 'subject': '제목 &middot; 안내', 'regDate': '2026-11-30 15:00:32',
            'publishOrg': '금융감독원', 'contentKor': '요약nn둘째 줄', 'originUrl': 'https://fss/view',
            'atchfileNm': 'a.pdf', 'atchfileUrl': 'https://fss/a'}
    row = lr.press_row(item, '본문\n담당자 홍길동 (02-1234-5678)')
    assert row[:5] == ('fss', '250103', '제목 · 안내', date(2026, 11, 30), '금융감독원')
    assert row[5] == '본문'
    assert lr.press_row(item)[5] == '요약\n둘째 줄'


def test_ecos_rows_skip_empty_and_map_codes():
    rows = list(ecos.to_rows('010200000', [
        {'TIME': '20261130', 'DATA_VALUE': '3.674', 'UNIT_NAME': '연%', 'ITEM_NAME1': '국고채(3년)'},
        {'TIME': '20261201', 'DATA_VALUE': '', 'UNIT_NAME': '연%', 'ITEM_NAME1': '국고채(3년)'},
    ]))
    assert rows == [{'indicator_code': 'KTB3Y', 'obs_date': '20261130', 'value': '3.674', 'unit': '%',
                     'item_code': '010200000', 'item_name': '국고채(3년)'}]


def test_corp_info_rows_use_latest_history():
    items = [
        {'fssCorpUnqNo': '00126380', 'lastOpegDt': '20250318', 'corpRegMrktDcdNm': '유가', 'sicNm': '', 'enpStacMm': '12'},
        {'fssCorpUnqNo': '00126380', 'lastOpegDt': '20261201', 'corpRegMrktDcdNm': '유가', 'sicNm': '전자부품', 'enpStacMm': '12'},
        {'fssCorpUnqNo': '00000001', 'lastOpegDt': '20261201', 'corpRegMrktDcdNm': '기타', 'sicNm': '', 'enpStacMm': ''},
    ]
    rows = list(lr.corp_info_rows(items, {'00126380': '005930'}))
    assert rows == [
        ('00000001', None, None, None, None, None),
        ('00126380', '005930', 'KOSPI', None, '전자부품', 12),
    ]
