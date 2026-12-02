'''화면 공통 도우미'''
from contextlib import contextmanager
from datetime import timezone, timedelta

import streamlit as st

from admin_core import db

KST = timezone(timedelta(hours=9))


def admin():
    return st.session_state['admin']


@contextmanager
def connection():
    '''화면 실행 1회당 DB 연결 1개. 오류가 나면 되돌리고 화면에 사유 표시'''
    try:
        with db.connect() as conn:
            yield conn
    except Exception as exc:
        st.error(f'DB 작업 중 오류가 났어요: {type(exc).__name__}: {exc}')
        st.stop()


def kst(ts, fmt='%Y-%m-%d %H:%M'):
    return '' if ts is None else ts.astimezone(KST).strftime(fmt)


def log_view_once(conn, action, target_type, target_id):
    '''같은 화면에서 같은 대상을 다시 그릴 때마다 기록하지 않도록 세션당 1번만 조회 기록'''
    key = f'viewed:{action}:{target_type}:{target_id}'
    if not st.session_state.get(key):
        db.audit(conn, admin(), action, target_type, target_id)
        conn.commit()
        st.session_state[key] = True


def flash(message, kind='success'):
    st.session_state.flash = (kind, message)


def show_flash():
    if st.session_state.get('flash'):
        kind, message = st.session_state.pop('flash')
        getattr(st, kind)(message)
