'''용어 난이도 수집·초안 계산 보조 함수 테스트 (API 호출 없음)'''
import importlib.util
from datetime import date
from pathlib import Path

COLLECT = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'


def load(name):
    spec = importlib.util.spec_from_file_location(name, COLLECT / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


td = load('term_difficulty_collect')


def test_extract_abbreviations_filters_english_translations():
    assert td.extract_abbreviations('매수', 'Buy') == []
    assert td.extract_abbreviations('상한가', 'Upper Limit') == []
    assert td.extract_abbreviations('유가증권시장', 'KOSPI Market') == []
    assert td.extract_abbreviations('기업공개', 'IPO') == ['IPO']
    assert td.extract_abbreviations('공포지수', 'Volatility Index, VKOSPI, VIX') == ['VKOSPI', 'VIX']
    assert td.extract_abbreviations('미국 연방준비제도', 'Fed') == ['Fed']
    assert td.extract_abbreviations('리츠', 'REITs') == ['REITs']
    assert td.extract_abbreviations('ETF', 'Exchange Traded Fund') == []


def test_last_12_full_months():
    assert td.get_last_12_full_months(date(2026, 12, 15)) == ('2025-12-01', '2026-11-30')
    assert td.get_last_12_full_months(date(2026, 1, 10)) == ('2025-01-01', '2025-12-31')
    assert td.get_last_12_full_months(date(2026, 3, 1)) == ('2025-03-01', '2026-02-28')


def test_compute_percentiles_handles_ties():
    pct = td.compute_percentiles({'a': 0.0, 'b': 0.0, 'c': 1.0, 'd': 10.0})
    assert pct['a'] == pct['b'] == 25.0
    assert pct['c'] == 62.5
    assert pct['d'] == 87.5


def test_score_to_level_boundaries():
    assert td.score_to_level(None) == ''
    assert td.score_to_level(66.67) == '하'
    assert td.score_to_level(66.66) == '중'
    assert td.score_to_level(33.33) == '중'
    assert td.score_to_level(33.32) == '상'


def test_load_unique_terms_uses_quiz_targets_only(tmp_path, monkeypatch):
    csv_path = tmp_path / 'glossary_terms.csv'
    header = '챕터,분류,하위 분류,용어,영문/약어,쉬운 풀이,주로 나오는 자료 (예시),자료 빈도,최고 수준,출처,출제 대상\n'
    rows = [
        '1장 주식,주식·시장,주식 기초,주식,Stock,풀이,뉴스,10,하수,,T\n',
        '2장 금융,금융·경제,금융 기초,주식,Stock,풀이,뉴스,10,하수,,T\n',
        '2장 금융,금융·경제,금융 기초,국고채,,풀이,뉴스,5,,재정경제부 시사경제용어사전,F\n',
    ]
    csv_path.write_text(header + ''.join(rows), encoding='utf-8-sig')
    monkeypatch.setattr(td, 'GLOSSARY_PATH', csv_path)
    terms = td.load_unique_terms()
    assert [t['term'] for t in terms] == ['주식']
    assert terms[0]['chapters'] == ['1장 주식', '2장 금융']


def test_load_final_levels_keeps_reviewer_input(tmp_path):
    path = tmp_path / 'review.csv'
    path.write_text('용어,초안 단계,최종 단계\n리스,,하\nGP,, 상 \n주식,하,\n', encoding='utf-8-sig')
    assert td.load_final_levels(path) == {'리스': '하', 'GP': '상'}
    assert td.load_final_levels(tmp_path / 'missing.csv') == {}
