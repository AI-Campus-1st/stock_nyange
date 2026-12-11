'''버그 제보: 앱 버그 제보와 문항 신고("문제가 이상해요")의 새 제보 알림, 목록, 상태·담당자·메모 관리

- 앱 버그: 회원 앱 계정 화면(SCR-09)의 [버그 제보]로 들어온 제보 (bug_reports)
- 문항 신고: 문항 카드(CMP-03-E05)의 "문제가 이상해요" 신고 (question_reports). 문항 원문과 함께 보고 출제 중지·재개 가능
- 새 제보 수(두 종류 합계)는 사이드바 메뉴 이름과 로그인 직후 알림에도 표시
- 회원이 쓴 본문·의견은 st.text로만 표시 (마크다운·링크로 해석되지 않게)
'''
import pandas as pd
import streamlit as st

from admin_core import db
from views.common import admin, connection, flash, kst, show_flash

STATUS = {'new': '새 제보', 'in_progress': '확인 중', 'resolved': '해결', 'wontfix': '처리 안 함'}
CATEGORY = {'error': '오류', 'display': '화면 표시', 'content': '내용(문제·단어)', 'other': '기타'}
REASON = {'wrong_answer': '정답이 틀렸어요', 'ambiguous_choices': '보기가 헷갈려요',
          'data_mismatch': '자료가 맞지 않아요', 'other': '기타'}
PURPOSE = {'word': '단어 문항', 'challenge': '도전', 'custom': '맞춤 문제'}
SERVING = {'paused': '중지', 'reviewed': '중', 'auto': '중 (자동 검사)', 'waiting': '검수 대기'}


def render():
    st.title('버그 제보')
    show_flash()
    with connection() as conn:
        counts = db.count_new_bugs(conn)
        admins = db.list_admins(conn)
    # st.tabs는 저장 후 다시 그릴 때 첫 탭으로 돌아가므로, 선택을 기억하는 segmented_control 사용
    labels = {'bug': f'앱 버그 (새 {counts["bug"]})', 'question': f'문항 신고 (새 {counts["question"]})'}
    kind = st.segmented_control('종류', list(labels), format_func=labels.get, default='bug', key='bug_kind',
                                label_visibility='collapsed') or 'bug'
    if kind == 'bug':
        bug_tab(admins)
    else:
        question_tab(admins)


def status_filter(key):
    status = st.radio('상태', ['전체'] + list(STATUS.values()), horizontal=True, key=key)
    return next((k for k, v in STATUS.items() if v == status), None)


def ticket_form(kind, report, admins):
    '''상태·담당·메모 저장 양식 (앱 버그와 문항 신고 공통)'''
    admin_ids = [None] + [a['admin_id'] for a in admins]
    names = {a['admin_id']: a['display_name'] for a in admins}
    with st.form(f'{kind}_{report["report_id"]}'):
        c1, c2 = st.columns(2)
        new_status = c1.selectbox('상태', list(STATUS), index=list(STATUS).index(report['status']), format_func=STATUS.get)
        current = report['assignee_id'] if report['assignee_id'] in admin_ids else None
        assignee = c2.selectbox('담당', admin_ids, index=admin_ids.index(current),
                                format_func=lambda x: '미지정' if x is None else names[x])
        note = st.text_area('관리자 메모 (회원에게 보이지 않음)', value=report['admin_note'] or '', height=80)
        if st.form_submit_button('저장', type='primary'):
            with connection() as conn:
                error = db.update_ticket(conn, admin(), kind, report['report_id'], new_status, assignee, note.strip())
            if error:
                st.error(error)
            else:
                flash(f'#{report["report_id"]} 제보를 저장했어요 ({STATUS[new_status]})')
                st.rerun()


def bug_tab(admins):
    status_key = status_filter('bug_status')
    with connection() as conn:
        bugs = db.list_bugs(conn, status_key)
    if not bugs:
        st.write('제보가 없어요')
        return
    st.dataframe(pd.DataFrame([{'ID': b['report_id'], '접수': kst(b['created_at']), '상태': STATUS[b['status']],
                                '분류': CATEGORY[b['category']], '화면': b['screen'] or '', '제보자': b['nickname'] or '(탈퇴 회원)',
                                '담당': b['assignee'] or '', '내용': b['body'][:60]} for b in bugs]),
                 hide_index=True, width='stretch', height=300)
    options = {f'#{b["report_id"]} [{STATUS[b["status"]]}] {b["body"][:30]}': b for b in bugs}
    b = options[st.selectbox('제보 상세', list(options), key='bug_pick')]
    with st.container(border=True):
        st.caption(f'#{b["report_id"]} · {kst(b["created_at"])} · {CATEGORY[b["category"]]} · 화면 {b["screen"] or "-"} · '
                   f'앱 버전 {b["app_version"] or "-"} · 제보자 {b["nickname"] or "(탈퇴 회원)"}')
        st.text(b['body'])
        if b['resolved_at']:
            st.caption(f'처리 완료 {kst(b["resolved_at"])}')
    ticket_form('bug', b, admins)


def choice_text(choice):
    if isinstance(choice, dict):
        return str(choice.get('text') or choice.get('label') or choice)
    return str(choice)


def question_tab(admins):
    status_key = status_filter('question_status')
    with connection() as conn:
        reports = db.list_question_reports(conn, status_key)
    if not reports:
        st.write('신고가 없어요')
        return
    st.dataframe(pd.DataFrame([{'ID': r['report_id'], '접수': kst(r['created_at']), '상태': STATUS[r['status']],
                                '사유': REASON[r['reason']], '문항 ID': r['question_id'],
                                '문항': f'{PURPOSE.get(r["purpose"], r["purpose"])} · {r["chapter_no"]}장'
                                        + (f' · {r["term"]}' if r['term'] else ''),
                                '같은 문항 신고': r['same_question_reports'], '출제': SERVING[db.serving_state(r)],
                                '신고자': r['nickname'] or '(탈퇴 회원)', '담당': r['assignee'] or ''} for r in reports]),
                 hide_index=True, width='stretch', height=300)
    options = {f'#{r["report_id"]} [{STATUS[r["status"]]}] 문항 {r["question_id"]} · {REASON[r["reason"]]}': r for r in reports}
    r = options[st.selectbox('신고 상세', list(options), key='question_pick')]
    with st.container(border=True):
        st.caption(f'#{r["report_id"]} · {kst(r["created_at"])} · 신고자 {r["nickname"] or "(탈퇴 회원)"} · '
                   f'같은 문항 신고 {r["same_question_reports"]}건')
        st.markdown(f'**사유: {REASON[r["reason"]]}**')
        if r['comment']:
            st.text(r['comment'])
        if r['resolved_at']:
            st.caption(f'처리 완료 {kst(r["resolved_at"])}')
    with st.container(border=True):
        st.caption(f'문항 {r["question_id"]} · {PURPOSE.get(r["purpose"], r["purpose"])} · {r["chapter_no"]}장 · 유형 {r["qtype"]}'
                   + (f' · 단어 {r["term"]}' if r['term'] else ''))
        st.text(r['prompt'])
        for i, choice in enumerate(r['choices'] or [], start=1):
            st.text(f'{i}. {choice_text(choice)}')
        st.text(f'정답: {r["answer"]}')
        st.text(f'해설: {r["explanation"]}')
        if r['source_url']:
            st.text(f'출처: {r["source_url"]}')
        state = db.serving_state(r)
        if state == 'paused':
            st.warning('출제 중지 (재개 전까지 출제·재출제하지 않음)')
        elif state == 'reviewed':
            st.success('출제 중 (검수 완료)')
        elif state == 'auto':
            st.success('출제 중 (검수 전, 자동 검사 통과한 맞춤 문제)')
        else:
            st.info('출제 안 함 (검수 대기)')
    ticket_form('question', r, admins)
    serving_form(r)


def serving_form(r):
    '''문항 출제 중지·재개 (learn_questions.paused 변경, 사유 필수, 감사 기록)'''
    serve = r['paused']
    label = '출제 재개' if serve else '출제 중지'
    # 재개 후 상태: 재개는 중지만 풀고 검수 여부는 그대로라, 검수 전 문항은 재개해도 출제 안 함
    after = db.serving_state({**r, 'paused': False})
    with st.form(f'serve_{r["question_id"]}_{r["report_id"]}', clear_on_submit=True):
        st.markdown(f'**{label}**')
        if serve:
            st.caption('문항 내용 수정은 원본 문항 데이터에서 하고, 고친 뒤 여기서 출제를 재개해요. '
                       '재개는 중지 전 상태로 되돌리며 검수 기록은 바꾸지 않아요')
            if after == 'waiting':
                st.warning('검수 전 문항이라 재개해도 출제되지 않아요. 검수를 마친 뒤 출제돼요')
        else:
            st.caption('중지하면 이 문항은 재개 전까지 오늘의 레슨·도전·맞춤 문제·다시 나올 문제에 나오지 않아요')
        reason = st.text_input('사유', max_chars=200)
        if st.form_submit_button(label):
            with connection() as conn:
                error = db.set_question_serving(conn, admin(), r['question_id'], serve, reason.strip())
            if error:
                st.error(error)
            else:
                flash(f'문항 {r["question_id"]}: {label} 완료')
                st.rerun()
