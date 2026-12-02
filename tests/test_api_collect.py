'''ECOS 국고채 금리·금융위원회_기업기본정보 수집 테스트 (응답 형식은 2026-12-02 실제 응답·공식 명세 기준 예시)'''
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'))

from corp_basic_info import ApiError, market_code, parse_items, pick, to_row  # noqa: E402
from ecos_rates import EcosError, page_url, parse_rows  # noqa: E402


def ecos_row(time, value):
    return {'STAT_CODE': '817Y002', 'ITEM_CODE1': '010200000', 'ITEM_NAME1': '국고채(3년)', 'UNIT_NAME': '연%',
            'TIME': time, 'DATA_VALUE': value}


def test_ecos_rows_and_total():
    payload = {'StatisticSearch': {'list_total_count': 21, 'row': [ecos_row('20261102', '3.74'), ecos_row('20261103', ''),
                                                                    ecos_row('20261104', '3.714')]}}
    total, rows = parse_rows(payload)
    assert total == 21 and rows == [(date(2026, 11, 2), Decimal('3.74')), (date(2026, 11, 4), Decimal('3.714'))]


def test_ecos_no_data_and_error():
    assert parse_rows({'RESULT': {'CODE': 'INFO-200', 'MESSAGE': '해당하는 데이터가 없습니다.'}}) == (0, [])
    with pytest.raises(EcosError, match='INFO-100'):
        parse_rows({'RESULT': {'CODE': 'INFO-100', 'MESSAGE': '인증키가 유효하지 않습니다.'}})


def test_ecos_url():
    assert page_url('KEY', 1, 1000, '010200000', date(2021, 12, 1), date(2026, 12, 2)) == \
        'https://ecos.bok.or.kr/api/StatisticSearch/KEY/json/kr/1/1000/817Y002/D/20211201/20261202/010200000'


def corp(fss_no, market='유가증권', sic='반도체 제조업', month='12'):
    return {'crno': '1101110000000', 'corpNm': '가나전자', 'fssCorpUnqNo': fss_no, 'corpRegMrktDcdNm': market,
            'sicNm': sic, 'enpStacMm': month, 'enpRprFnm': '홍길동', 'enpTlno': '02-000-0000'}


def wrap(item, code='00'):
    return {'response': {'header': {'resultCode': code, 'resultMsg': 'NORMAL SERVICE.'},
                         'body': {'numOfRows': 100, 'pageNo': 1, 'totalCount': 1, 'items': {'item': item}}}}


def test_corp_items_list_single_and_empty():
    assert len(parse_items(wrap([corp('00000001'), corp('00000002')]))) == 2
    assert len(parse_items(wrap(corp('00000001')))) == 1  # 1건이면 객체로 오는 경우
    empty = {'response': {'header': {'resultCode': '00'}, 'body': {'totalCount': 0, 'items': ''}}}
    assert parse_items(empty) == []
    with pytest.raises(ApiError):
        parse_items(wrap([], code='30'))


def test_corp_pick_matches_dart_code_and_maps_fields():
    items = [corp('00999999', market='코스닥'), corp('00000001')]
    item = pick(items, '00000001')
    assert to_row('00000001', '123456', item) == ('00000001', '123456', 'KOSPI', None, '반도체 제조업', 12)
    assert pick(items, '00000002') is None
    assert 'Hong' not in str(to_row('00000001', '123456', item)) and '홍길동' not in to_row('00000001', '123456', item)


def test_market_code_and_bad_month():
    assert [market_code(v) for v in ['유가증권', '코스닥', '코넥스', '기타', None]] == ['KOSPI', 'KOSDAQ', 'KONEX', None, None]
    assert to_row('1', None, corp('1', month='13'))[5] is None and to_row('1', None, corp('1', month=''))[5] is None
