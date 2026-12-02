'''스톡냥이 관리자 웹 (Streamlit)

- 대상: 운영 관리자만. 일반 회원 계정으로는 로그인할 수 없음 (admin_users 테이블의 관리자 계정만)
- 실행: docker compose --profile admin up -d admin → http://127.0.0.1:8502 (포트는 .env ADMIN_PORT, 기본 8502)
  - 직접 실행: 저장소 루트에서 streamlit run admin/app.py
- 화면: 홈 / 사용자 통계 / 매출 / 버그 제보 / 용어 사전 / 회원 계정 / 커뮤니티 관리 / 내 계정·감사 기록
- 새 앱 버그 제보·문항 신고가 있으면 사이드바 메뉴에 합계를 표시하고 로그인 직후 알림
- 일정 시간(IDLE_MINUTES) 동안 조작이 없으면 자동 로그아웃
'''
import time

import streamlit as st

from admin_core import db
from views import account_view, bugs_view, community_view, glossary_view, home_view, revenue_view, stats_view, users_view

IDLE_MINUTES = 30

st.set_page_config(page_title='스톡냥이 관리자', layout='wide')


def logout(message=None):
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    if message:
        st.session_state.login_notice = message


def login_page():
    st.title('스톡냥이 관리자')
    st.caption('운영 관리자 전용 화면이에요. 관리자 계정으로 로그인해 주세요')
    if st.session_state.get('login_notice'):
        st.info(st.session_state.pop('login_notice'))
    with st.form('admin_login'):
        username = st.text_input('관리자 아이디')
        password = st.text_input('비밀번호', type='password')
        submitted = st.form_submit_button('로그인', type='primary')
    if submitted:
        try:
            with db.connect() as conn:
                admin, error = db.login(conn, username, password)
        except Exception as exc:  # DB 접속 실패 등
            st.error(f'DB에 연결하지 못했어요: {type(exc).__name__}')
            return
        if error:
            st.error(error)
            return
        st.session_state.admin = admin
        st.session_state.last_seen = time.time()
        st.session_state.notify_bugs = True
        st.rerun()


def main():
    admin = st.session_state.get('admin')
    if admin is None:
        login_page()
        return
    if time.time() - st.session_state.get('last_seen', 0) > IDLE_MINUTES * 60:
        logout(f'{IDLE_MINUTES}분 동안 조작이 없어 로그아웃했어요')
        st.rerun()
    st.session_state.last_seen = time.time()
    try:
        with db.connect() as conn:
            counts = db.count_new_bugs(conn)
    except Exception:
        counts = {'bug': 0, 'question': 0}
    new_bugs = counts['bug'] + counts['question']
    if st.session_state.pop('notify_bugs', False) and new_bugs:
        st.toast(f'새 제보가 {new_bugs}건 있어요 (앱 버그 {counts["bug"]}건, 문항 신고 {counts["question"]}건)')
    with st.sidebar:
        st.markdown(f'**{admin["display_name"]}** ({admin["username"]})')
        if st.button('로그아웃', width='stretch'):
            logout('로그아웃했어요')
            st.rerun()
    pages = [
        st.Page(home_view.render, title='홈', url_path='home', default=True),
        st.Page(stats_view.render, title='사용자 통계', url_path='stats'),
        st.Page(revenue_view.render, title='매출', url_path='revenue'),
        st.Page(bugs_view.render, title=f'버그 제보 ({new_bugs})' if new_bugs else '버그 제보', url_path='bugs'),
        st.Page(glossary_view.render, title='용어 사전', url_path='glossary'),
        st.Page(users_view.render, title='회원 계정', url_path='users'),
        st.Page(community_view.render, title='커뮤니티 관리', url_path='community'),
        st.Page(account_view.render, title='내 계정·감사 기록', url_path='account'),
    ]
    st.navigation(pages).run()


main()
