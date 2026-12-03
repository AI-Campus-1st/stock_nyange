'''용례 후보 추출 규칙 테스트 (DB 없이 문장 판정·후보 선택 함수만 확인)'''
import importlib.util
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('extract_term_examples', ROOT / 'pipeline' / 'process' / 'extract_term_examples.py')
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)


def test_sentences_keep_complete_lines_only():
    text = ('코스피가 4% 넘게 오르며 거래를 마쳤다. 외국인이 순매수했다\n'
            '항목 | 값 | 비고\n'
            '본문 첫 200자에서 잘린 마지막 조각은 이렇게 끝나')
    assert ex.sentences(text) == ['코스피가 4% 넘게 오르며 거래를 마쳤다.']


def test_usable_rules():
    assert ex.usable('외국인 매수 우위가 지수를 끌어올리는 모습이다.', '지수')
    assert not ex.usable('토지수용위원회의 수용결정이 난 후 공사를 착공할 수 있습니다.', '지수')  # 다른 단어의 일부
    assert not ex.usable('당사는 주식회사 형태로 설립되어 영업을 하고 있습니다.', '주식')
    assert not ex.usable('코스피 지수.', '코스피')  # 너무 짧음
    assert not ex.usable('사진=뉴시스 코스피가 강보합으로 마감한 현황판이 보인다.', '코스피')  # 기사 부속 문구
    assert ex.usable('KOSPI 및 금융지수 전체 흐름과 같은 추세를 보이고 있습니다.', '코스피', 'KOSPI')


def test_english_pattern_only_uppercase_abbreviation():
    assert ex.english_pattern('KOSPI') == 'KOSPI'
    assert ex.english_pattern('Stock') is None
    assert ex.english_pattern(None) is None


def test_doc_candidates_limits_and_dart_url():
    text = '\n'.join(f'상장 관련 {i}번째 문장으로 충분히 긴 설명을 붙였습니다.' for i in range(4))
    doc = ('20261201000001', date(2026, 12, 1), '회사 보고서', 'DART', text, None)
    out = ex.doc_candidates('disclosure', doc, '상장', None)
    assert len(out) == ex.MAX_PER_DOC
    assert out[0]['url'] == ex.DART_URL.format('20261201000001')


def cand(key, day, sentence='상장 관련 문장으로 충분히 긴 설명을 붙인 예시입니다.'):
    return {'source_type': 'news', 'source_key': key, 'published_at': day, 'sentence': sentence}


def test_new_in_top_is_idempotent_and_takes_newer():
    old = [cand(f'o{i}', date(2026, 11, 1)) for i in range(3)]
    # 저장된 후보로 상위가 다 찼으면 같은 날짜의 다른 문장은 들어가지 않음
    assert ex.new_in_top(old, [cand('x', date(2026, 10, 1))], top=3) == []
    # 이미 저장한 문장을 다시 찾아도 새로 넣지 않음
    assert ex.new_in_top(old, [dict(old[0])], top=5) == []
    # 더 최근 자료는 상위에 들어 추가됨
    newer = ex.new_in_top(old, [cand('n1', date(2026, 12, 1))], top=3)
    assert [c['source_key'] for c in newer] == ['n1']
    # 처음 검색은 상위 top개까지
    first = ex.new_in_top([], [cand(f'k{i}', date(2026, 12, i + 1)) for i in range(5)], top=2)
    assert [c['source_key'] for c in first] == ['k4', 'k3']


def test_pick_alternates_sources_and_one_per_document():
    news = [cand('n1', date(2026, 11, 27)), cand('n1', date(2026, 11, 27), '상장 관련 다른 문장도 같은 기사에 있습니다.'),
            cand('n2', date(2026, 11, 26))]
    disc = [{**cand('d1', date(2026, 12, 1)), 'source_type': 'disclosure'}]
    chosen = ex.pick([news, disc], 3)
    assert [(c['source_type'], c['source_key']) for c in chosen] == [('news', 'n1'), ('disclosure', 'd1'), ('news', 'n2')]
