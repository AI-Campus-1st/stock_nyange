'''회원 계정: 조회, 정지·해제, 임시 비밀번호 발급

- 임시 비밀번호: 회원이 비밀번호를 잊었다고 요청하면 발급
  - 서비스는 이메일·전화번호를 받지 않으므로, 요청자가 계정 주인인지 확인하는 방법은 운영 규칙으로 정해야 함 (tech_spec 11-2)
  - 원문은 이 화면에 한 번만 표시. 회원은 임시 비밀번호로 로그인한 뒤 새 비밀번호를 정해야 서비스를 쓸 수 있음
'''
import pandas as pd
import streamlit as st

from admin_core import db, security
from views.common import admin, connection, flash, kst, log_view_once, show_flash

STATUS = {'active': '정상', 'suspended': '정지'}


def render():
    st.title('회원 계정')
    show_flash()
    c1, c2 = st.columns([2, 1])
    query = c1.text_input('닉네임 검색')
    status = c2.selectbox('상태', ['전체', '정상', '정지'])
    status_key = {'정상': 'active', '정지': 'suspended'}.get(status)
    with connection() as conn:
        users = db.list_users(conn, query or None, status_key)
    st.caption(f'{len(users)}명 (최근 가입 순, 최대 200명)')
    table = pd.DataFrame([{
        'ID': u['user_id'], '닉네임': u['nickname'], '가입': kst(u['created_at'], '%Y-%m-%d'), '상태': STATUS[u['status']],
        '임시 비밀번호': f'사용 중 (~{kst(u["temp_password_expires_at"])})' if u['must_change_password'] else '',
        '완료 레슨': u['lessons_completed'], '수료일': u['completed_on'] or '', '커뮤니티 글': u['posts']} for u in users])
    st.dataframe(table, hide_index=True, width='stretch', height=300)
    if not users:
        return

    st.subheader('계정 관리')
    options = {f'{u["nickname"]} (ID {u["user_id"]})': u for u in users}
    user = options[st.selectbox('회원 선택', list(options))]
    with connection() as conn:
        log_view_once(conn, 'user_view', 'user', user['user_id'])
    st.write(f'상태: **{STATUS[user["status"]]}** · 가입 {kst(user["created_at"])} · 완료 레슨 {user["lessons_completed"]}개')

    col_pw, col_status = st.columns(2)
    with col_pw, st.container(border=True):
        st.markdown('**임시 비밀번호 발급**')
        st.caption(f'발급 즉시 기존 비밀번호는 쓸 수 없고, 로그인된 기기도 모두 로그아웃돼요. '
                   f'임시 비밀번호는 {security.TEMP_PASSWORD_HOURS}시간 동안만 유효해요. '
                   '회원은 로그인 후 새 비밀번호를 정해야 해요')
        with st.form(f'temp_pw_{user["user_id"]}'):
            reason = st.text_input('요청 경로·사유 (감사 기록에 남음)', placeholder='예: 문의 게시판 요청, 가입일·최근 학습 확인')
            confirmed = st.checkbox('요청자가 이 계정의 주인인지 운영 규칙에 따라 확인했어요')
            submitted = st.form_submit_button('임시 비밀번호 발급', type='primary')
        if submitted:
            if not confirmed or not reason.strip():
                st.error('사유를 쓰고 본인 확인에 체크해 주세요')
            else:
                with connection() as conn:
                    temp, expires = db.issue_temp_password(conn, admin(), user['user_id'], reason.strip())
                st.success(f'임시 비밀번호를 발급했어요. 이 화면을 벗어나면 다시 볼 수 없어요 (유효: {kst(expires)}까지)')
                st.code(temp, language=None)
    with col_status, st.container(border=True):
        st.markdown('**계정 정지·해제**')
        st.caption('정지된 계정은 로그인할 수 없어요. 커뮤니티 글쓰기만 막으려면 커뮤니티 관리의 작성 제한을 쓰세요')
        target = 'suspended' if user['status'] == 'active' else 'active'
        with st.form(f'status_{user["user_id"]}'):
            reason = st.text_input('사유 (감사 기록에 남음)')
            submitted = st.form_submit_button('계정 정지' if target == 'suspended' else '정지 해제')
        if submitted:
            if not reason.strip():
                st.error('사유를 써 주세요')
            else:
                with connection() as conn:
                    db.set_user_status(conn, admin(), user['user_id'], target, reason.strip())
                flash(f'{user["nickname"]}: {"정지" if target == "suspended" else "정지 해제"}했어요')
                st.rerun()
