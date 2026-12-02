'''홈: 주요 수치와 바로가기'''
import streamlit as st

from admin_core import db
from views.common import connection


def render():
    st.title('홈')
    with connection() as conn:
        c = db.dashboard_counts(conn)
    cols = st.columns(4)
    cols[0].metric('회원', f'{c["users"]:,}')
    cols[1].metric('정지 계정', c['suspended'])
    cols[2].metric('임시 비밀번호 사용 중', c['temp_password'])
    cols[3].metric('용어 사전 단어', f'{c["glossary"]:,}')
    cols = st.columns(4)
    cols[0].metric('최근 7일 커뮤니티 글', c['posts_7d'])
    cols[1].metric('최근 7일 신고', c['reports_7d'])
    cols[2].metric('진행 중인 커뮤니티 조치', c['active_restrictions'])
    cols[3].metric('새 버그 제보', c['new_bugs'])
    cols = st.columns(4)
    cols[0].metric('새 문항 신고', c['new_question_reports'])
    cols[1].metric('신고로 출제 중지한 문항', c['paused_questions'])
    st.divider()
    st.markdown('- **사용자 통계**: 일·주·월 활동 사용자, 이용 기간·잔존율, 이탈 직전 행동, 탈퇴 사유 설문\n'
                '- **매출**: 코인 충전 기간별·상품별 매출, 결제 회원\n'
                '- **버그 제보**: 앱 버그 제보와 문항 "문제가 이상해요" 신고. 새 제보 알림, 상태·담당·메모 관리, 문항 출제 중지·재개\n'
                '- **용어 사전**: 단어 추가·수정, CSV 내려받기\n'
                '- **회원 계정**: 회원 조회, 정지·해제, 비밀번호 분실 시 임시 비밀번호 발급\n'
                '- **커뮤니티 관리**: 선동 의심 점수, 협조 의심 계정 묶음, 신고 목록, 경고·작성 제한·재판별 요청\n'
                '- **내 계정·감사 기록**: 내 비밀번호 변경, 관리자 작업 기록')
