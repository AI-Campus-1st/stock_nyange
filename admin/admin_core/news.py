'''빅카인즈 뉴스 엑셀 해석과 검사 (관리자 웹 뉴스 업로드)

- 행을 만드는 규칙은 pipeline/collect/load_raw.py의 load_news와 같게 유지 (tests/test_admin_news.py에서 두 결과를 비교)
  - 관리자 웹 컨테이너에는 admin/ 폴더만 들어가므로 pipeline 코드를 불러오지 않고 규칙을 여기에 둠
  - 기고자(기자 이름)는 읽지 않음. 뉴스 식별자는 숫자로 읽으면 자릿수가 깨지므로 문자열로 읽음
- 한 행이라도 뉴스 식별자·일자가 잘못되면 파일 전체를 거절 (일부만 적재된 상태를 만들지 않음)
- DB 저장은 db.save_news
'''
import re
import warnings
from datetime import datetime

import pandas as pd

QUERY = '코스피'      # 다운로드 검색어. 엑셀에 검색어가 없으므로 고정값으로 저장
ROW_LIMIT = 20_000    # 빅카인즈 1회 다운로드 한도. 넘으면 오래된 기사부터 빠짐
# raw_news 적재 칼럼. read_rows가 만드는 튜플과 순서가 같음
COLUMNS = ('news_id', 'news_date', 'press', 'title', 'body_head', 'categories', 'orgs', 'keywords', 'url', 'excluded',
           'query', 'source_file')
CATEGORY_HEADERS = ('통합 분류1', '통합 분류2', '통합 분류3')
HEADERS = ('뉴스 식별자', '일자', '언론사', '제목', *CATEGORY_HEADERS, '기관', '키워드', '본문', 'URL', '분석제외 여부')
NEWS_ID = re.compile(r'\d{8}\.\d{17}')  # 언론사 코드 8자리.등록 시각 14자리 + 일련번호 3자리


def _blank(value):
    '''빈 문자열·'-'·None을 None으로 통일'''
    value = '' if value is None else str(value).strip()
    return None if value in ('', '-') else value


def _date(value):
    try:
        return datetime.strptime(_blank(value) or '', '%Y%m%d').date()
    except ValueError:
        return None


def _split(value):
    '''쉼표로 이어진 문자열을 목록으로. 값이 없으면 None'''
    value = _blank(value)
    return [v.strip() for v in value.split(',') if v.strip()] if value else None


def read_rows(file, file_name):
    '''엑셀 파일을 raw_news 행(튜플) 목록으로 변환. 적재할 수 없는 파일이면 ValueError(사유)'''
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)  # 빅카인즈 엑셀에 기본 서식이 없어 openpyxl이 매번 내는 경고
            df = pd.read_excel(file, dtype=str, engine='openpyxl')
    except Exception as exc:  # 손상된 파일, 확장자만 xlsx인 파일 등 라이브러리마다 오류 종류가 다름
        raise ValueError(f'엑셀 파일을 읽지 못했어요 ({type(exc).__name__})') from exc
    missing = [h for h in HEADERS if h not in df.columns]
    if missing:
        raise ValueError(f'빅카인즈 뉴스 엑셀이 아니에요. 없는 칼럼: {", ".join(missing)}')
    if df.empty:
        raise ValueError('기사가 한 건도 없어요')

    df = df.astype(object).where(df.notna(), None)  # 빈 칸(NaN)을 None으로
    rows, broken = [], []
    for line, r in enumerate(df.to_dict('records'), start=2):  # 엑셀 1행은 칼럼 이름
        news_id, news_date = _blank(r['뉴스 식별자']) or '', _date(r['일자'])
        if not NEWS_ID.fullmatch(news_id) or news_date is None:
            broken.append(line)
            continue
        rows.append((news_id, news_date, r['언론사'] or '', r['제목'] or '', _blank(r['본문']),
                     [r[h] for h in CATEGORY_HEADERS if _blank(r[h])] or None, _split(r['기관']), _split(r['키워드']),
                     _blank(r['URL']), _blank(r['분석제외 여부']), QUERY, file_name))
    if broken:
        raise ValueError(f'뉴스 식별자나 일자가 잘못된 행이 {len(broken):,}개 있어요 (엑셀 {broken[0]}행 등). '
                         '엑셀에서 다시 저장하면 식별자가 깨질 수 있으니 내려받은 원본 파일을 올려 주세요')
    return rows
