'''문제은행: 모든 문항 조회, 검수 결과·메모 기록, 출제 중지·재개, 회원 화면 그대로 미리보기

- 대상: 작성자(AI 모델·관리자·파이프라인 템플릿), 작성 방식, 출처와 관계없이 learn_questions의 모든 문항
- 위쪽: 종류(단어 / 자료 세트 / 실데이터)별 검수 결과 문항 수
- 필터: 종류, 챕터, 작성 방식, 작성자, 출제 상태, 검수 결과, 검색어(질문문·단어·문항 키·해설·자료·보기·세트 제목)
- 검수 결과: 통과 / 수정 필요 / 폐기. 도전 문항은 통과만 출제하고, 단어 문항은 수정 필요·폐기만 출제에서 제외
  (미검수도 출제). 검수 메모는 문항마다 1칸 (팀 논의 결과 또는 담당자가 정리해 덮어씀)
  - 표에서 여러 문항을 골라 결과만 한 번에 기록 (표 머리의 칸으로 전체 선택, 메모는 그대로)
  - 고른 문항 1개는 결과와 메모를 함께 저장
- 고른 문항 1개를 회원 앱 문항 화면 그대로 미리보기 (frontend/src/preview, 빌드 결과 admin/question_preview)
  - 보기를 고르고 [확인]을 누르면 정답·해설까지 회원 화면과 같게 표시. 풀이 기록은 남기지 않음
- 옆에는 회원 화면에 나오지 않는 내부 정보: 정답, AI 검수 결과, 정답 근거, 자동 검사 결과, 작성자, 검수 기록
  - AI 검수 결과: 단어 문항 원본의 출제 의도·변별력·풀이 소감·작성 모델 (기본값은 접어 둠)
- 자료 세트 문항은 세트도 검수 완료여야 출제되므로 세트 검수도 이 화면에서 함
'''
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from admin_core import db
from admin_core import question_bank as qb
from views.bugs_view import serving_form
from views.common import admin, connection, flash, kst, show_flash

PREVIEW_DIR = Path(__file__).resolve().parents[1] / 'question_preview'
LIMIT = 1000  # 표에 그리는 최대 문항 수 (넘으면 필터로 좁히도록 안내)
ALL = '전체'


@st.cache_resource
def preview_component():
    '''미리보기 컴포넌트. 빌드 결과가 없으면 None'''
    if not (PREVIEW_DIR / 'index.html').exists():
        return None
    return components.declare_component('question_preview', path=str(PREVIEW_DIR))


@st.cache_data(ttl=300)
def glossary_items():
    with connection() as conn:
        return qb.glossary_items(conn)


def pick(label, options, key, labels=None):
    '''전체 + 선택지 selectbox. 전체면 None'''
    value = st.selectbox(label, [ALL, *options], key=key,
                         format_func=lambda v: v if v == ALL or labels is None else labels[v])
    return None if value == ALL else value


def render():
    st.title('문제은행')
    st.caption('작성자·작성 방식·출처와 관계없이 모든 문항을 보고 검수해요. 도전 문항은 검수 완료만, 단어 문항은 '
               '수정 필요·폐기가 아니면 미검수여도 출제돼요. 출제 중지한 문항은 출제되지 않아요')
    show_flash()
    with connection() as conn:
        counts = qb.summary(conn)
        generators = qb.generators(conn)
        chapters = [r['chapter_no'] for r in conn.execute('SELECT chapter_no FROM learn_chapters ORDER BY 1').fetchall()]

    cols = st.columns(len(qb.KINDS))
    for col, (kind, name) in zip(cols, qb.KINDS.items()):
        col.metric(name, sum(counts.get((kind, r), 0) for r in qb.REVIEWS))
        col.caption(' · '.join(f'{label} {counts.get((kind, r), 0)}' for r, label in qb.REVIEWS.items()))

    c = st.columns(7)
    with c[0]:
        kind = pick('종류', list(qb.KINDS), 'qb_kind', qb.KINDS)
    with c[1]:
        # selectbox는 '전체'(문자열)와 같은 형식이어야 해 챕터 번호를 문자열로 넘김
        chapter = pick('챕터', [str(c) for c in chapters], 'qb_chapter', {str(c): f'{c}장' for c in chapters})
    with c[2]:
        gen_kind = pick('작성 방식', list(qb.GENERATOR_KINDS), 'qb_gen_kind', qb.GENERATOR_KINDS)
    with c[3]:
        generator = pick('작성자', generators, 'qb_generator')
    with c[4]:
        state = pick('출제 상태', list(qb.STATES), 'qb_state', qb.STATES)
    with c[5]:
        review = pick('검수 결과', list(qb.REVIEWS), 'qb_review', qb.REVIEWS)
    with c[6]:
        text = st.text_input('검색어', key='qb_text', max_chars=50).strip() or None

    with connection() as conn:
        rows = qb.list_questions(conn, limit=LIMIT, kind=kind, chapter=chapter and int(chapter), generator_kind=gen_kind,
                                 generator=generator, state=state, review=review, text=text)
    total = rows[0]['total'] if rows else 0
    if total > LIMIT:
        st.warning(f'{total}개 중 앞 {LIMIT}개만 표시해요. 필터로 좁혀 주세요')
    else:
        st.caption(f'{total}개')
    if not rows:
        st.info('조건에 맞는 문항이 없어요')
        return

    table = pd.DataFrame([{
        'ID': r['question_id'], '문항 키': r['question_key'] or '', '종류': qb.KINDS[qb.kind_of(r)], '장': r['chapter_no'],
        '단어·세트': r['term'] or (f'{r["set_key"]} #{r["set_seq"]}' if r['set_key'] else ''), '유형': r['qtype'],
        '수준': r['level'] or '', '질문문': (r['prompt'] or '')[:60], '작성자': r['generator'],
        '검수 결과': qb.REVIEWS[qb.review_of(r)], '메모': (r['review_note'] or '')[:40],
        '출제 상태': qb.STATES[db.serving_state(r)],
        '세트 검수': '' if r['set_id'] is None else ('완료' if r['set_reviewed'] else '대기'),
        '검수자': r['reviewed_by'] or '', '검수 시각': kst(r['reviewed_at']), '신고': r['reports'],
    } for r in rows])
    # 선택은 행 위치로 기억되므로, 필터·검수·출제 중지로 목록이 바뀌면 key를 바꿔 선택을 비움
    # (그대로 두면 같은 위치의 다른 문항이 골라진 채로 남음). 목록이 같으면 선택 유지
    table_key = f'qb_table:{hash(tuple(r["question_id"] for r in rows))}'
    event = st.dataframe(table, hide_index=True, width='stretch', height=380, key=table_key,
                         on_select='rerun', selection_mode='multi-row')
    selected = [rows[i] for i in event.selection.rows]
    if not selected:
        st.info('표에서 문항을 고르면 미리보기와 검수 버튼이 나와요 (여러 개를 고르면 결과를 한 번에 기록)')
        return

    review_buttons(selected)
    if len(selected) == 1:
        focus = selected[0]
    else:
        names = {r['question_id']: f'{r["question_id"]} · {r["question_key"] or r["qtype"]}' for r in selected}
        focus_id = st.selectbox('미리볼 문항', list(names), format_func=names.get, key='qb_focus')
        focus = next(r for r in selected if r['question_id'] == focus_id)
    detail(focus['question_id'])


def review_buttons(selected):
    '''고른 문항의 검수 결과를 한 번에 기록 (메모는 그대로, 이미 그 결과인 문항은 건너뜀)'''
    ids = [r['question_id'] for r in selected]
    st.caption(f'고른 {len(ids)}개 문항의 검수 결과 기록 (메모는 아래 문항별 양식에서)')
    cols = st.columns([1, 1, 1, 3])
    for col, (result, label) in zip(cols, qb.RESULTS.items()):
        todo = sum(r['review_result'] != result for r in selected)
        if col.button(f'{label} ({todo}개)', key=f'qb_bulk_{result}', disabled=todo == 0,
                      type='primary' if result == 'pass' else 'secondary'):
            with connection() as conn:
                changed = qb.set_review(conn, admin(), 'question', ids, result)
            flash(f'{len(changed)}개 문항을 {label}(으)로 기록했어요' + (' (출제 안 함)' if result != 'pass' else ''))
            st.rerun()


def review_form(target, row):
    '''문항(target = question) 또는 자료 세트(set) 1개의 검수 결과와 메모 저장'''
    key = row['question_id'] if target == 'question' else row['set_id']
    results = list(qb.RESULTS)
    with st.form(f'qb_review_{target}_{key}'):
        result = st.radio('검수 결과', results, horizontal=True, format_func=qb.RESULTS.get,
                          index=results.index(row['review_result']) if row['review_result'] else None)
        note = st.text_area('검수 메모 (한 칸, 저장하면 덮어씀)', value=row['review_note'] or '', height=100, max_chars=2000)
        if st.form_submit_button('검수 저장', type='primary'):
            if result is None:
                st.error('검수 결과를 골라 주세요')
                return
            with connection() as conn:
                changed = qb.set_review(conn, admin(), target, [key], result, note, update_note=True)
            flash(f'{"문항" if target == "question" else "자료 세트"} {key}: '
                  + (f'{qb.RESULTS[result]}(으)로 저장했어요' if changed else '바뀐 내용이 없어요'),
                  'success' if changed else 'info')
            st.rerun()


def detail(question_id):
    with connection() as conn:
        q = qb.get_question(conn, question_id)
        preview = qb.preview_of(conn, q)
        s = qb.get_set(conn, q['set_id']) if q['set_id'] else None
    left, right = st.columns([1, 1])
    with left:
        st.subheader('회원 화면 미리보기')
        component = preview_component()
        if component is None:
            st.warning('미리보기 빌드 결과(admin/question_preview)가 없어요. frontend 폴더에서 npm run build:preview를 실행해 주세요')
        else:
            # default: 컴포넌트가 값을 돌려주지 않으므로 None. key: 문항을 바꿔도 같은 iframe을 다시 씀
            component(preview=json.loads(json.dumps(preview, default=str)), glossary=glossary_items(),
                      key='qb_preview', default=None)
    with right:
        st.subheader('내부 정보')
        state = db.serving_state(q)
        if s is not None and not s['reviewed']:
            st.info('세트가 검수 전이라 문항 상태와 관계없이 출제 안 함')
        getattr(st, {'paused': 'warning', 'serving': 'success', 'waiting': 'info'}[state])(qb.STATES[state])
        st.text(f'문항 {q["question_id"]} · {q["question_key"] or "(키 없음)"} · {q["chapter_no"]}장 · {q["qtype"]}'
                + (f' · {q["level"]}/{q["stage"]}' if q['level'] else '') + (f' · {q["subcategory"]}' if q['subcategory'] else ''))
        st.text(f'작성자 {q["generator"]} ({qb.GENERATOR_KINDS[qb.generator_kind(q["generator"])]})'
                + (f' · 규칙 {q["rule_version"]}' if q['rule_version'] else '') + f' · 적재 {kst(q["created_at"])}')
        st.text(f'검수 결과: {qb.REVIEWS[qb.review_of(q)]} · {q["reviewed_by"] or "-"} {kst(q["reviewed_at"])}')
        st.text(f'정답: {q["answer"]}번')
        if q['source_url']:
            st.text(f'출처: {q["source_url"]}')
        notes, evidence = qb.split_review_notes(q['evidence'])
        ai_review(notes)
        with st.expander('정답 근거 (evidence)', expanded=False):
            st.json(evidence)
        with st.expander('자동 검사 결과 (auto_check)'):
            st.json(q['auto_check'] or {})
        with st.expander('제시 자료 원본 (materials)'):
            st.json(q['materials'] or {})
        review_form('question', q)
        if s is not None:
            set_review_form(s)
        serving_form(dict(q, report_id='bank'))


def ai_review(notes):
    '''AI 검수 결과 칸 (기본값은 접어 둠). 항목별 제목 + 본문

    - 본문은 st.text로 표시: AI가 쓴 글의 '~', '*' 같은 글자가 마크다운 서식(취소선·굵게)으로 바뀌지 않게 함
    '''
    with st.expander('AI 검수 결과 (review_notes)', expanded=False):
        if not notes:
            st.caption('AI 검수 결과가 없는 문항이에요')
            return
        for key, label in qb.REVIEW_NOTE_LABELS.items():
            st.markdown(f'**{label}**')
            st.text(notes.get(key) or '-', width='stretch')


def set_review_form(s):
    '''자료 세트 검수 결과·메모 (세트 안 문항의 검수와 별도, 세트도 통과여야 문항이 출제됨)'''
    with st.container(border=True):
        st.markdown(f'**자료 세트 {s["set_key"]}** · {s["title"] or ""}')
        st.caption(f'작성자 {s["generator"] or "-"} · 검수 결과 {qb.REVIEWS[qb.review_of(s)]} · '
                   f'{s["reviewed_by"] or "-"} {kst(s["reviewed_at"])}')
        review_form('set', s)
