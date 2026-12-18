'''커뮤니티 관리: 관리자 확인, 투자 권유 판별, 선동 의심 사용자, 협조 의심 계정 묶음, 신고 목록, 조치(경고·작성 제한·작성 금지·재판별 요청)

- 관리자 확인: 보류(held, 홍보)와 알림(flagged, LLM이 욕설·개인정보로 판별)을 승인·숨김·숨김과 작성 금지로 처리
- 투자 권유 판별: LLM이 권유로 판별한 게시 중 글·댓글 목록. 숨기지 않고 선동 의심 점수와 함께 모니터링
- 점수는 관리자 판단을 돕는 순위일 뿐 자동 조치하지 않음 (F-48)
- 사용자가 쓴 글 본문은 st.text로만 표시 (마크다운·링크로 해석되지 않게)
'''
import pandas as pd
import streamlit as st

from admin_core import db, signals
from views.common import admin, connection, flash, kst, log_view_once, show_flash

REASON = {'advice': '투자 권유', 'spam': '홍보·스팸', 'abuse': '욕설·비방', 'privacy': '개인정보'}
KIND = {'warning': '경고', 'write_limit': '작성 횟수 제한', 'write_ban': '작성 금지'}
SIGNAL_NAMES = {'concentration': '종목 집중', 'repetition': '반복·도배', 'moderation': '판별·신고',
                'price_timing': '주가 시점', 'account': '해금 후 학습 중단'}


@st.cache_data(ttl=120, show_spinner='점수 계산 중')
def compute(days):
    with db.connect() as conn:
        data = db.load_community(conn, days)
    results, groups = signals.score_all(data['users'], data['posts'], data['comments'], data['moderations'], data['reports'],
                                        data['likes'], data['learning'], data['prices'], db.now_utc(), days, data['news'])
    names = {u['user_id']: u['nickname'] for u in data['users']}
    return results, groups, names, data['prices']


def render():
    st.title('커뮤니티 관리')
    show_flash()
    days = st.radio('분석 기간', [7, 30], index=1, horizontal=True, format_func=lambda d: f'최근 {d}일')
    if st.button('다시 계산'):
        compute.clear()
    results, groups, names, prices = compute(days)
    spam = [r for r in results if r['spam']]
    if spam:
        st.warning(f'도배 계정 {len(spam)}명: 같은 문구 글·댓글을 {signals.SPAM_ALERT_REPEATS}개 이상 올림 '
                   '(선동 의심 사용자 탭의 도배 목록에서 확인)')
    with connection() as conn:
        review, advice = db.list_review(conn), db.list_advice(conn, days)
    if review:
        held = sum(r['status'] == 'held' for r in review)
        st.warning(f'관리자 확인이 필요한 글·댓글 {len(review)}개 (보류 {held}, 욕설·개인정보 알림 {len(review) - held}): '
                   '관리자 확인 탭에서 처리해 주세요')
    tab_review, tab_score, tab_advice, tab_group, tab_report, tab_action = st.tabs(
        [f'관리자 확인 ({len(review)})', '선동 의심 사용자', f'투자 권유 판별 ({len(advice)})', f'협조 의심 묶음 ({len(groups)})',
         '신고 목록', '조치 목록'])
    with tab_review:
        review_tab(review)
    with tab_advice:
        advice_tab(advice, {r['user_id']: r for r in results})
    with tab_score:
        score_tab(results, prices, days)
    with tab_group:
        group_tab(groups, names, {r['user_id']: r for r in results})
    with tab_report:
        report_tab()
    with tab_action:
        action_tab()


LABELS = {  # 확인 대기 상태별 (안내, 버튼 이름: 승인 / 숨김 / 숨김 + 작성 금지)
    'held': ('보류: 작성자에게만 게시된 것처럼 보이고 다른 회원에게는 안 보임', ('승인', '숨김', '숨김 + 작성 금지')),
    'flagged': ('알림: 아래 가린 문구를 *로 가리고 게시 중', ('문제없음(가림 해제)', '삭제(숨김)', '삭제 + 작성 금지')),
}


def review_tab(rows):
    st.caption('보류: 홍보 금칙어에 걸렸거나 LLM이 홍보로 판별한 글·댓글. 처리 전까지 작성자에게만 보여요. '
               '알림: LLM이 욕설·개인정보로 판별한 글·댓글(금칙어에 없는 표현). 해당 문구만 *로 가리고 게시 중이며, '
               '문제없음이면 가림을 풀고 삭제하면 숨김 처리되고 작성자에게 사유가 보여요. 가릴 문구를 찾지 못한 글은 보류로 와요. '
               '오래된 순, 처리하지 않으면 그대로 남아요')
    if not rows:
        st.write('확인할 글·댓글이 없어요')
        return
    for h in rows:
        key = f'{h["kind"]}_{h["id"]}'
        note, names = LABELS[h['status']]
        with st.container(border=True):
            where = f'글 #{h["id"]}' if h['kind'] == 'post' else f'댓글 #{h["id"]} (글 #{h["post_id"]})'
            st.markdown(f'**{where}** · {REASON.get(h["hidden_reason"], h["hidden_reason"])} · '
                        f'{h["nickname"]}(ID {h["user_id"]}) · {kst(h["created_at"])}'
                        + (f' · 종목 {h["stock_code"]}' if h['stock_code'] else ''))
            st.caption(note)
            if h['title']:
                st.text(h['title'])
            st.text(h['body'])
            if h['llm_reason']:
                st.caption(f'판별 사유: {h["llm_reason"]}')
            if h['masked_spans']:
                st.caption('가린 문구: ' + ', '.join(h['masked_spans']))
            c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
            action = ('approve' if c1.button(names[0], key=f'ok_{key}', type='primary') else
                      'hide' if c2.button(names[1], key=f'hide_{key}') else
                      'ban' if c3.button(names[2], key=f'ban_{key}') else None)
            ban_days = c4.selectbox('작성 금지 기간', [1, 3, 7, 30, 0], index=2, key=f'days_{key}', label_visibility='collapsed',
                                    format_func=lambda d: '작성 금지: 해제할 때까지' if d == 0 else f'작성 금지: {d}일')
            if action:
                with connection() as conn:
                    done = db.decide_review(conn, admin(), h['kind'], h['id'], action, ban_days or None)
                label = dict(zip(('approve', 'hide', 'ban'), names))[action]
                flash(f'{where}: {label} 처리했어요' if done else f'{where}: 작성자가 고치거나 지워 이미 확인 대상이 아니에요')
                compute.clear()
                st.rerun()


def advice_tab(rows, by_user):
    st.caption('LLM이 투자 권유로 판별했지만 게시 중인 글·댓글 (최신순). 권유 판별 건수는 선동 의심 점수의 판별·신고 신호에 반영돼요. '
               '계정 조치는 선동 의심 사용자 탭에서 해요')
    if not rows:
        st.write('투자 권유로 판별된 글·댓글이 없어요')
        return
    per_user = pd.DataFrame(rows).groupby(['user_id', 'nickname']).size().sort_values(ascending=False)
    st.dataframe(pd.DataFrame([{'닉네임': name, 'ID': uid, '권유 판별 수': int(n),
                                '점수': by_user.get(uid, {}).get('score', '-'), '단계': by_user.get(uid, {}).get('level', '-')}
                               for (uid, name), n in per_user.items()]), hide_index=True, width='stretch')
    st.dataframe(pd.DataFrame([{'작성 시각': kst(r['created_at']), '구분': '글' if r['kind'] == 'post' else '댓글',
                                'ID': r['id'], '글 ID': r['post_id'], '작성자': r['nickname'], '종목': r['stock_code'] or '',
                                '제목': r['title'] or '', '본문': r['body'][:80], '판별 사유': r['llm_reason'] or ''}
                               for r in rows]), hide_index=True, width='stretch', height=360)


def score_tab(results, prices, days):
    st.caption('점수 = 신호 5개 가중합 + 협조 묶음 가산. 강한 신호(0.5 이상)가 1개뿐이면 상한 0.4. '
               f'같은 문구 글·댓글이 {signals.SPAM_MIN_REPEATS}개 이상이면 최소 {signals.SPAM_FLOOR}(도배 하한), '
               f'{signals.SPAM_ALERT_REPEATS}개 이상이면 도배 계정으로 알림. '
               '높음 0.6 이상 / 주의 0.4 이상. 주가 시점은 같은 시기 발생 여부일 뿐 인과가 아님')
    if not results:
        st.write(f'최근 {days}일 동안 커뮤니티 활동이 없어요')
        return
    spam = [r for r in results if r['spam']]
    if spam:
        st.markdown(f'##### 도배 계정 ({len(spam)})')
        st.dataframe(pd.DataFrame([{'닉네임': r['nickname'], 'ID': r['user_id'], '같은 문구 수': r['repeats'],
                                    '점수': r['score'], '단계': r['level']}
                                   for r in sorted(spam, key=lambda r: -r['repeats'])]),
                     hide_index=True, width='stretch')
    level = st.radio('단계', ['높음·주의', '전체'], horizontal=True)
    shown = [r for r in results if level == '전체' or r['level'] != '낮음']
    table = pd.DataFrame([{'닉네임': r['nickname'], 'ID': r['user_id'], '점수': r['score'], '단계': r['level'],
                           '도배': '도배' if r['spam'] else '',
                           '주요 사유': ' / '.join(r['reasons'][:3]), '글': r['posts'], '댓글': r['comments'],
                           **{SIGNAL_NAMES[k]: v for k, v in r['signals'].items()}} for r in shown])
    st.dataframe(table, hide_index=True, width='stretch', height=300)
    if not shown:
        return
    options = {f'{r["nickname"]} (ID {r["user_id"]}) · {r["score"]} {r["level"]}': r for r in shown}
    r = options[st.selectbox('사용자 상세', list(options))]
    user_detail(r, prices, days)


def user_detail(r, prices, days):
    with connection() as conn:
        log_view_once(conn, 'community_user_view', 'user', r['user_id'])
        posts, comments = db.user_activity(conn, r['user_id'], days)
        restrictions = db.list_restrictions(conn, active_only=True, user_id=r['user_id'])
    st.markdown(f'#### {r["nickname"]} · 점수 {r["score"]} ({r["level"]})')
    for reason in r['reasons'] or ['특이 신호 없음']:
        st.markdown(f'- {reason}')
    rows = []
    for key, name in SIGNAL_NAMES.items():
        rows.append({'신호': name, '값': r['signals'][key], '가중치': signals.WEIGHTS[key],
                     '근거': ', '.join(f'{k}={v}' for k, v in (r['details'].get(key) or {}).items())})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')

    top = (r['details'].get('concentration') or {}).get('top_stock')
    if top and top in prices:
        st.markdown(f'**{top} 종가와 글 작성일** (글을 쓴 날은 아래 표 참고)')
        series = pd.DataFrame(prices[top], columns=['날짜', '종가']).set_index('날짜')
        st.line_chart(series, height=200)
        post_days = sorted({kst(p['created_at'], '%Y-%m-%d') for p in posts if p['stock_code'] == top})
        st.caption('글 작성일: ' + ', '.join(post_days))

    st.markdown(f'**최근 {days}일 글 {len(posts)}개**')
    if posts:
        st.dataframe(pd.DataFrame([{'ID': p['post_id'], '작성': kst(p['created_at']), '종목': p['stock_code'] or '',
                                    '제목': p['title'], '상태': p['status'], '최근 판별': p['last_verdict'] or '',
                                    '좋아요': p['like_count'], '신고': p['report_count']} for p in posts]),
                     hide_index=True, width='stretch')
        with st.expander('글 본문 보기'):
            for p in posts[:20]:
                st.caption(f'#{p["post_id"]} {kst(p["created_at"])} · {p["stock_code"] or "종목 없음"}')
                st.text(f'{p["title"]}\n{p["body"]}')
    if comments:
        with st.expander(f'댓글 {len(comments)}개'):
            for c in comments[:30]:
                st.caption(f'글 #{c["post_id"]} · {kst(c["created_at"])} · {c["status"]}')
                st.text(c['body'])

    st.markdown('**조치**')
    if restrictions:
        for x in restrictions:
            st.info(f'진행 중: {KIND[x["kind"]]}' + (f' (하루 {x["daily_limit"]}개)' if x['daily_limit'] else '')
                    + f' · ~{kst(x["ends_at"]) or "해제할 때까지"} · {x["reason"]} · 처리 {x["admin"]}')
    c1, c2 = st.columns(2)
    with c1, st.form(f'restrict_{r["user_id"]}'):
        kind = st.selectbox('조치 종류', list(KIND), format_func=KIND.get)
        period = st.selectbox('기간', [1, 3, 7, 30, 0], index=2, format_func=lambda d: '해제할 때까지' if d == 0 else f'{d}일')
        daily = st.number_input('하루 작성 가능 수 (작성 횟수 제한일 때)', min_value=1, max_value=20, value=2)
        reason = st.text_input('사유 (감사 기록·조치 목록에 표시)')
        if st.form_submit_button('조치 저장', type='primary'):
            if not reason.strip():
                st.error('사유를 써 주세요')
            else:
                with connection() as conn:
                    db.add_restriction(conn, admin(), r['user_id'], kind, reason.strip(), period or None,
                                       int(daily) if kind == 'write_limit' else None)
                flash(f'{r["nickname"]}: {KIND[kind]} 조치를 저장했어요')
                st.rerun()
    with c2, st.form(f'rescan_{r["user_id"]}'):
        st.caption('선택한 글을 다음 주기 DB 스캔에서 먼저 다시 판별해요. 게시 상태는 바꾸지 않아요')
        picked = st.multiselect('재판별 요청할 글', [p['post_id'] for p in posts],
                                format_func=lambda pid: f'#{pid} ' + next(p['title'] for p in posts if p['post_id'] == pid))
        if st.form_submit_button('재판별 요청'):
            with connection() as conn:
                n = db.request_rescan(conn, admin(), picked)
            flash(f'글 {n}개를 재판별 대상으로 표시했어요')
            st.rerun()


def group_tab(groups, names, by_user):
    st.caption(f'글 등록 후 {signals.FAST_LIKE_MINUTES}분 안에 서로 좋아요를 주고받거나, '
               f'같은 종목 글을 {signals.CO_POST_MINUTES}분 안에 함께 올리거나, '
               f'{signals.COPY_WINDOW_HOURS}시간 안에 계정 {signals.COPY_MIN_ACCOUNTS}개 이상이 같은 문구 글을 올린 계정 쌍을 이어 붙인 묶음. '
               '같은 문구는 수집한 뉴스와 겹치는 부분을 빼고 비교')
    if not groups:
        st.write('협조 의심 묶음이 없어요')
        return
    for g in groups:
        with st.container(border=True):
            members = ', '.join(f'{names.get(m, m)}({by_user[m]["score"] if m in by_user else "-"})' for m in g['members'])
            st.markdown(f'**묶음 {g["group_id"]}** · {len(g["members"])}개 계정: {members}')
            if g['top_stocks']:
                st.caption('주로 쓴 종목: ' + ', '.join(f'{code} {n}개' for code, n in g['top_stocks']))
            if g.get('news_titles'):
                st.warning('뉴스 기사 포함: 같은 문구 글 상당수가 아래 기사를 퍼 왔어요. 기사 부분은 빼고 비교했으므로, '
                           '겹친 문구가 기사 뒷부분(수집 범위 밖)인지 기사에 덧붙인 홍보 문구인지 글 본문을 확인해 주세요')
                st.text('퍼 온 기사: ' + ' / '.join(g['news_titles']))
            st.dataframe(pd.DataFrame([{'계정 A': names.get(a, a), '계정 B': names.get(b, b), '빠른 좋아요': e['fast_likes'],
                                        '동시 작성': e['co_posts'], '같은 문구': e.get('copies', 0),
                                        '뉴스 겹침': e.get('news_like', 0), '근거': ' / '.join(e['reasons'])}
                                       for (a, b), e in g['edges'].items()]), hide_index=True, width='stretch')


def report_tab():
    with connection() as conn:
        reports = db.recent_reports(conn)
    if not reports:
        st.write('신고가 없어요')
        return
    st.caption('신고는 바로 숨기지 않고 다음 DB 스캔에서 먼저 재판별돼요 (F-48)')
    st.dataframe(pd.DataFrame([{'신고 시각': kst(x['created_at']), '사유': x['reason'], '신고자': x['reporter'],
                                '글 ID': x['post_id'], '댓글 ID': x['comment_id'] or '', '작성자': x['author'],
                                '제목': x['title'], '상태': x['status'], '누적 신고': x['report_count']} for x in reports]),
                 hide_index=True, width='stretch', height=360)


def action_tab():
    include_past = st.toggle('지난 조치도 보기')
    with connection() as conn:
        rows = db.list_restrictions(conn, active_only=not include_past)
    if not rows:
        st.write('조치가 없어요')
        return
    for x in rows:
        c1, c2 = st.columns([5, 1])
        state = f'해제 {kst(x["revoked_at"])} ({x["revoked_by"]})' if x['revoked_at'] else f'~{kst(x["ends_at"]) or "해제할 때까지"}'
        c1.write(f'{x["nickname"]} · {KIND[x["kind"]]}' + (f' 하루 {x["daily_limit"]}개' if x['daily_limit'] else '')
                 + f' · {x["reason"]} · {kst(x["starts_at"])} · {state} · 처리 {x["admin"]}')
        if not x['revoked_at'] and c2.button('해제', key=f'revoke_{x["restriction_id"]}'):
            with connection() as conn:
                db.revoke_restriction(conn, admin(), x['restriction_id'])
            flash(f'{x["nickname"]}: {KIND[x["kind"]]} 조치를 해제했어요')
            st.rerun()
