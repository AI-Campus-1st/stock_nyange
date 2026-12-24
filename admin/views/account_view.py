'''내 계정(비밀번호 변경)과 관리자 감사 기록'''
import json

import pandas as pd
import streamlit as st

from admin_core import db, security
from views.common import admin, connection, kst

ACTIONS = ['전체', 'login', 'login_failed', 'glossary_add', 'glossary_edit', 'user_view', 'user_temp_password', 'user_suspend',
           'user_activate', 'community_user_view', 'restriction_add', 'restriction_revoke', 'post_rescan_request',
           'admin_password_change', 'admin_create', 'bug_report_update', 'question_report_update', 'question_pause',
           'question_resume', 'news_upload']


def render():
    st.title('내 계정·감사 기록')
    with st.expander('내 비밀번호 변경'):
        with st.form('change_pw', clear_on_submit=True):
            current = st.text_input('현재 비밀번호', type='password')
            new = st.text_input('새 비밀번호', type='password', help=f'{security.ADMIN_PASSWORD_MIN}자 이상, 영문과 숫자 함께')
            new2 = st.text_input('새 비밀번호 확인', type='password')
            if st.form_submit_button('변경'):
                problem = security.admin_password_problem(new, new2)
                if problem:
                    st.error(problem)
                else:
                    with connection() as conn:
                        error = db.change_admin_password(conn, admin(), current, new)
                        state = None if error else db.admin_state(conn, admin()['admin_id'])
                    if error:
                        st.error(error)
                    else:
                        # 이 화면은 로그인 유지: 저장한 해시를 새 값으로 바꿈 (다른 브라우저의 화면만 로그아웃, app.py)
                        st.session_state.admin_password_hash = state['password_hash']
                        st.success('비밀번호를 바꿨어요. 다른 브라우저에 열려 있던 관리자 화면은 로그아웃돼요')
    st.subheader('감사 기록')
    action = st.selectbox('작업 종류', ACTIONS)
    with connection() as conn:
        logs = db.list_audit_logs(conn, action=None if action == '전체' else action)
    st.dataframe(pd.DataFrame([{'시각': kst(x['created_at'], '%Y-%m-%d %H:%M:%S'), '관리자': x['username'], '작업': x['action'],
                                '대상': f'{x["target_type"] or ""} {x["target_id"] or ""}'.strip(),
                                '내용': json.dumps(x['detail'], ensure_ascii=False) if x['detail'] else ''} for x in logs]),
                 hide_index=True, width='stretch', height=420)
    st.caption('최근 200건. 임시 비밀번호 원문은 기록하지 않아요')
