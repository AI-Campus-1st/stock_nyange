'''홈: 주요 수치, 데이터 갱신 상태, 바로가기'''
import streamlit as st

from admin_core import analytics, db
from views.common import connection


def render():
    st.title('홈')
    with connection() as conn:
        c = db.dashboard_counts(conn)
        runs = db.pipeline_status(conn)
        base_date = db.price_base_date(conn)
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
    render_refresh(runs, base_date)
    st.divider()
    st.markdown('- **사용자 통계**: 일·주·월 활동 사용자, 이용 기간·잔존율, 이탈 직전 행동, 탈퇴 사유 설문\n'
                '- **매출**: 코인 충전 기간별·상품별 매출, 결제 회원\n'
                '- **버그 제보**: 앱 버그 제보와 문항 "문제가 이상해요" 신고. 새 제보 알림, 상태·담당·메모 관리, 문항 출제 중지·재개\n'
                '- **문제은행**: 모든 문항 조회(작성자·작성 방식·출처 무관), 회원 화면 그대로 미리보기, 검수 결과(통과·수정 필요·폐기)·메모 기록, 출제 중지·재개\n'
                '- **용어 사전**: 단어 추가·수정, CSV 내려받기\n'
                '- **뉴스 업로드**: 빅카인즈 뉴스 엑셀을 올려 DB에 저장, 업로드 기록\n'
                '- **회원 계정**: 회원 조회, 정지·해제, 비밀번호 분실 시 임시 비밀번호 발급\n'
                '- **커뮤니티 관리**: 선동 의심 점수, 협조 의심 계정 묶음, 신고 목록, 경고·작성 제한·재판별 요청\n'
                '- **내 계정·감사 기록**: 내 비밀번호 변경, 관리자 작업 기록')


def render_refresh(runs, base_date):
    '''데이터 갱신 상태: 앱 데이터 기준일과 파이프라인 단계별 마지막 실행 (pipeline/run_all.py 기록)'''
    st.divider()
    st.subheader('데이터 갱신 상태')
    now = db.now_utc()
    rows = [{'단계': r['step'], '주기': r['schedule'],
             '상태': analytics.refresh_state(r['schedule'], r['last_status'], r['last_success_at'], now),
             '마지막 성공': r['last_success_at'], '마지막 실행': r['last_started_at'], '오류': r['last_error'] or ''}
            for r in runs]
    delayed = [r['단계'] for r in rows if r['상태'] in ('갱신 지연', '최근 실행 실패')]
    st.caption(f'앱 데이터 기준일(KRX 시세 마지막 거래일): {base_date or "없음"}')
    if not rows:
        st.info('실행 기록이 없음. 서버 cron(pipeline/crontab.example) 등록 후 표시')
        return
    if delayed:
        st.warning(f'확인 필요: {", ".join(delayed)}')
    st.dataframe(rows, hide_index=True, use_container_width=True)
