'''뉴스 업로드: 빅카인즈에서 내려받은 엑셀을 올리면 추가 조작 없이 raw_news에 적재

- Streamlit은 화면을 조작할 때마다 render()를 처음부터 다시 실행하므로, 파일을 그대로 두면 같은 파일을 계속 적재함
  - 적재가 끝나면 업로드 칸의 key 번호를 올려 빈 칸으로 바꾸고, 결과는 session_state에 담아 다음 실행에서 한 번 표시
- 파일마다 따로 적재. 한 파일이 실패해도 나머지 파일은 적재
- 원본 파일은 서버에 저장하지 않음. 적재 이력은 감사 기록(news_upload)으로 확인
'''
import pandas as pd
import streamlit as st

from admin_core import db, news
from views.common import admin, connection, kst

MAX_FILE_MB = 50  # 한도(20,000건) 가까운 파일이 약 22MB
HISTORY_LIMIT = 20


def load_file(file):
    '''파일 1개를 검사·적재하고 (표시 종류, 안내 문구) 반환'''
    try:
        rows = news.read_rows(file, file.name)
        with db.connect() as conn:
            result = db.save_news(conn, admin(), rows, file.name)
    except ValueError as exc:  # 파일 내용 문제 (사유는 read_rows가 작성)
        return 'error', f'**{file.name}**: {exc}'
    except Exception as exc:  # DB 오류. 한 파일의 변경은 모두 취소됨
        return 'error', f'**{file.name}**: DB에 저장하지 못했어요 ({type(exc).__name__}: {exc})'
    message = (f'**{file.name}**: 새 기사 {result["inserted"]:,}건을 추가하고 기존 기사 {result["updated"]:,}건을 갱신했어요 '
               f'({result["from"]} ~ {result["to"]})')
    if len(rows) >= news.ROW_LIMIT:
        return 'warning', (f'{message}. 기사 수가 빅카인즈 1회 한도({news.ROW_LIMIT:,}건)에 닿아 오래된 기사가 빠졌을 수 있어요. '
                           '기간을 나눠 다시 내려받아 주세요')
    return 'success', message


def render():
    st.title('뉴스 업로드')
    with connection() as conn:
        status = db.news_status(conn)
        history = db.list_audit_logs(conn, limit=HISTORY_LIMIT, action='news_upload')
    cols = st.columns(3)
    cols[0].metric('수집한 기사', f'{status["total"]:,}')
    cols[1].metric('마지막 기사 날짜', str(status['last_date'] or '없음'))
    cols[2].metric('마지막 적재', kst(status['loaded_at'], '%m-%d %H:%M') or '없음')

    st.markdown(f'빅카인즈에서 검색어 **{news.QUERY}**(언론사·분류 전체)로 검색해 내려받은 엑셀을 그대로 올려 주세요. '
                '올리면 바로 DB에 저장돼요')
    st.caption('같은 기사는 중복 없이 갱신돼요. 그날 늦게 등록되는 기사가 있으니 검색 시작일을 마지막 기사 날짜보다 며칠 앞으로 잡아 주세요')
    number = st.session_state.setdefault('news_upload_number', 0)
    files = st.file_uploader('빅카인즈 엑셀 올리기 (여러 개 가능)', type=['xlsx'], accept_multiple_files=True,
                             max_upload_size=MAX_FILE_MB, key=f'news_upload_{number}')
    if files:
        with st.spinner('DB에 저장하고 있어요. 끝날 때까지 이 화면을 닫지 마세요'):
            st.session_state.news_results = [load_file(f) for f in files]
        st.session_state.news_upload_number = number + 1
        st.rerun()
    for kind, message in st.session_state.pop('news_results', []):
        getattr(st, kind)(message)

    st.subheader('최근 업로드')
    if not history:
        st.caption('아직 업로드한 기록이 없어요')
        return
    st.dataframe(pd.DataFrame([{'시각': kst(x['created_at']), '관리자': x['username'], '파일': x['target_id'],
                                '새 기사': x['detail']['inserted'], '갱신 기사': x['detail']['updated'],
                                '기간': f'{x["detail"]["from"]} ~ {x["detail"]["to"]}'} for x in history]),
                 hide_index=True, width='stretch')
