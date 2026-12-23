'''스톡냥이 관리자 웹 (Streamlit)

- 대상: 운영 관리자만. 일반 회원 계정으로는 로그인할 수 없음 (admin_users 테이블의 관리자 계정만)
- 실행: docker compose --profile admin up -d admin → http://127.0.0.1:8502 (포트는 .env ADMIN_PORT, 기본 8502)
  - 직접 실행: 저장소 루트에서 streamlit run admin/app.py
- 화면: 홈 / 사용자 통계 / 매출 / 버그 제보 / 문제은행 / 용어 사전 / 뉴스 업로드 / 회원 계정 / 커뮤니티 관리 / 내 계정·감사 기록
- 새 앱 버그 제보·문항 신고가 있으면 사이드바 메뉴에 합계를 표시하고 로그인 직후 알림
- 일정 시간(IDLE_MINUTES) 동안 조작이 없으면 자동 로그아웃
- 화면을 다시 그릴 때마다 관리자 계정을 다시 조회해, 비활성화됐거나 비밀번호가 바뀌었으면 로그아웃
  - 비밀번호가 바뀐 것은 로그인 때 저장한 비밀번호 해시(서버 메모리의 세션에만 보관)와 비교해 판단
  - 이 화면에서 직접 비밀번호를 바꾸면 저장한 해시를 새 값으로 바꿔 로그인 유지 (account_view)
'''
import time

import psycopg
import streamlit as st

from admin_core import db
from views import (account_view, bugs_view, community_view, glossary_view, home_view, news_view, question_bank_view,
                   revenue_view, stats_view, users_view)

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
        username = st.text_input('관리자 아이디', max_chars=db.USERNAME_MAX)
        password = st.text_input('비밀번호', type='password')
        submitted = st.form_submit_button('로그인', type='primary')
    if submitted:
        try:
            with db.connect() as conn:
                admin, error = db.login(conn, username, password)
                state = db.admin_state(conn, admin['admin_id']) if admin else None
        except psycopg.OperationalError as exc:  # DB 접속 실패 (서버 꺼짐, 주소·계정 오류, 시간 초과)
            st.error(f'DB에 연결하지 못했어요: {type(exc).__name__}')
            return
        except Exception as exc:  # 그 밖의 오류는 접속 실패로 안내하지 않음
            st.error(f'로그인을 처리하지 못했어요: {type(exc).__name__}')
            return
        if error:
            st.error(error)
            return
        st.session_state.admin = admin
        st.session_state.admin_password_hash = state['password_hash']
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
            state = db.admin_state(conn, admin['admin_id'])
            counts = db.count_new_bugs(conn)
    except Exception:  # DB 접속 실패: 계정 확인을 건너뜀 (각 화면의 조회·변경도 실패하므로 조치는 할 수 없음)
        counts = {'bug': 0, 'question': 0}
    else:
        if state is None or not state['is_active']:
            logout('관리자 계정이 비활성화돼 로그아웃했어요')
            st.rerun()
        if state['password_hash'] != st.session_state.get('admin_password_hash'):
            logout('비밀번호가 바뀌어 로그아웃했어요. 새 비밀번호로 로그인해 주세요')
            st.rerun()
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
        st.Page(question_bank_view.render, title='문제은행', url_path='questions'),
        st.Page(glossary_view.render, title='용어 사전', url_path='glossary'),
        st.Page(news_view.render, title='뉴스 업로드', url_path='news'),
        st.Page(users_view.render, title='회원 계정', url_path='users'),
        st.Page(community_view.render, title='커뮤니티 관리', url_path='community'),
        st.Page(account_view.render, title='내 계정·감사 기록', url_path='account'),
    ]
    st.navigation(pages).run()


main()
