'''RAG 자료 만들기(pipeline/llm/rag_docs.py) 테스트: 청킹 규칙과 문서 종류별 저장값'''
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline' / 'llm'))

from rag_docs import (CHUNK_CHARS, MAX_CHUNKS_PER_DOC, chunk_text, disclosure_doc, disclosure_table_doc, glossary_doc,  # noqa: E402
                      press_doc, question_doc)

TODAY = date(2026, 12, 2)


def test_chunks_fit_size_and_carry_header():
    text = '\n'.join(f'{i}번째 문단 ' + '가' * 120 for i in range(40))
    chunks = chunk_text(text, '[공시] 가나전자 유상증자결정')
    assert len(chunks) > 1
    assert all(len(c) <= CHUNK_CHARS and c.startswith('[공시] 가나전자 유상증자결정\n') for c in chunks)


def test_overlap_repeats_end_of_previous_chunk():
    text = '\n'.join(f'문단{i:02d} ' + '나' * 200 for i in range(10))
    first, second = chunk_text(text, '머리', overlap=150)[:2]
    assert first[-150:] in second


def test_long_single_line_is_split():
    chunks = chunk_text('다' * 3000, '머리', overlap=0)
    assert ''.join(c.split('\n', 1)[1] for c in chunks) == '다' * 3000


def test_chunk_count_is_capped():
    assert len(chunk_text('\n'.join('라' * 800 for _ in range(200)), '머리')) == MAX_CHUNKS_PER_DOC


def test_header_too_long_is_rejected():
    with pytest.raises(ValueError):
        chunk_text('본문', '머' * (CHUNK_CHARS - 50))


def test_glossary_doc():
    doc = glossary_doc({'term': '상한가', 'category': '주식·시장', 'subcategory': '매매·거래제도', 'english': None,
                        'explanation': '하루 동안 오를 수 있는 최고 가격', 'source_hint': '시황 뉴스',
                        'updated_at': datetime(2026, 11, 30, tzinfo=timezone.utc)}, TODAY)
    assert (doc.source_type, doc.source_key, doc.chapter_no) == ('lesson', 'glossary:상한가:주식·시장', 1)
    assert len(doc.chunks) == 1 and '하루 동안 오를 수 있는 최고 가격' in doc.chunks[0]
    assert doc.published_at == date(2026, 11, 30)


def test_question_doc_includes_answer_and_choices():
    doc = question_doc({'question_id': 7, 'chapter_no': 1, 'term': '상한가', 'qtype': 'meaning', 'purpose': 'word',
                        'prompt': '다음 풀이에 해당하는 단어는?', 'choices': ['음봉', '상한가'], 'answer': '상한가',
                        'explanation': '상한가 풀이', 'reviewed_at': None}, TODAY)
    text = doc.chunks[0]
    assert doc.source_key == 'question:7' and doc.published_at == TODAY
    assert '보기 2: 상한가' in text and '정답: 상한가' in text and '해설: 상한가 풀이' in text


def test_challenge_question_doc_has_choice_answer_and_passage():
    '''심화 문제: 정답 번호에 보기 글, 세트 지문은 해설 뒤'''
    doc = question_doc({'question_id': 22, 'chapter_no': 2, 'term': None, 'qtype': 'passage', 'purpose': 'challenge',
                        'prompt': '자료를 바르게 해석한 것은?', 'choices': ['먼저 산 상황', '나중에 산 상황'], 'answer': '1',
                        'explanation': '선행 매수 풀이', 'reviewed_at': None, 'passage': '기자가 주식을 미리 샀다',
                        'set_title': '선행 매수 보도', 'set_seq': 2}, TODAY)
    text = '\n'.join(doc.chunks)
    assert doc.title == '학습 문항: 선행 매수 보도 2번' and '정답: 1번 (먼저 산 상황)' in text
    assert text.index('해설: 선행 매수 풀이') < text.index('지문: 기자가 주식을 미리 샀다')


def test_disclosure_doc_and_empty_body():
    row = {'rcept_no': '20261101000123', 'corp_code': '00000001', 'corp_name': '가나전자', 'corp_cls': 'K',
           'stock_code': '123456', 'report_nm': '유상증자결정', 'rcept_dt': date(2026, 11, 1), 'body': '본문', 'risk_type': '자금조달'}
    doc = disclosure_doc(row)
    assert (doc.source_type, doc.source_key, doc.corp_code) == ('disclosure', '20261101000123', '00000001')
    assert doc.url.endswith('rcpNo=20261101000123') and doc.metadata['risk_type'] == '자금조달'
    assert disclosure_doc({**row, 'body': '  '}) is None


def test_press_doc_key_fits_column():
    doc = press_doc({'source': 'fsc', 'source_key': '83895', 'title': 'IPO 제도개선', 'published_at': date(2025, 1, 21),
                     'publisher': '금융위원회', 'body': '본문', 'url': 'https://www.fsc.go.kr/no010101/83895'})
    assert doc.source_key == 'fsc:83895' and len(doc.source_key) <= 60 and doc.publisher == '금융위원회'


def test_press_doc_includes_extracted_attachments():
    row = {'source': 'krx', 'source_key': '1', 'title': '공매도 재개', 'published_at': TODAY, 'publisher': '한국거래소',
           'body': '첨부참조', 'url': 'u',
           'attachments': [{'text_status': 'extracted', 'text': 'NSDS 구축'},
                           {'text_status': 'duplicate', 'text': '중복 본문'}]}
    text = '\n'.join(press_doc(row).chunks)
    assert 'NSDS 구축' in text and '중복 본문' not in text
    assert press_doc({**row, 'body': '', 'attachments': [{'text_status': 'extracted', 'text': 'x'}]}) is not None
    assert press_doc({**row, 'body': '', 'attachments': None}) is None
    assert press_doc({**row, 'source': 'korea_kr', 'body': ''}) is None


def test_content_hash_changes_with_content_and_model():
    doc = press_doc({'source': 'fsc', 'source_key': '1', 'title': '제목', 'published_at': TODAY, 'publisher': None,
                     'body': '본문', 'url': 'u'})
    base = doc.content_hash('text-embedding-3-small')
    assert base == doc.content_hash('text-embedding-3-small')
    assert base != doc.content_hash('other-model')
    doc.chunks = ['바뀐 본문']
    assert base != doc.content_hash('text-embedding-3-small')


def test_disclosure_table_doc_keeps_item_names_with_values():
    '''번호 항목 표만 모으고, 번호 없는 이어진 줄에 항목 이름을 붙임. 긴 조문과 ※ 부속 설명 아래 줄은 제외'''
    body = '\n'.join([
        '회 사 명 : | 가나전자', '유상증자 결정', '1. 신주의 종류와 수 | 보통주식 (주) | -', '기타주식 (주) | 2,495,500',
        '5. 증자방식 | 제3자배정증자', '※ 기타주식에 관한 사항', '전환가액(원/주) | 5,009', '정관의 근거 | ' + '조문' * 100,
        '6. 신주 발행가액 | 보통주식 (원) | -', '기타주식 (원) | 5,009'])
    row = {'rcept_no': '20260210000592', 'corp_code': '00000001', 'corp_name': '가나전자', 'report_nm': '유상증자결정',
           'rcept_dt': date(2026, 2, 10), 'body': body}
    doc = disclosure_table_doc(row)
    assert doc.source_type == 'disclosure' and doc.source_key == '20260210000592:table' and doc.kind == 'disclosure_table'
    assert doc.chunks == ['[공시 항목 표] 가나전자 유상증자결정 (2026-02-10)\n' + '\n'.join([
        '1. 신주의 종류와 수 | 보통주식 (주) | -', '1. 신주의 종류와 수 > 기타주식 (주) | 2,495,500', '5. 증자방식 | 제3자배정증자',
        '6. 신주 발행가액 | 보통주식 (원) | -', '6. 신주 발행가액 > 기타주식 (원) | 5,009'])]
    assert disclosure_table_doc({**row, 'body': '1. 항목 | 값\n본문'}) is None  # 항목 줄이 적으면 만들지 않음
