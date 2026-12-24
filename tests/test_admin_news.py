'''관리자 웹 뉴스 업로드 테스트: 빅카인즈 엑셀 해석·검사, 적재 결과 집계 (DB 없이 확인)'''
import importlib.util
import io
import sys
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'admin'))

from admin_core import db, news  # noqa: E402

spec = importlib.util.spec_from_file_location('load_raw', ROOT / 'pipeline' / 'collect' / 'load_raw.py')
load_raw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load_raw)

ADMIN = {'admin_id': 1, 'username': 'admin1'}
FILE_NAME = 'NewsResult_20261222-20261223.xlsx'
ARTICLE = {
    '뉴스 식별자': '02100051.20261223101112001', '일자': '20261223', '언론사': '가나일보', '기고자': '홍길동', '제목': '코스피 상승 마감',
    '통합 분류1': '경제>증권_증시', '통합 분류2': '경제>금융_재테크', '통합 분류3': None, '기관': '삼성전자, SK하이닉스',
    '키워드': '코스피,상승,마감', '본문': '코스피가 상승 마감했다.', 'URL': 'https://example.com/1', '분석제외 여부': None,
}
SPARSE = {**ARTICLE, '뉴스 식별자': '01100101.20261222090000002', '일자': '20261222', '제목': '=합계 "따옴표"\n줄바꿈', '통합 분류1': None,
          '통합 분류2': None, '기관': '-', '키워드': None, '본문': ' ', 'URL': '-', '분석제외 여부': '중복, 예외'}


def excel(articles, columns=None):
    '''기사 목록을 엑셀 파일(메모리)로'''
    buffer = io.BytesIO()
    frame = pd.DataFrame(articles, columns=columns or list(ARTICLE))
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        frame.to_excel(writer, index=False)
        for row in writer.sheets['Sheet1'].iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = 's'  # '='로 시작하는 제목이 수식으로 저장되지 않게 함
    buffer.seek(0)
    return buffer


def test_rows_match_load_raw(tmp_path, monkeypatch):
    '''같은 파일이면 load_raw.py news와 칼럼 순서·행이 모두 같고 기고자는 들어가지 않음'''
    (tmp_path / FILE_NAME).write_bytes(excel([ARTICLE, SPARSE]).getvalue())
    loaded = {}
    monkeypatch.setattr(load_raw, 'NEWS_DIR', tmp_path)
    monkeypatch.setattr(load_raw, 'load_batches', lambda conn, table, columns, key, rows:
                        loaded.update(table=table, columns=tuple(columns), rows=list(rows)))
    load_raw.load_news(None)
    rows = news.read_rows(excel([ARTICLE, SPARSE]), FILE_NAME)
    assert (loaded['table'], loaded['columns']) == ('raw_news', news.COLUMNS)
    assert rows == loaded['rows'] and len(rows) == 2
    assert '홍길동' not in str(rows)


def test_missing_column_is_rejected():
    columns = [c for c in ARTICLE if c not in ('기관', 'URL')]
    with pytest.raises(ValueError, match='없는 칼럼: 기관, URL'):
        news.read_rows(excel([ARTICLE], columns), FILE_NAME)


@pytest.mark.parametrize('change', [
    {'뉴스 식별자': 2100051.2026122},             # 숫자로 저장돼 자릿수가 깨진 식별자
    {'뉴스 식별자': None},
    {'일자': '2026-12-23'},
    {'일자': None},
])
def test_one_broken_row_rejects_whole_file(change):
    with pytest.raises(ValueError, match=r'1개 있어요 \(엑셀 3행'):
        news.read_rows(excel([SPARSE, {**ARTICLE, **change}]), FILE_NAME)


def test_empty_or_non_excel_file_is_rejected():
    with pytest.raises(ValueError, match='기사가 한 건도 없어요'):
        news.read_rows(excel([]), FILE_NAME)
    with pytest.raises(ValueError, match='엑셀 파일을 읽지 못했어요'):
        news.read_rows(io.BytesIO(b'<html>login</html>'), FILE_NAME)


class FakeConn:
    '''임시 테이블에 넣은 행을 모으고, 이미 DB에 있는 식별자(existing)로 갱신 건수를 흉내 냄'''

    def __init__(self, existing=()):
        self.existing, self.copied, self.events, self.rowcount = set(existing), [], [], 0

    @contextmanager
    def cursor(self):
        yield self

    @contextmanager
    def copy(self, sql):
        yield self

    def write_row(self, row):
        self.copied.append(row)

    def execute(self, sql, params=()):
        if sql.startswith('INSERT INTO raw_news'):
            self.rowcount = len({row[0] for row in self.copied})
            self.events.append('save')
        elif sql.startswith('INSERT INTO admin_audit_logs'):
            self.events.append(('audit', params[2], params[4], params[5].obj))

    def fetchone(self):
        return {'n': len(self.existing & {row[0] for row in self.copied})}

    def commit(self):
        self.events.append('commit')


def test_save_counts_new_and_updated_and_audits():
    '''파일 안 중복은 1번만 세고, 저장·감사 기록을 한 트랜잭션에서 commit'''
    rows = news.read_rows(excel([ARTICLE, SPARSE, ARTICLE]), FILE_NAME)
    conn = FakeConn(existing=[SPARSE['뉴스 식별자']])
    result = db.save_news(conn, ADMIN, rows, FILE_NAME)
    assert result == {'inserted': 1, 'updated': 1, 'from': '2026-12-22', 'to': '2026-12-23'}
    assert len(conn.copied) == 3
    assert conn.events == ['save', ('audit', 'news_upload', FILE_NAME, result), 'commit']
