'''문제은행: 모든 문항 조회, 검수 결과·메모 기록, 사용자 화면 미리보기 자료

- 대상: learn_questions 전체 (작성자·작성 방식·출처와 관계없이). 도전 자료 세트는 learn_challenge_sets
- 문항 종류: 단어 문항(purpose = word) / 자료 세트 문항(challenge, set_id 있음) / 실데이터 문항(challenge, set_id 없음)
- 작성 방식: generator 표기로 구분 (docs/quiz/quiz.md '문항 작성자 기록')
  - admin:<아이디> 관리자, template:<이름> 파이프라인 자동 생성, 그 밖의 값은 AI 모델 ID
- 검수 결과(review_result): 통과(pass) / 수정 필요(revise) / 폐기(discard). 검수 메모(review_note)는 1칸 (덮어씀)
  - 출제 여부(reviewed)는 통과일 때만 TRUE. reviewed_by(관리자 아이디), reviewed_at(지금)을 함께 기록, 감사 기록
  - 통과가 아니어도 reviewed_at을 남김: 원본 재적재는 내용이 같고 reviewed_at이 있으면 DB 값을 유지하므로,
    비워 두면 재적재가 원본 값(검수 완료)으로 되돌림
  - 내용이 바뀐 문항을 재적재하면 출제 여부는 원본 값, 검수 결과는 NULL(다시 검수), 메모는 유지
  - 검수 결과가 NULL인 행: 원본 파일에서 검수 완료로 적재했으면 '통과(원본)', 아니면 '미검수'로 봄 (review_of)
- AI 검수 결과: 단어 문항 원본의 review_notes(출제 의도·변별력·풀이 소감·작성 모델). 적재 시 evidence 안에 들어감
  - 상세 화면에서 정답 근거와 나눠 따로 표시 (split_review_notes)
- 미리보기 자료: 백엔드가 회원에게 보내는 응답과 같은 모양 + 정답·해설 (미리보기 화면이 직접 채점)
  - 단어 문항: backend/app/lessons.py Question / AnswerOut
  - 자료 세트: backend/app/challenge.py ChallengeSet / SetQuestion
  - 실데이터: backend/app/challenge.py data_question, chart_of
'''
from datetime import date

from admin_core.db import audit

KINDS = {'word': '단어 문항', 'set': '자료 세트 문항', 'data': '실데이터 문항'}
STATES = {'waiting': '출제 안 함', 'reviewed': '출제 중', 'paused': '출제 중지'}
RESULTS = {'pass': '통과', 'revise': '수정 필요', 'discard': '폐기'}
REVIEWS = {'none': '미검수', 'source': '통과(원본)', **RESULTS}  # 화면 표시·필터용 검수 결과 (review_of)
GENERATOR_KINDS = {'ai': 'AI 작성', 'admin': '관리자 작성', 'template': '자동 생성'}
REVIEW_TABLES = {'question': ('learn_questions', 'question_id'), 'set': ('learn_challenge_sets', 'set_id')}
# review_notes 항목 이름 (키는 pipeline/process/word_questions.py REVIEW_NOTE_KEYS와 같음), 화면 표시 순서
REVIEW_NOTE_LABELS = {'intent': '출제 의도', 'discrimination': '변별력', 'solver_view': '풀이 소감', 'model': '작성 모델'}
PRICE_SOURCE = 'krx'
# backend/app/challenge.py REALDATA_TYPES와 같은 이름
# shortcut: 백엔드 상수를 옮겨 적음(같은지 tests/test_admin_questions.py가 확인), 유형이 자주 바뀌면 shared/로 옮길 것
TYPE_NAMES = {'vol_pick': '변동폭 큰 종목', 'mdd_range': '최대낙폭 구간', 'mcap_order': '시가총액 순서',
              'limit_event': '상한가·하한가', 'jump_cause': '원인 공시', 'risk_type': '공시 위험 유형',
              'profit_turn': '영업이익 흐름', 'rights_method': '유상증자 방식', 'rights_dilution': '신주 발행 규모',
              'reduction_type': '감자 방식', 'split_type': '회사분할 방식', 'adjust_event': '주가 조정 사건'}

KIND_SQL = {'word': "q.purpose = 'word'",
            'set': "q.purpose = 'challenge' AND q.set_id IS NOT NULL",
            'data': "q.purpose = 'challenge' AND q.set_id IS NULL"}
STATE_SQL = {'paused': 'q.paused', 'reviewed': 'q.reviewed AND NOT q.paused', 'waiting': 'NOT q.reviewed AND NOT q.paused'}
REVIEW_SQL = {'none': 'q.review_result IS NULL AND NOT q.reviewed',
              'source': 'q.review_result IS NULL AND q.reviewed',
              **{k: f"q.review_result = '{k}'" for k in RESULTS}}
GENERATOR_SQL = {'admin': "q.generator LIKE 'admin:%%'", 'template': "q.generator LIKE 'template:%%'",
                 'ai': "q.generator NOT LIKE 'admin:%%' AND q.generator NOT LIKE 'template:%%'"}


def kind_of(q):
    if q['purpose'] == 'word':
        return 'word'
    return 'set' if q['set_id'] is not None else 'data'


def review_of(row):
    '''검수 결과 (REVIEWS의 키). 관리자 웹 결과가 없으면 원본 파일의 출제 여부로 판단'''
    if row['review_result']:
        return row['review_result']
    return 'source' if row['reviewed'] else 'none'


def generator_kind(generator):
    if generator.startswith('admin:'):
        return 'admin'
    return 'template' if generator.startswith('template:') else 'ai'


def split_review_notes(evidence):
    '''evidence → (AI 검수 결과 review_notes 또는 None, review_notes를 뺀 나머지 evidence)

    - review_notes가 객체(dict)가 아니면 AI 검수 결과로 보지 않고 evidence에 그대로 둠
    - 원본 evidence는 바꾸지 않음 (새 dict 반환)
    '''
    evidence = evidence or {}
    notes = evidence.get('review_notes')
    if not isinstance(notes, dict):
        return None, dict(evidence)
    return notes, {k: v for k, v in evidence.items() if k != 'review_notes'}


def where_of(kind=None, chapter=None, generator_kind=None, generator=None, state=None, review=None, text=None):
    '''필터 → (WHERE 절, 매개변수). 값은 모두 매개변수로 넘김'''
    conds, params = ['TRUE'], []
    if kind:
        conds.append(KIND_SQL[kind])
    if chapter:
        conds.append('q.chapter_no = %s')
        params.append(chapter)
    if generator_kind:
        conds.append(GENERATOR_SQL[generator_kind])
    if generator:
        conds.append('q.generator = %s')
        params.append(generator)
    if state:
        conds.append(STATE_SQL[state])
    if review:
        conds.append(REVIEW_SQL[review])
    if text:
        conds.append('(q.prompt ILIKE %s OR q.term ILIKE %s OR q.question_key ILIKE %s OR q.explanation ILIKE %s '
                     "OR q.materials::text ILIKE %s OR q.choices::text ILIKE %s OR s.title ILIKE %s)")
        like = '%' + text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        params += [like] * 7
    return ' AND '.join(conds), params


def list_questions(conn, limit=1000, **filters):
    '''필터에 맞는 문항 (챕터, 종류, 세트·단어, 문항 키 순). total은 limit 전 전체 수'''
    where, params = where_of(**filters)
    return conn.execute(
        f'''SELECT q.question_id, q.question_key, q.purpose, q.chapter_no, q.term, q.qtype, q.level, q.stage,
                   q.set_id, q.set_seq, s.set_key, s.title AS set_title, s.reviewed AS set_reviewed,
                   q.prompt, q.generator, q.reviewed, q.reviewed_by, q.reviewed_at, q.review_result, q.review_note,
                   q.paused, q.created_at,
                   (SELECT count(*) FROM question_reports r WHERE r.question_id = q.question_id) AS reports,
                   count(*) OVER () AS total
            FROM learn_questions q LEFT JOIN learn_challenge_sets s ON s.set_id = q.set_id
            WHERE {where}
            ORDER BY q.chapter_no, q.purpose DESC, s.set_key NULLS LAST, q.set_seq, q.term, q.question_key, q.question_id
            LIMIT %s''', [*params, limit]).fetchall()


def summary(conn):
    '''종류 × 검수 결과(REVIEWS의 키)별 문항 수 {(kind, review): n}'''
    rows = conn.execute(
        '''SELECT CASE WHEN purpose = 'word' THEN 'word' WHEN set_id IS NOT NULL THEN 'set' ELSE 'data' END AS kind,
                  COALESCE(review_result, CASE WHEN reviewed THEN 'source' ELSE 'none' END) AS review, count(*) AS n
           FROM learn_questions GROUP BY 1, 2''').fetchall()
    return {(r['kind'], r['review']): r['n'] for r in rows}


def generators(conn):
    return [r['generator'] for r in conn.execute('SELECT DISTINCT generator FROM learn_questions ORDER BY 1').fetchall()]


def get_question(conn, question_id):
    return conn.execute('SELECT * FROM learn_questions WHERE question_id = %s', (question_id,)).fetchone()


def get_set(conn, set_id):
    return conn.execute('SELECT * FROM learn_challenge_sets WHERE set_id = %s', (set_id,)).fetchone()


def set_review(conn, admin, target, ids, result, note=None, update_note=False):
    '''문항(target = question) 또는 자료 세트(set)의 검수 결과 기록. 바뀐 ID 목록

    - result: RESULTS의 키. reviewed = (result == 'pass')
    - update_note: True면 메모도 note로 바꿈 (빈 값은 NULL). False면 메모는 그대로 (여러 문항 한 번에 기록)
    - 결과와 메모가 이미 같은 대상은 건너뜀. 바뀐 대상마다 감사 기록 1행 (action = <target>_review, detail에 결과·메모)
    '''
    if result not in RESULTS:
        raise ValueError(result)
    table, key = REVIEW_TABLES[target]
    note = (note or '').strip() or None
    changed = [r[key] for r in conn.execute(
        f'''UPDATE {table} SET reviewed = %(pass)s, review_result = %(result)s,
                   review_note = CASE WHEN %(update_note)s THEN %(note)s ELSE review_note END,
                   reviewed_by = %(by)s, reviewed_at = now()
            WHERE {key} = ANY(%(ids)s)
              AND (review_result IS DISTINCT FROM %(result)s OR (%(update_note)s AND review_note IS DISTINCT FROM %(note)s))
            RETURNING {key}''',
        {'pass': result == 'pass', 'result': result, 'update_note': update_note, 'note': note,
         'by': admin['username'], 'ids': list(ids)}).fetchall()]
    detail = {'result': result, **({'note': note} if update_note else {})}
    for target_id in changed:
        audit(conn, admin, f'{target}_review', target, target_id, detail)
    conn.commit()
    return sorted(changed)


# ---------------------------------------------------------------------------
# 미리보기 자료
# ---------------------------------------------------------------------------

def prereq_of(conn, terms):
    '''선수 용어 → [{term, category}]. 같은 용어가 여러 분류에 있으면 가나다순 첫 분류 (백엔드 prereq_of와 같음)'''
    if not terms:
        return []
    rows = conn.execute('SELECT term, min(category) AS category FROM glossary WHERE term = ANY(%s) GROUP BY term',
                        (list(terms),)).fetchall()
    categories = {r['term']: r['category'] for r in rows}
    return [{'term': t, 'category': categories.get(t)} for t in terms]


OHLC = ('open', 'high', 'low', 'close')


def chart_of(conn, materials):
    '''실데이터 문항 차트 (백엔드 chart_of와 같은 계산)

    - 1종목은 시가·고가·저가·종가(원, 캔들), 여러 종목은 첫날을 0%로 둔 누적 수익률(%). 시세 없는 날은 None
    '''
    m = materials or {}
    codes = m.get('stocks') or ([m['stock']] if m.get('stock') else [])
    if not m.get('chart') or not codes:
        return None
    base = date.fromisoformat(m['base_date']) if m.get('base_date') else date.max
    dates = sorted(r['trade_date'] for r in conn.execute(
        '''SELECT DISTINCT trade_date FROM raw_prices WHERE source = %s AND stock_code = ANY(%s) AND trade_date <= %s
           ORDER BY trade_date DESC LIMIT %s''', (PRICE_SOURCE, codes, base, int(m.get('period_days') or 120))).fetchall())
    if not dates:
        return None
    rows = conn.execute(
        'SELECT stock_code, trade_date, open, high, low, close FROM raw_prices '
        'WHERE source = %s AND stock_code = ANY(%s) AND trade_date = ANY(%s)', (PRICE_SOURCE, codes, dates)).fetchall()
    ohlc = {(r['stock_code'], r['trade_date']): {k: None if r[k] is None else float(r[k]) for k in OHLC} for r in rows}
    close = {k: v['close'] for k, v in ohlc.items()}
    single = len(codes) == 1

    def value(code, d):
        v, first = close.get((code, d)), close.get((code, dates[0]))
        if v is None:
            return v
        return round((v / first - 1) * 100, 2) if first else None

    def point(d):
        if single:
            return {'date': d.isoformat(), **ohlc.get((codes[0], d), dict.fromkeys(OHLC))}
        return {'date': d.isoformat(), **{c: value(c, d) for c in codes}}

    names = {r['stock_code']: r['stock_name'] for r in conn.execute(
        '''SELECT stock_code, stock_name FROM stock_sectors
           WHERE base_date = (SELECT max(base_date) FROM stock_sectors) AND stock_code = ANY(%s)''', (codes,)).fetchall()}
    return {'unit': 'won' if single else 'pct',
            'series': [{'code': c, 'name': names.get(c)} for c in codes],
            'points': [point(d) for d in dates],
            'mark_date': m.get('mark_date')}


def preview_of(conn, q):
    '''미리보기 화면에 넘길 자료 {kind, question, answer, set?}. 날짜는 문자열로 바꿈 (JSON 직렬화)'''
    kind = kind_of(q)
    # 채점 응답에서 정답과 함께 받는 값: 단어 문항은 출처 링크(AnswerOut), 도전은 정답 근거(ChallengeAnswerOut)
    extra = {'source_url': q['source_url']} if kind == 'word' else {'evidence': q['evidence']}
    out = {'kind': kind, 'answer': {'answer': q['answer'], 'explanation': q['explanation'], **extra}}
    if kind == 'word':
        out['question'] = {'question_id': q['question_id'], 'term': q['term'], 'level': q['level'], 'qtype': q['qtype'],
                           'prompt': q['prompt'], 'materials': q['materials'], 'choices': q['choices'], 'retry': False}
        return out
    prereq = prereq_of(conn, q['prereq_terms'] or [])
    if kind == 'set':
        s = get_set(conn, q['set_id'])
        out['set'] = {'set_id': s['set_id'], 'chapter_no': s['chapter_no'], 'title': s['title'], 'passage': s['passage'],
                      'passage_format': s['passage_format'],
                      'source': {'type': s['source_type'], 'title': s['source_title'], 'publisher': s['publisher'],
                                 'published_at': s['published_at'] and s['published_at'].isoformat(), 'url': s['source_url']}}
        out['question'] = {'question_id': q['question_id'], 'seq': q['set_seq'], 'stage': q['stage'], 'prompt': q['prompt'],
                           'choices': q['choices'] or [], 'prereq': prereq}
        return out
    out['question'] = {'question_id': q['question_id'], 'chapter_no': q['chapter_no'], 'qtype': q['qtype'],
                       'type_name': TYPE_NAMES.get(q['qtype'], q['qtype']), 'stage': q['stage'], 'prompt': q['prompt'],
                       'choices': q['choices'] or [], 'prereq': prereq, 'table': (q['materials'] or {}).get('table'),
                       'chart': chart_of(conn, q['materials'])}
    return out


def glossary_items(conn):
    '''용어 풀이 툴팁용 사전 (백엔드 GET /api/glossary와 같은 열·순서)'''
    return conn.execute('SELECT term, category, subcategory, english, explanation FROM glossary ORDER BY term, category').fetchall()
