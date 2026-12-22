'''단어 문항(하수·중수) 원본 파일 자동 검사와 DB 적재

- 원본: `shared/word_questions/*.jsonl` (챕터별 1파일, 1줄 = 문항 1개). 형식은 docs/quiz/quiz_prod_plan.md 4장
- 문항 양식 (docs/quiz/quiz.md)
  - 하수: 질문문 없이 지문만 제시. 뜻 맞추기(meaning)는 물을 단어에 밑줄(`underline`), 빈 칸 채우기(blank)는 빈칸 `(   )`
  - 중수: 질문문(`prompt`) + 지문
- 검사(check): 형식, 작성자 표기, 질문문·밑줄, 용어 연결, 수준 일치, 정답 노출, 선택지, 출처, 문체, 용어당 개수
  - 오늘의 문제(F-57, `pipeline/llm/news_brief.py`)도 문항 1개 검사(`check_one`)를 `purpose='news'`로 같이 사용
    - 다른 점: 문항 키 `N<카드 날짜 YYYYMMDD>-<카드 ID>-<번호>`, 출처는 오늘의 뉴스 카드(`source.type = 'news_brief'`)라 출처 검사 제외
  - 비율 문항(선택지가 모두 % 값): 10% 단위, -100~100% 범위, 오답은 정답 ±20% 범위 밖, + 값 2개와 - 값 2개(0% 없음)
    - 예외(SMALL_RATIO_TERMS, 예: 배당수익률·금리): 1% 단위, 1~10% 범위, 오답은 정답 ±1% 범위 밖
    - 예외(NEGATIVE_RATIO_TERMS, 예: 최대낙폭): 10% 단위, -90~-10% 범위(모두 - 값), 오답은 정답 ±20% 범위 밖
    (docs/quiz/quiz.md '비율 용어 중수 문항')
  - 가격 문항(선택지가 모두 'N원' 값): 지문 자료의 가격 지표 값이 선택지이므로 정답 노출 검사 제외 (docs/quiz/quiz.md '가격 용어 중수 문항')
  - 오류(errors)가 하나라도 있으면 적재하지 않음. 경고(warnings)는 적재하고 auto_check에 기록
- 적재(load): `learn_questions`에 question_key 기준 upsert (재적재해도 question_id 유지)
  - 검수 상태: 내용이 바뀌지 않았고 DB에 검수 기록(reviewed_at)이 있으면 DB 값 유지
    (관리자 웹의 출제 중지·재개를 원본 재적재가 되돌리지 않게 함). 내용이 바뀌었거나 처음 적재하면 원본 값 사용
    - 검수 참고 메모(review_notes: 출제 의도·변별력·풀이 소감·작성 모델)는 내용 비교에서 제외 (출제 상태에 영향 없음)
    - 관리자 웹 검수 결과(review_result)는 내용이 바뀌면 비우고(다시 검수), 검수 메모(review_note)는 그대로 둠
  - 원본에서 빠진 문항은 지우지 않고 paused = TRUE(출제 중지), reviewed = FALSE, 검수 결과(review_result)는 NULL
    (사용자 풀이 기록 보존). 단어 테스트는 reviewed와 관계없이 출제하므로 paused로 제외
    - 원본에 다시 넣어도 paused는 그대로이므로 관리자 웹에서 출제 재개
  - 실제 자료 용례 문항은 `source.example_id`로 용례 후보(`learn_term_examples`)와 연결
    - 적재 전 검사: 후보가 있고, 용어·출처가 같고, 탈락 후보가 아니고, 다른 문항이 쓰지 않은 후보여야 함
    - 적재 시 연결한 후보를 used(question_key 기록)로, 문항이 다른 용례로 바뀌어 빠진 이전 후보는 candidate로 되돌림
- 실행: 저장소 루트에서
  - 검사만: `.venv/Scripts/python pipeline/process/word_questions.py check`
  - 검사 후 적재: `.venv/Scripts/python pipeline/process/word_questions.py load`
'''
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

QUESTION_DIR = ROOT / 'shared' / 'word_questions'
GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
RULE_VERSION = 'word-check-1'
CATEGORY_BY_CHAPTER = {1: '주식·시장', 2: '금융·경제', 3: '기업·공시'}
LEVEL_RULES = {'하수': ('인식', {'meaning', 'blank'}), '중수': ('이해', {'result'})}
LEVEL_ORDER = {'하수': 1, '중수': 2, '고수': 3}
SOURCE_TYPES = {'news', 'disclosure', 'press', 'example'}
BLANK = '(   )'
MIN_PER_LEVEL = 3          # 용어당 하수 문항 수, 최고 수준이 중수 이상인 용어의 중수 문항 수
LONG_ANSWER_RATIO = 1.5    # 정답 길이가 오답 평균 길이의 이 배수를 넘으면 경고
KEY_PATTERN = re.compile(r'^W(\d)-(.+)-(\d+)$')
NEWS_KEY_PATTERN = re.compile(r'^N(\d{8})-(\d+)-(\d+)$')  # 오늘의 문제 키 (카드 날짜, 카드 ID, 번호)
PERCENT = re.compile(r'^([+-]?\d+)%$')  # 비율 문항 선택지 (예: +30%, -20%, 0%)
SMALL_RATIO_TERMS = {'배당수익률', '금리'}  # 음수가 없고 값이 작은 비율 용어 (선택지 예외)
NEGATIVE_RATIO_TERMS = {'최대낙폭'}  # 값이 항상 - 인 비율 용어 (선택지 예외)
PRICE = re.compile(r'^\d{1,3}(,\d{3})*원$')  # 가격 문항 선택지 (예: 12,000원)
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿️]')
EXPLAIN_REF = re.compile(r'^(\d)번')
REQUIRED = ['question_key', 'chapter', 'category', 'subcategory', 'term', 'level', 'stage', 'qtype',
            'sentence', 'source', 'choices', 'answer', 'explanation', 'choice_notes', 'generator', 'reviewed']
# 작성자(generator) 표기 (docs/quiz/quiz.md '문항 작성자 기록'): 내부 관리용, 문항 화면·출제 API에는 내보내지 않음
#   AI: 모델 ID (예: claude-opus-5-5) / 관리자: admin:<관리자 아이디> / 파이프라인 자동 생성: template:<템플릿 이름>
GENERATOR_PATTERN = re.compile(r'^(?:admin:[a-z0-9_]{3,30}|template:[a-z0-9_\-]{1,40}|[a-z][a-z0-9.]*(?:-[a-z0-9.]+)+)$')
GENERATOR_MAX = 50          # DB 칼럼 길이 VARCHAR(50)
REVIEW_NOTE_KEYS = {'intent', 'discrimination', 'solver_view', 'model'}  # 선택 필드 review_notes (검수 참고용)


def generator_error(value):
    '''작성자 표기가 규칙에 맞지 않으면 오류 문구, 맞으면 None'''
    if isinstance(value, str) and len(value) <= GENERATOR_MAX and GENERATOR_PATTERN.match(value):
        return None
    return '작성자(generator)는 AI 모델 ID(예: claude-opus-5-5), admin:<관리자 아이디>, template:<템플릿 이름> 중 하나'


def underline_span(q):
    '''뜻 맞추기 문항의 밑줄 위치 (start, end). 밑줄 대상이 지문에 여러 번 나오면 underline_occurrence(1부터)번째'''
    text, sentence = q['underline'], q['sentence']
    occurrence = q.get('underline_occurrence', 1)
    start = -1
    for _ in range(occurrence):
        start = sentence.find(text, start + 1)
        if start < 0:
            return None
    return start, start + len(text)


def read_questions(directory=QUESTION_DIR):
    '''원본 파일 전체를 (파일 이름, 줄 번호, 문항) 목록으로 읽기. JSON 오류는 바로 예외'''
    items = []
    for path in sorted(directory.glob('*.jsonl')):
        for line_no, line in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
            if line.strip():
                try:
                    items.append((path.name, line_no, json.loads(line)))
                except json.JSONDecodeError as e:
                    raise ValueError(f'{path.name} {line_no}행: JSON 오류 ({e})') from e
    return items


def read_glossary(path=GLOSSARY_PATH):
    '''(용어, 분류) → {'subcategory', 'max_level', 'quiz_target'}. `출제 대상` 칼럼이 없으면 출제 대상(True)'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        return {(r['용어'].strip(), r['분류'].strip()): {'subcategory': (r['하위 분류'] or '').strip(),
                                                         'max_level': (r.get('최고 수준') or '').strip() or None,
                                                         'quiz_target': (r.get('출제 대상') or 'T').strip() != 'F'}
                for r in csv.DictReader(f)}


def check_one(q, glossary, purpose='word'):
    '''문항 1개 검사 → (errors, warnings). purpose='news'는 오늘의 문제 (문항 키 형식, 출처 검사만 다름)'''
    errors, warnings = [], []
    missing = [k for k in REQUIRED if k not in q]
    if missing:
        return [f'필수 필드 없음: {missing}'], warnings

    # 형식
    if purpose == 'news':
        if not NEWS_KEY_PATTERN.match(q['question_key']):
            errors.append('question_key 형식은 N<카드 날짜 YYYYMMDD>-<카드 ID>-<번호>')
    else:
        m = KEY_PATTERN.match(q['question_key'])
        if not m:
            errors.append('question_key 형식은 W<챕터>-<용어>-<번호>')
        elif int(m.group(1)) != q['chapter'] or m.group(2) != q['term']:
            errors.append('question_key의 챕터·용어가 문항 값과 다름')
    if CATEGORY_BY_CHAPTER.get(q['chapter']) != q['category']:
        errors.append(f'{q["chapter"]}장의 분류는 {CATEGORY_BY_CHAPTER.get(q["chapter"])}')
    if generator_error(q['generator']):
        errors.append(generator_error(q['generator']))
    choices, answer = q['choices'], q['answer']
    if not (isinstance(choices, list) and len(choices) == 4 and all(isinstance(c, str) and c.strip() for c in choices)):
        return errors + ['선택지는 빈 칸 없는 문자열 4개'], warnings
    if not (isinstance(answer, int) and 1 <= answer <= 4):
        return errors + ['정답은 1~4 정수'], warnings
    if len(set(choices)) != 4:
        errors.append('중복 선택지')
    values = [PERCENT.match(c) for c in choices]
    if all(values) and q['term'] in SMALL_RATIO_TERMS:
        values = [int(v.group(1)) for v in values]
        if any(not 1 <= v <= 10 for v in values):
            errors.append('비율 선택지는 1~10% 범위의 1% 단위 (선택지 예외 용어)')
        if any(i != answer and abs(v - values[answer - 1]) <= 1 for i, v in enumerate(values, start=1)):
            errors.append('비율 오답은 정답 ±1% 범위 밖의 값 (선택지 예외 용어)')
    elif all(values) and q['term'] in NEGATIVE_RATIO_TERMS:
        values = [int(v.group(1)) for v in values]
        if any(v % 10 or not -90 <= v <= -10 for v in values):
            errors.append('비율 선택지는 -90~-10% 범위의 10% 단위 (선택지 예외 용어)')
        if any(i != answer and abs(v - values[answer - 1]) <= 20 for i, v in enumerate(values, start=1)):
            errors.append('비율 오답은 정답 ±20% 범위 밖의 값')
    elif all(values):
        values = [int(v.group(1)) for v in values]
        if any(v % 10 or not -100 <= v <= 100 for v in values):
            errors.append('비율 선택지는 -100~100% 범위의 10% 단위')
        if any(i != answer and abs(v - values[answer - 1]) <= 20 for i, v in enumerate(values, start=1)):
            errors.append('비율 오답은 정답 ±20% 범위 밖의 값')
        if sum(v > 0 for v in values) != 2 or sum(v < 0 for v in values) != 2:
            errors.append('비율 선택지는 + 값 2개와 - 값 2개 (0% 없음)')

    notes = q.get('review_notes')
    if notes is not None and not (isinstance(notes, dict) and set(notes) == REVIEW_NOTE_KEYS
                                  and all(isinstance(v, str) and v.strip() for v in notes.values())):
        errors.append(f'review_notes는 {sorted(REVIEW_NOTE_KEYS)}에 빈 값 없는 문자열')

    # 질문문: 하수는 질문문 없이 지문만 제시 (뜻 맞추기는 밑줄, 빈 칸 채우기는 빈칸), 중수는 질문문 필수
    if q['level'] == '하수':
        if 'prompt' in q:
            errors.append('하수 문항은 질문문(prompt) 없이 지문만 제시')
    elif not (isinstance(q.get('prompt'), str) and q['prompt'].rstrip().endswith('?')):
        errors.append('중수 문항의 질문문은 물음표로 끝나야 함')
    if q['qtype'] == 'meaning':
        if not q.get('underline'):
            errors.append('뜻 맞추기 문항은 밑줄 대상(underline) 필수')
        else:
            count = q['sentence'].count(q['underline'])
            if q['term'] not in q['underline']:
                errors.append('밑줄 대상에 연결 용어가 없음')
            if count == 0 or underline_span(q) is None:
                errors.append('밑줄 대상이 지문에 없음')
            elif count > 1 and 'underline_occurrence' not in q:
                errors.append(f'밑줄 대상이 지문에 {count}번 나옴. underline_occurrence(1부터)로 위치 지정')
    elif 'underline' in q:
        errors.append('밑줄은 뜻 맞추기 문항만')

    # 용어 연결
    word = glossary.get((q['term'], q['category']))
    if word is None:
        errors.append(f'용어 사전에 없는 (용어, 분류): ({q["term"]}, {q["category"]})')
    elif not word.get('quiz_target', True):
        errors.append('출제 대상(glossary_terms.csv 출제 대상 T)이 아닌 용어')
    elif word['subcategory'] != q['subcategory']:
        errors.append(f'하위 분류가 용어 사전({word["subcategory"]})과 다름')

    # 수준 일치
    rule = LEVEL_RULES.get(q['level'])
    if rule is None:
        errors.append('단어 문항의 수준은 하수 / 중수')
    else:
        stage, qtypes = rule
        if q['stage'] != stage:
            errors.append(f'{q["level"]} 문항의 단계는 {stage}')
        if q['qtype'] not in qtypes:
            errors.append(f'{q["level"]} 문항의 유형은 {sorted(qtypes)}')
        if q['level'] == '중수' and word and LEVEL_ORDER.get(word['max_level'] or '', 0) < 2:
            errors.append('최고 수준이 중수 이상인 용어만 중수 문항 작성 가능 (glossary_terms.csv 최고 수준 확인)')

    # 정답 노출
    sentence, correct = q['sentence'], choices[answer - 1]
    if q['qtype'] == 'blank':
        if sentence.count(BLANK) != 1:
            errors.append(f'빈 칸 문항의 지문에는 빈 칸 {BLANK}이 1개')
        if correct != q['term']:
            errors.append('빈 칸 문항의 정답은 연결 용어')
        if q['term'] in sentence:
            errors.append('빈 칸 문항의 지문에 정답 용어가 남아 있음')
    else:
        if BLANK in sentence:
            errors.append('빈 칸이 있는 지문은 blank 유형만')
        if correct in sentence and not all(PRICE.match(c) for c in choices):
            errors.append('정답 선택지가 지문에 그대로 있음')
        if q['qtype'] == 'meaning' and q['term'] not in sentence:
            errors.append('뜻 맞추기 지문에 용어가 없음')

    # 선택지 길이
    wrong_lengths = [len(c) for i, c in enumerate(choices, start=1) if i != answer]
    if len(correct) > LONG_ANSWER_RATIO * (sum(wrong_lengths) / 3):
        warnings.append('정답 선택지가 오답보다 눈에 띄게 김')

    # 출처 (오늘의 문제는 지문이 카드 문장으로 만든 예문이라 카드 번호만 확인)
    src = q['source'] if isinstance(q['source'], dict) else {}
    if purpose == 'news':
        if src.get('type') != 'news_brief' or not src.get('key'):
            errors.append("오늘의 문제 출처는 {'type': 'news_brief', 'key': 'brief:<카드 ID>'}")
    elif src.get('type') not in SOURCE_TYPES:
        errors.append(f'출처 종류는 {sorted(SOURCE_TYPES)}')
    elif src['type'] == 'example':
        if src.get('url'):
            errors.append('예문은 출처 링크가 없어야 함')
    else:
        for k in ('url', 'key', 'published_at', 'title'):
            if not src.get(k):
                errors.append(f'실제 자료 용례의 출처 {k} 없음')
        if src['type'] == 'press' and str(src.get('key', '')).startswith('krx:'):
            errors.append('한국거래소 보도자료는 원문 재게시 금지로 용례 사용 불가')
        example_id = src.get('example_id')
        if not (isinstance(example_id, int) and not isinstance(example_id, bool) and example_id > 0):
            errors.append('실제 자료 용례는 용례 후보 번호(source.example_id) 필수')

    # 해설·선택지 해설
    wrong_numbers = {str(i) for i in range(1, 5) if i != answer}
    if set(q['choice_notes']) != wrong_numbers:
        errors.append(f'choice_notes는 오답 번호 {sorted(wrong_numbers)}에만 작성')
    lines = [line.strip() for line in q['explanation'].splitlines() if line.strip()]
    refs = set()
    for line in lines:
        ref = EXPLAIN_REF.match(line)
        if ref:
            refs.add(ref.group(1))
            if ref.group(1) == str(answer):
                errors.append('해설의 오답 설명이 정답 번호를 가리킴')
        refs.update(re.findall(r'(?<=[ ,])(\d)번', line))  # 한 줄에 '1번 예금과 2번 보험'처럼 여럿 언급
    if not wrong_numbers <= refs:
        warnings.append(f'해설에 설명 없는 오답 번호: {sorted(wrong_numbers - refs)}')

    # 문체 (docs 작성 규칙: '~다' 종결 금지, 이모지 금지)
    for field in ('explanation', 'prompt'):
        for line in str(q.get(field) or '').splitlines():
            if re.search(r'다\.?$', line.strip()):
                errors.append(f'{field}의 문장이 "~다"로 끝남')
                break
    texts = [q.get('prompt') or '', q['explanation'], *choices, *(n.get('note', '') for n in q['choice_notes'].values())]
    if any(EMOJI.search(t) for t in texts):
        errors.append('이모지 사용')
    return errors, warnings


def check_all(items, glossary):
    '''문항별 검사 + 파일 전체 검사 → {question_key: {'errors', 'warnings'}}, 전체 오류 목록'''
    results, global_errors = {}, []
    keys = Counter(q.get('question_key') for _, _, q in items)
    for name, line_no, q in items:
        errors, warnings = check_one(q, glossary)
        if keys[q.get('question_key')] > 1:
            errors.append('question_key 중복')
        results[q.get('question_key') or f'{name}:{line_no}'] = {'errors': errors, 'warnings': warnings,
                                                                'where': f'{name} {line_no}행'}

    # 용어당 개수
    by_term = defaultdict(list)
    for _, _, q in items:
        if 'term' in q and 'level' in q:
            by_term[(q['term'], q['category'])].append(q)
    for (term, category), qs in by_term.items():
        count = Counter(q['level'] for q in qs)
        max_level = (glossary.get((term, category)) or {}).get('max_level')
        if count['하수'] < MIN_PER_LEVEL:
            global_errors.append(f'({term}, {category}) 하수 문항 {count["하수"]}개 (최소 {MIN_PER_LEVEL})')
        if LEVEL_ORDER.get(max_level or '', 0) >= 2 and count['중수'] < MIN_PER_LEVEL:
            global_errors.append(f'({term}, {category}) 최고 수준 {max_level}인데 중수 문항 {count["중수"]}개 (최소 {MIN_PER_LEVEL})')
    return results, global_errors


def report(results, global_errors):
    total_errors = sum(len(r['errors']) for r in results.values()) + len(global_errors)
    for key, r in results.items():
        for e in r['errors']:
            print(f'[오류] {key} ({r["where"]}): {e}')
        for w in r['warnings']:
            print(f'[경고] {key} ({r["where"]}): {w}')
    for e in global_errors:
        print(f'[오류] {e}')
    passed = sum(1 for r in results.values() if not r['errors'])
    print(f'문항 {len(results)}개: 통과 {passed}개, 오류 {total_errors}건, 경고 {sum(len(r["warnings"]) for r in results.values())}건')
    return total_errors


def row_of(q, auto_check):
    '''원본 문항 → learn_questions 칼럼 값

    - prompt: 중수는 질문문. 하수는 질문문이 없으므로 지문(빈 칸 문항은 빈칸 포함)을 그대로 저장
      (화면은 하수 문항에서 prompt를 따로 표시하지 않음. 관리자 웹 문항 원문·RAG 청크에 지문이 들어가게 함)
    - materials.underline: 뜻 맞추기 문항의 밑줄 위치 {text, start, end} (지문 문자 위치, end는 미포함)
    '''
    src = q['source']
    materials = {'sentence': q['sentence'], 'source_type': src['type'], 'source_key': src.get('key'),
                 'source_title': src.get('title'), 'publisher': src.get('publisher'), 'published_at': src.get('published_at'),
                 'example_id': src.get('example_id')}
    if q['qtype'] == 'meaning':
        start, end = underline_span(q)
        materials['underline'] = {'text': q['underline'], 'start': start, 'end': end}
    return {
        'question_key': q['question_key'], 'chapter_no': q['chapter'], 'term': q['term'], 'term_category': q['category'],
        'subcategory': q['subcategory'], 'level': q['level'], 'stage': q['stage'], 'source_url': src.get('url'),
        'qtype': q['qtype'], 'prompt': q['prompt'] if q['level'] == '중수' else q['sentence'],
        'materials': json.dumps(materials, ensure_ascii=False),
        'choices': json.dumps(q['choices'], ensure_ascii=False), 'answer': str(q['answer']),
        'explanation': q['explanation'], 'evidence': json.dumps({'choice_notes': q['choice_notes'], **({'review_notes': q['review_notes']}
                                                                   if q.get('review_notes') else {})},
                               ensure_ascii=False),
        'generator': q['generator'], 'rule_version': RULE_VERSION, 'auto_check': json.dumps(auto_check, ensure_ascii=False),
        'reviewed': bool(q['reviewed']), 'reviewed_by': q.get('reviewed_by'), 'reviewed_at': q.get('reviewed_at'),
    }


CONTENT = ['chapter_no', 'term', 'term_category', 'subcategory', 'level', 'stage', 'source_url', 'qtype', 'prompt',
           'materials', 'choices', 'answer', 'explanation', 'evidence']
JSON_COLUMNS = {'materials', 'choices', 'evidence', 'auto_check'}
COLUMNS = ['question_key', *CONTENT, 'generator', 'rule_version', 'auto_check', 'reviewed', 'reviewed_by', 'reviewed_at']


def upsert_sql():
    values = ', '.join(f'%({c})s::jsonb' if c in JSON_COLUMNS else f'%({c})s' for c in COLUMNS)
    # evidence의 review_notes는 검수 참고 메모라 내용 비교에서 제외
    same = ' AND '.join(f"(learn_questions.{c} - 'review_notes') IS NOT DISTINCT FROM (EXCLUDED.{c} - 'review_notes')"
                        if c == 'evidence' else f'learn_questions.{c} IS NOT DISTINCT FROM EXCLUDED.{c}'
                        for c in CONTENT)
    keep = f'({same}) AND learn_questions.reviewed_at IS NOT NULL'
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in [*CONTENT, 'generator', 'rule_version', 'auto_check'])
    reviews = ', '.join(f'{c} = CASE WHEN {keep} THEN learn_questions.{c} ELSE EXCLUDED.{c} END'
                        for c in ['reviewed', 'reviewed_by', 'reviewed_at'])
    reviews += f', review_result = CASE WHEN ({same}) THEN learn_questions.review_result END'  # 내용이 바뀌면 NULL
    return (f"INSERT INTO learn_questions (purpose, {', '.join(COLUMNS)}) VALUES ('word', {values}) "
            f'ON CONFLICT (question_key) DO UPDATE SET {updates}, {reviews}')


def example_links(items):
    '''실제 자료 용례 문항의 {question_key: example_id}'''
    return {q['question_key']: q['source']['example_id'] for _, _, q in items if q['source'].get('example_id')}


def example_problems(items, examples):
    '''용례 후보와 문항 연결 검사 (DB 조회 결과로 판정)

    - examples: {example_id: {'term', 'category', 'source_type', 'source_key', 'status', 'question_key'}}
    - 후보가 없거나, 용어·출처가 문항과 다르거나, 탈락 후보이거나, 다른 문항이 이미 쓴 후보면 오류
    - 같은 후보를 두 문항이 함께 쓰면 오류
    '''
    problems = []
    for key, n in Counter(example_links(items).values()).items():
        if n > 1:
            problems.append(f'용례 후보 {key}를 문항 {n}개가 함께 사용')
    for _, _, q in items:
        src = q['source']
        example_id = src.get('example_id')
        if not example_id:
            continue
        e = examples.get(example_id)
        where = f'{q["question_key"]}: 용례 후보 {example_id}'
        if e is None:
            problems.append(f'{where}가 learn_term_examples에 없음')
            continue
        if (e['term'], e['category']) != (q['term'], q['category']):
            problems.append(f'{where}의 용어가 ({e["term"]}, {e["category"]})로 다름')
        if (e['source_type'], e['source_key']) != (src['type'], src.get('key')):
            problems.append(f'{where}의 출처가 {e["source_type"]}:{e["source_key"]}로 다름')
        if e['status'] == 'rejected':
            problems.append(f'{where}는 탈락 처리된 후보')
        if e['question_key'] not in (None, q['question_key']):
            problems.append(f'{where}는 다른 문항({e["question_key"]})이 사용 중')
    return problems


def read_examples(conn, example_ids):
    keys = ['example_id', 'term', 'category', 'source_type', 'source_key', 'status', 'question_key']
    rows = conn.execute(f'SELECT {", ".join(keys)} FROM learn_term_examples WHERE example_id = ANY(%s)',
                        (list(example_ids),)).fetchall()
    return {r[0]: dict(zip(keys[1:], r[1:])) for r in rows}


def load(conn, items, results):
    '''문항 upsert, 원본에서 빠진 문항 출제 제외, 용례 후보 사용 표시를 한 트랜잭션으로 처리'''
    rows = [row_of(q, {'rule_version': RULE_VERSION, 'warnings': results[q['question_key']]['warnings']})
            for _, _, q in items]
    keys = [r['question_key'] for r in rows]
    chapters = sorted({r['chapter_no'] for r in rows})
    links = example_links(items)
    with conn.cursor() as cur:
        cur.executemany(upsert_sql(), rows)
        cur.execute('''UPDATE learn_questions SET paused = TRUE, reviewed = FALSE, review_result = NULL
                       WHERE purpose = 'word' AND chapter_no = ANY(%s) AND (reviewed OR NOT paused)
                         AND NOT (question_key = ANY(%s))''', (chapters, keys))
        hidden = cur.rowcount
        # 문항이 다른 용례로 바뀌었으면 이전 후보를 다시 후보 상태로
        cur.execute('''UPDATE learn_term_examples SET status = 'candidate', question_key = NULL
                       WHERE question_key = ANY(%s) AND NOT (example_id = ANY(%s))''', (keys, list(links.values())))
        released = cur.rowcount
        cur.execute('''UPDATE learn_term_examples e SET status = 'used', question_key = m.question_key
                       FROM unnest(%s::bigint[], %s::varchar[]) AS m(example_id, question_key)
                       WHERE e.example_id = m.example_id''', (list(links.values()), list(links.keys())))
        used = cur.rowcount
    conn.commit()
    return {'questions': len(rows), 'hidden': hidden, 'examples_used': used, 'examples_released': released}


def run(command, directory=QUESTION_DIR):
    items = read_questions(directory)
    results, global_errors = check_all(items, read_glossary())
    if report(results, global_errors):
        print('오류가 있어 적재하지 않음' if command == 'load' else '오류 있음')
        return 1
    if command == 'load':
        from load_raw import connect, log
        with connect() as conn:
            problems = example_problems(items, read_examples(conn, example_links(items).values()))
            for p in problems:
                print(f'[오류] {p}')
            if problems:
                print('용례 후보 연결 오류가 있어 적재하지 않음')
                return 1
            done = load(conn, items, results)
        log(f'learn_questions 단어 문항 {done["questions"]}개 적재 (원본에서 빠져 출제 제외 {done["hidden"]}개), '
            f'용례 후보 사용 표시 {done["examples_used"]}개, 사용 해제 {done["examples_released"]}개')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='단어 문항 자동 검사와 적재')
    parser.add_argument('command', choices=['check', 'load'])
    sys.exit(run(parser.parse_args().command))
