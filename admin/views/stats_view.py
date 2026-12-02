'''사용자 통계: 일·주·월 활동 사용자, 이용 기간·잔존율, 이탈 직전 행동, 탈퇴 사유 설문

- 활동일은 user_activity_days(로그인·앱 사용일) 기준. 날짜는 한국 시간
- 이탈 직전 행동은 원인 단정이 아닌 참고 지표. 실제 사유는 탈퇴 설문 탭 참고
'''
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from admin_core import analytics as an
from admin_core import db

KST = timezone(timedelta(hours=9))


def today_kst():
    return datetime.now(KST).date()


@st.cache_data(ttl=300, show_spinner='통계 계산 중')
def compute(days):
    today = today_kst()
    start = today - timedelta(days=days - 1)
    with db.connect() as conn:
        data = db.load_stats(conn, start - timedelta(days=29))  # MAU 계산에 30일 전 활동까지 필요
    users = data['users']
    life = an.lifetimes(users, data['activity'], today)
    return {
        'today': today, 'start': start,
        'series': an.active_series(data['activity'], start, today),
        'new': an.new_users_series(users, start, today),
        'life': life,
        'life_summary': an.lifetime_summary(life),
        'cohorts': an.cohort_retention(users, data['activity'], today),
        'churn': an.churn_analysis(life, data['lessons'], data['words'], data['learning']),
        'surveys': data['surveys'],
    }


def render():
    st.title('사용자 통계')
    days = st.radio('기간', [7, 30, 90], index=1, horizontal=True, format_func=lambda d: f'최근 {d}일')
    if st.button('다시 계산'):
        compute.clear()
    r = compute(days)
    tab_active, tab_life, tab_churn, tab_survey = st.tabs(['활동 사용자', '이용 기간·잔존율', '이탈 분석', '탈퇴 사유 설문'])
    with tab_active:
        active_tab(r)
    with tab_life:
        life_tab(r)
    with tab_churn:
        churn_tab(r)
    with tab_survey:
        survey_tab(r)


def active_tab(r):
    last = r['series'][-1]
    c = st.columns(4)
    c[0].metric('오늘 DAU', last['dau'])
    c[1].metric('WAU (최근 7일)', last['wau'])
    c[2].metric('MAU (최근 30일)', last['mau'])
    c[3].metric('고착도 DAU/MAU', f'{last["stickiness"] * 100:.0f}%', help='월 활동 회원 중 오늘 들어온 비율')
    df = pd.DataFrame(r['series']).set_index('date')
    st.markdown('**일·주·월 활동 사용자 추이**')
    st.line_chart(df[['dau', 'wau', 'mau']].rename(columns={'dau': 'DAU', 'wau': 'WAU', 'mau': 'MAU'}), height=260)
    st.markdown('**신규 가입자**')
    st.bar_chart(pd.DataFrame(r['new']).set_index('date').rename(columns={'new_users': '신규 가입'}), height=180)
    st.caption('활동일 = 로그인하거나 앱을 사용한 날 (user_activity_days). 날짜는 한국 시간')


def life_tab(r):
    buckets, summary = r['life_summary']
    c = st.columns(4)
    c[0].metric('전체 회원', summary['members'])
    c[1].metric(f'이탈 회원 ({an.CHURN_DAYS}일 이상 미접속)', summary['churned'])
    c[2].metric('이탈률', f'{summary["churn_rate"] * 100:.0f}%')
    c[3].metric('이탈 회원 이용 기간 중앙값', f'{summary["median_span_churned"]}일' if summary['median_span_churned'] else '-')
    st.markdown('**이용 기간 구간별 회원 수** (첫 활동일 ~ 마지막 활동일)')
    st.bar_chart(pd.DataFrame(buckets).set_index('구간'), height=220, stack=True)
    st.markdown('**가입 주별 잔존율** (가입 주 = 0주차, 그 주에 하루라도 접속한 비율)')
    cohorts = pd.DataFrame(r['cohorts'])
    if cohorts.empty:
        st.write('가입자가 없어요')
    else:
        week_cols = [c for c in cohorts.columns if c.endswith('주차')]
        st.dataframe(cohorts.style.format({c: lambda v: '' if pd.isna(v) else f'{v * 100:.0f}%' for c in week_cols}),
                     hide_index=True, width='stretch')
    with st.expander('회원별 이용 기간'):
        st.dataframe(pd.DataFrame([{'닉네임': x['nickname'], '가입일': x['created_on'], '첫 활동': x['first_active'],
                                    '마지막 활동': x['last_active'], '활동 일수': x['active_days'], '이용 기간(일)': x['span_days'],
                                    '미접속 일수': x['days_since_last'], '이탈': '예' if x['churned'] else ''}
                                   for x in sorted(r['life'], key=lambda x: -x['days_since_last'])]),
                     hide_index=True, width='stretch', height=320)


def churn_tab(r):
    flag_rows, stop_rows, detail = r['churn']
    st.caption(f'{an.CHURN_DAYS}일 넘게 접속하지 않은 회원의 이탈 직전 행동이에요. 원인을 단정하지 않는 참고 지표이며, '
               '실제 사유는 탈퇴 사유 설문 탭에서 확인해요')
    if not detail:
        st.write('이탈 회원이 없어요')
        return
    c1, c2 = st.columns(2)
    with c1:
        st.markdown('**이탈 직전 행동** (한 회원이 여러 항목에 해당할 수 있음)')
        st.dataframe(pd.DataFrame(flag_rows), hide_index=True, width='stretch')
    with c2:
        st.markdown('**멈춘 지점** (마지막으로 완료한 레슨)')
        st.bar_chart(pd.DataFrame(stop_rows).set_index('멈춘 지점'), height=260)
    with st.expander(f'이탈 회원 {len(detail)}명'):
        st.dataframe(pd.DataFrame([{'닉네임': x['nickname'], '마지막 활동': x['last_active'], '이용 기간(일)': x['span_days'],
                                    '멈춘 지점': '-' if x['stop'] is None else f'{x["stop"][0]}장 {x["stop"][1]}',
                                    '이탈 직전 행동': ', '.join(an.CHURN_FLAGS[f] for f in x['flags'])} for x in detail]),
                     hide_index=True, width='stretch', height=320)


def survey_tab(r):
    surveys = r['surveys']
    st.caption('내 데이터 전체 삭제(탈퇴) 때 받은 선택 설문이에요. 회원 정보와 연결하지 않고 익명으로 저장해요')
    if not surveys:
        st.write('이 기간에 받은 설문이 없어요')
        return
    rows, buckets = an.survey_summary(surveys)
    st.metric('설문 응답', len(surveys))
    c1, c2 = st.columns(2)
    with c1:
        st.markdown('**사유별 응답** (복수 선택)')
        st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')
    with c2:
        st.markdown('**이용 기간별 사유**')
        st.dataframe(pd.DataFrame(buckets), hide_index=True, width='stretch')
    comments = [s for s in surveys if s['comment']]
    with st.expander(f'직접 쓴 의견 {len(comments)}개'):
        for s in comments:
            st.caption(f'{s["created_on"]} · 이용 {s["member_days"]}일 · 완료 레슨 {s["lessons_completed"]}개'
                       + (' · 수료' if s['course_completed'] else ''))
            st.text(s['comment'])
