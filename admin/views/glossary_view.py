'''용어 사전: 검색, 단어 추가·수정, CSV 내려받기

- 출제 대상으로 저장하려면 용어 난이도와 최고 수준을 함께 골라야 함 (레슨 구성에 두 값이 모두 필요)
- 웹에서 고친 내용은 DB에 바로 반영. 원본 CSV(shared/glossary_terms.csv)로 다시 적재하면 덮어써지므로
  CSV를 내려받아 저장소의 원본도 함께 갱신해야 함
'''
import pandas as pd
import streamlit as st

from admin_core import db, glossary
from views.common import admin, connection, flash, kst, show_flash

FIELDS = [('term', '용어'), ('category', '분류'), ('subcategory', '하위 분류'), ('english', '영문/약어'),
          ('explanation', '쉬운 풀이'), ('source_hint', '주로 나오는 자료'), ('frequency', '자료 빈도'), ('source', '출처'),
          ('quiz_target', '출제 대상'), ('difficulty', '용어 난이도'), ('max_level', '최고 수준'),
          ('has_challenge', '도전 세트 (고수)')]
QUIZ_TARGETS = {'전체': None, '예': True, '아니요': False}  # 목록의 출제 대상 선택 칸


def level_select(column, label, options, value, help_text):
    '''용어 난이도·최고 수준 선택 칸. 값이 없으면 고르지 않은 상태로 시작'''
    return column.selectbox(label, options, index=options.index(value) if value else None, placeholder='출제 대상이면 필수',
                            help=help_text)


def word_form(key, initial=None, lock_key=False):
    initial = initial or {}
    with st.form(key):
        c1, c2 = st.columns(2)
        term = c1.text_input('용어', value=initial.get('term') or '', disabled=lock_key)
        cats = list(glossary.CATEGORIES)
        category = c2.selectbox('분류', cats, index=cats.index(initial['category']) if initial.get('category') in cats else 0,
                                disabled=lock_key)
        c3, c4 = st.columns(2)
        subcategory = c3.text_input('하위 분류', value=initial.get('subcategory') or '', max_chars=30)
        english = c4.text_input('영문/약어', value=initial.get('english') or '', max_chars=120)
        explanation = st.text_area('쉬운 풀이', value=initial.get('explanation') or '', height=90)
        c5, c6 = st.columns([3, 1])
        source_hint = c5.text_input('주로 나오는 자료 (예시)', value=initial.get('source_hint') or '')
        frequency = c6.text_input('자료 빈도', value='' if initial.get('frequency') is None else str(initial['frequency']))
        c7, c8 = st.columns([3, 1])
        source = c7.text_input('출처 (여러 곳이면 "; "로 병기)', value=initial.get('source') or '')
        quiz_target = c8.checkbox('출제 대상', value=initial.get('quiz_target', True) is not False)
        c9, c10 = st.columns(2)
        difficulty = level_select(c9, '용어 난이도', glossary.DIFFICULTIES, initial.get('difficulty'),
                                  '일반인에게 익숙한 정도예요 (하 = 익숙함, 상 = 생소함). 출제 대상이 아니면 비워서 저장해요')
        max_level = level_select(c10, '최고 수준', glossary.MAX_LEVELS, initial.get('max_level'),
                                 '만들 수 있는 가장 높은 단어 문항 수준이에요. 하수는 뜻만, 중수는 투자자에게 생기는 결과까지 물을 수 있는 용어예요. '
                                 '고수는 도전 자료 세트를 적재할 때 자동으로 정해지고, 목록의 도전 세트 열에서 볼 수 있어요')
        submitted = st.form_submit_button('수정 저장' if lock_key else '추가', type='primary')
    if not submitted:
        return None
    return {'term': initial.get('term') if lock_key else term, 'category': initial.get('category') if lock_key else category,
            'subcategory': subcategory, 'english': english, 'explanation': explanation, 'source_hint': source_hint,
            'frequency': frequency, 'source': source, 'quiz_target': quiz_target, 'difficulty': difficulty,
            'max_level': max_level}


def save(form, original_key=None):
    try:
        word = glossary.validate_word(form)
    except ValueError as exc:
        for problem in exc.args[0]:
            st.error(problem)
        return
    with connection() as conn:
        error = db.save_word(conn, admin(), word, original_key)
    if error:
        st.error(error)
        return
    if original_key is None:
        st.session_state.words_added = st.session_state.get('words_added', 0) + 1
    flash(f'{"수정" if original_key else "추가"}했어요: {word["term"]} ({word["category"]})')
    st.rerun()


def render():
    st.title('용어 사전')
    show_flash()
    with connection() as conn:
        all_rows = db.list_glossary(conn)
    c1, c2, c3, c4 = st.columns([2, 2, 3, 3])
    category = c1.selectbox('분류', ['전체'] + list(glossary.CATEGORIES))
    quiz_target = c2.selectbox('출제 대상', list(QUIZ_TARGETS))
    source = c3.selectbox('출처', ['전체'] + sorted({s for r in all_rows if r['source'] for s in r['source'].split('; ')}))
    query = c4.text_input('검색 (용어·영문·풀이)')
    with connection() as conn:
        rows = db.list_glossary(conn, None if category == '전체' else category, query or None, QUIZ_TARGETS[quiz_target],
                                None if source == '전체' else source)
    st.caption(f'{len(rows):,}개 표시 · 전체 {len(all_rows):,}개')
    table = pd.DataFrame([{label: r[key] for key, label in FIELDS} | {'수정 시각': kst(r['updated_at'])} for r in rows])
    st.dataframe(table, hide_index=True, width='stretch', height=320)
    st.download_button('CSV 내려받기 (shared/glossary_terms.csv 형식)', glossary.to_csv(all_rows).encode('utf-8'),
                       file_name='glossary_terms.csv', mime='text/csv')
    st.caption('웹에서 고친 단어는 CSV를 내려받아 저장소의 shared/glossary_terms.csv에도 반영해 주세요. '
               '원본 CSV로 다시 적재(load_raw.py glossary)하면 CSV 내용으로 덮어써요')

    tab_add, tab_edit = st.tabs(['단어 추가', '단어 수정'])
    with tab_add:
        form = word_form(f'add_word_{st.session_state.get("words_added", 0)}')  # 추가에 성공했을 때만 key가 바뀌어 입력 칸이 비워짐
        if form:
            save(form)
    with tab_edit:
        if not rows:
            st.write('위 검색 결과에서 고를 단어가 없어요')
            return
        options = {f'{r["term"]} ({r["category"]})': r for r in rows}
        picked = st.selectbox('수정할 단어 (위 검색 결과 기준)', list(options))
        target = options[picked]
        st.caption('용어와 분류는 기본 키라 바꿀 수 없어요. 바꾸려면 새 단어로 추가해 주세요')
        form = word_form(f'edit_{picked}', target, lock_key=True)
        if form:
            save(form, (target['term'], target['category']))
