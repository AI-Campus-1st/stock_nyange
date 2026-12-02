'''매출: 코인 충전 결제 완료 주문 기준 기간별·상품별 매출, 결제 회원

- 개발 단계의 모의 결제(provider = mock)는 기본으로 제외하고, 확인용으로만 포함할 수 있음
- 주의: 현재 coin_orders는 회원 데이터 삭제 시 함께 삭제(ON DELETE CASCADE)되어, 탈퇴 회원의 과거 매출이 빠짐
'''
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from admin_core import analytics as an
from admin_core import db

KST = timezone(timedelta(hours=9))


@st.cache_data(ttl=300, show_spinner='매출 계산 중')
def load():
    with db.connect() as conn:
        orders, signup = db.load_revenue(conn)
    return orders, signup


def render():
    st.title('매출')
    c1, c2 = st.columns([2, 1])
    days = c1.radio('기간', [7, 30, 90, 365], index=1, horizontal=True, format_func=lambda d: f'최근 {d}일')
    include_mock = c2.toggle('모의 결제 포함 (개발 확인용)')
    if st.button('다시 불러오기'):
        load.clear()
    orders, signup = load()
    if not include_mock:
        orders = [o for o in orders if o['provider'] != 'mock']
    today = datetime.now(KST).date()
    start = today - timedelta(days=days - 1)
    r = an.revenue_summary(orders, len(signup), start, today, signup)
    c = st.columns(5)
    c[0].metric('매출', f'{r["total"]:,}원')
    c[1].metric('결제 건수', r['orders'])
    c[2].metric('결제 회원', r['payers'])
    c[3].metric('결제 회원당 매출 (ARPPU)', f'{r["arppu"]:,}원')
    c[4].metric('결제 회원 비율', f'{r["payer_rate"] * 100:.1f}%', help='기간 중 결제한 회원 / 전체 회원')
    if r['median_days_to_first_purchase'] is not None:
        st.caption(f'가입 후 첫 결제까지 걸린 일수 중앙값: {r["median_days_to_first_purchase"]}일')
    st.markdown('**일별 매출**')
    st.bar_chart(pd.DataFrame(r['daily']).set_index('date'), height=240)
    col_m, col_p = st.columns(2)
    with col_m:
        st.markdown('**월별 매출**')
        st.dataframe(pd.DataFrame(r['monthly']), hide_index=True, width='stretch')
    with col_p:
        st.markdown('**상품별**')
        st.dataframe(pd.DataFrame(r['by_package']), hide_index=True, width='stretch')
    st.caption('결제 완료(paid) 주문 기준, 날짜는 결제 시각의 한국 시간. 환불 처리는 아직 없음. '
               '현재 회원이 데이터를 삭제하면 그 회원의 주문도 함께 삭제되어 과거 매출에서 빠짐')
