'''도전 자료 세트(고수) 원본 파일 자동 검사와 DB 적재

- 원본: `shared/challenge_sets/*.jsonl` (챕터별 1파일, 1줄 = 세트 1개, 세트 안 questions 배열). 형식은 docs/quiz/quiz_prod_plan_high.md 6장
- 세트 구성 (docs/quiz/quiz.md '도전' 탭): DB에 탑재된 실제 자료 1건 + 자료 내용을 묻는 문항 3~5개
  - 세트 분류(category, subcategory): 세트가 주로 다루는 하위 분류. 분류는 챕터의 분류와 같아야 함
    (1장 주식·시장, 2장 금융·경제, 3장 기업·공시). 하위 분류별 세트 수 관리에 사용 (계획서 1장)
  - 자료 종류(source.type): disclosure 공시 / press 보도자료. 같은 챕터 파일에 두 종류를 함께 둠
  - 문항 단계: 해석(cause / basis / meaning 패턴), 적용(direction / purpose 패턴)
  - 선택지 4개 글자 수 합계 150자 미만, 정확한 수치를 묻지 않음
- 검사(check): 형식, 작성자 표기, 출처, 자료 분량, 정답 근거, 선택지, 수치, 선수 용어, 분류, 세트 구성, 해설, 문체 (계획서 5장 ④)
  - 오류(errors)가 하나라도 있으면 적재하지 않음. 경고(warnings)는 적재하고 auto_check에 기록
  - prereq_new(사전 미수록 선수 용어)는 오류·경고가 아닌 '사전 추가 후보' 목록으로 따로 출력
  - `--db`: 파일 검사 후 원천 존재·발췌 일치를 DB 원문으로 추가 검사 (load는 항상 수행)
- 적재(load): 한 트랜잭션으로 처리
  - `learn_challenge_sets`는 set_key, `learn_questions`는 question_key 기준 upsert (재적재해도 set_id·question_id 유지)
  - 검수 상태: 내용이 바뀌지 않았고 DB에 검수 기록(reviewed_at)이 있으면 DB 값 유지 (word_questions.py와 같은 규칙)
    - 관리자 웹 검수 결과(review_result)는 내용이 바뀌면 비우고, 검수 메모(review_note)는 그대로 둠
  - 원본에서 빠진 세트·문항은 지우지 않고 reviewed = FALSE, 검수 결과(review_result)는 NULL (원본에 있는 챕터 범위, 풀이 기록 보존)
  - 출제 가능 세트(세트 reviewed, 세트 안 reviewed이고 출제 중지(paused)가 아닌 문항 3개 이상)의 선수 용어를 glossary.max_level '고수'로 갱신하고,
    출제 가능 세트의 선수 용어가 아니게 된 '고수' 용어는 glossary_terms.csv의 최고 수준으로 되돌림 (계획서 5장 ⑥)
- 현황(status): 챕터·하위 분류별 세트 수를 자료 종류(공시 / 보도자료)별로 집계하고 목표(SETS_PER_SUBCATEGORY) 대비 부족분 표시
  - 용어 사전의 모든 하위 분류를 행으로 표시하므로, 보도자료 탑재 전 1장·2장은 0으로 남아 추가 제작 대상이 드러남
- 실행: 저장소 루트에서
  - 검사만: `.venv/Scripts/python pipeline/process/challenge_sets.py check`
  - 하위 분류별 현황: `.venv/Scripts/python pipeline/process/challenge_sets.py status`
  - 검사 + DB 원문 대조: `.venv/Scripts/python pipeline/process/challenge_sets.py check --db`
  - 검사 후 적재: `.venv/Scripts/python pipeline/process/challenge_sets.py load`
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

SET_DIR = ROOT / 'shared' / 'challenge_sets'
GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
RULE_VERSION = 'challenge-check-1'
CATEGORIES = {'주식·시장', '금융·경제', '기업·공시'}
CHAPTER_CATEGORY = {1: '주식·시장', 2: '금융·경제', 3: '기업·공시'}
SETS_PER_SUBCATEGORY = 5              # 하위 분류별 목표 세트 수
SOURCE_LABELS = {'disclosure': '공시', 'press': '보도자료'}
STAGE_BY_PATTERN = {'cause': '해석', 'basis': '해석', 'meaning': '해석', 'direction': '적용', 'purpose': '적용'}
SOURCE_TYPES = {'disclosure', 'press'}
PASSAGE_FORMATS = {'text', 'list'}
PASSAGE_MIN, PASSAGE_MAX = 300, 800   # 자료 분량 (줄바꿈 제외, 공백 포함). 범위 밖이면 경고
MIN_QUESTIONS, MAX_QUESTIONS = 3, 5
MAX_SAME_PATTERN = 2                  # 세트 안 같은 패턴 최대 개수
CHOICE_TOTAL_LIMIT = 150              # 선택지 4개 글자 수 합계가 이 값 이상이면 오류
LONG_ANSWER_RATIO = 1.5               # 정답 길이가 오답 평균 길이의 이 배수를 넘으면 경고
MAX_PREREQ = 3
MIN_REVIEWED = 3                      # 출제 가능 세트의 최소 검수 완료 문항 수
SKIP_LINE = '(중략)'
DART_URL = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='
SET_KEY_PATTERN = re.compile(r'^C(\d)-(\d{3})$')
QUESTION_KEY_PATTERN = re.compile(r'^(C\d-\d{3})-(\d+)$')
DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}$')
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿️]')
EXPLAIN_REF = re.compile(r'^(\d)번')
DA_ENDING = re.compile(r'다\.?$|다\.\s')     # 줄 끝 또는 줄 중간 문장 끝('~다. ')의 '~다' 종결
CELL_SEPARATOR = re.compile(r'(?:\s\|)+\s')   # 표 셀 구분자 ' | ' (빈 셀이 이어진 ' | | ' 포함)
SET_REQUIRED = ['set_key', 'chapter', 'category', 'subcategory', 'title', 'passage', 'passage_format', 'source',
                'generator', 'reviewed', 'questions']
SET_STRINGS = ['set_key', 'category', 'subcategory', 'title', 'passage', 'passage_format', 'generator']
QUESTION_REQUIRED = ['question_key', 'seq', 'category', 'subcategory', 'stage', 'pattern', 'prereq', 'prompt',
                     'choices', 'answer', 'evidence', 'explanation', 'choice_notes', 'generator', 'reviewed']
QUESTION_STRINGS = ['question_key', 'category', 'subcategory', 'stage', 'pattern', 'prompt', 'explanation', 'generator']
SOURCE_REQUIRED = ['key', 'url', 'title', 'publisher', 'published_at']
# 작성자(generator) 표기 (docs/quiz/quiz.md '문항 작성자 기록'): 내부 관리용, 문항 화면·출제 API에는 내보내지 않음
#   AI: 모델 ID (예: claude-opus-5-5) / 관리자: admin:<관리자 아이디> / 파이프라인 자동 생성: template:<템플릿 이름>
#   word_questions.py와 같은 규칙
GENERATOR_PATTERN = re.compile(r'^(?:admin:[a-z0-9_]{3,30}|template:[a-z0-9_\-]{1,40}|[a-z][a-z0-9.]*(?:-[a-z0-9.]+)+)$')
GENERATOR_MAX = 50                    # DB 칼럼 길이 VARCHAR(50)


def generator_error(value):
    '''작성자 표기가 규칙에 맞지 않으면 오류 문구, 맞으면 None'''
    if isinstance(value, str) and len(value) <= GENERATOR_MAX and GENERATOR_PATTERN.match(value):
        return None
    return '작성자(generator)는 AI 모델 ID(예: claude-opus-5-5), admin:<관리자 아이디>, template:<템플릿 이름> 중 하나'


def is_int(value):
    '''bool을 뺀 정수 여부 (JSON true가 1로 통과하지 않게 함)'''
    return isinstance(value, int) and not isinstance(value, bool)


def text_key(value):
    '''집계용 키: 문자열만 그대로, 그 밖의 값은 None (목록 같은 값으로 집계가 중단되지 않게 함)'''
    return value if isinstance(value, str) else None


def type_errors(record, strings):
    '''문자열 필드 형식과 reviewed(true / false) 형식 검사 → 오류 목록'''
    errors = []
    wrong = [k for k in strings if not isinstance(record[k], str)]
    if wrong:
        errors.append(f'문자열이어야 하는 필드: {wrong}')
    if not isinstance(record['reviewed'], bool):
        errors.append('reviewed는 true / false')
    return errors


def normalize(text):
    '''연속 공백(줄바꿈 포함)을 공백 1칸으로 줄인 문자열'''
    return re.sub(r'\s+', ' ', text if isinstance(text, str) else '').strip()


def passage_length(passage):
    '''자료 분량: 줄바꿈을 뺀 글자 수 (공백 포함)'''
    return len(passage.replace('\r', '').replace('\n', ''))


def passage_lines(passage):
    '''발췌 대조 대상 줄 목록 (빈 줄과 '(중략)' 줄 제외)'''
    return [line.strip() for line in passage.splitlines() if line.strip() and line.strip() != SKIP_LINE]


def read_sets(directory=SET_DIR):
    '''원본 파일 전체를 (파일 이름, 줄 번호, 세트) 목록으로 읽기. JSON 오류는 바로 예외'''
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
    '''(용어, 분류) → {'subcategory', 'max_level', 'chapter'}. 챕터는 '3장 공시' → 3'''
    with open(path, encoding='utf-8-sig', newline='') as f:
        glossary = {}
        for r in csv.DictReader(f):
            chapter = re.match(r'\s*(\d+)', r.get('챕터') or '')
            glossary[(r['용어'].strip(), r['분류'].strip())] = {
                'subcategory': (r['하위 분류'] or '').strip(),
                'max_level': (r.get('최고 수준') or '').strip() or None,
                'chapter': int(chapter.group(1)) if chapter else None,
            }
        return glossary


def da_ending(text):
    '''여러 줄 문자열에서 '~다'로 끝나는 줄이 있는지'''
    return any(DA_ENDING.search(line.strip()) for line in str(text or '').splitlines())


def check_source(src):
    '''세트 출처 검사 → 오류 목록'''
    if not isinstance(src, dict):
        return ['source는 객체']
    errors = []
    if src.get('type') not in SOURCE_TYPES:
        errors.append(f'출처 종류는 {sorted(SOURCE_TYPES)}')
    for k in SOURCE_REQUIRED:
        if not src.get(k):
            errors.append(f'출처 {k} 없음')
    key = str(src.get('key') or '')
    if src.get('type') == 'disclosure':
        if key and not re.fullmatch(r'\d{14}', key):
            errors.append('공시 출처 key는 접수번호(rcept_no) 14자리')
        if key and src.get('url') != DART_URL + key:
            errors.append(f'공시 출처 url은 {DART_URL}<key>')
    elif src.get('type') == 'press':
        if key.startswith('krx:'):
            errors.append('한국거래소 보도자료는 원문 재게시 금지로 자료 사용 불가')
        source, _, source_key = key.partition(':')
        if key and not (source and source_key):
            errors.append('보도자료 출처 key는 <source>:<source_key>')
    if src.get('published_at') and not DATE_PATTERN.match(str(src['published_at'])):
        errors.append('출처 published_at은 YYYY-MM-DD')
    return errors


def check_question(q, s, glossary):
    '''세트 s 안의 문항 1개 검사 → (errors, warnings)'''
    errors, warnings = [], []
    missing = [k for k in QUESTION_REQUIRED if k not in q]
    if missing:
        return [f'필수 필드 없음: {missing}'], warnings
    errors = type_errors(q, QUESTION_STRINGS)
    if errors:
        return errors, warnings

    # 형식
    m = QUESTION_KEY_PATTERN.match(q['question_key'])
    if not m:
        errors.append('question_key 형식은 <set_key>-<순번>')
    elif m.group(1) != s.get('set_key') or m.group(2) != str(q['seq']):
        errors.append('question_key의 세트 키·순번이 세트·seq 값과 다름')
    choices, answer = q['choices'], q['answer']
    if not (isinstance(choices, list) and len(choices) == 4 and all(isinstance(c, str) and c.strip() for c in choices)):
        return errors + ['선택지는 빈 칸 없는 문자열 4개'], warnings
    if not (is_int(answer) and 1 <= answer <= 4):
        return errors + ['정답은 1~4 정수'], warnings
    if len(set(choices)) != 4:
        errors.append('중복 선택지')

    if generator_error(q['generator']):
        errors.append(generator_error(q['generator']))

    # 질문문
    if not q['prompt'].rstrip().endswith('?'):
        errors.append('질문문은 물음표로 끝나야 함')

    # 분류
    if q['category'] not in CATEGORIES:
        errors.append(f'분류는 {sorted(CATEGORIES)}')
    elif q['subcategory'] not in {v['subcategory'] for (_, c), v in glossary.items() if c == q['category']}:
        errors.append(f'하위 분류가 용어 사전의 {q["category"]} 하위 분류 목록에 없음')

    # 단계와 패턴
    stage = STAGE_BY_PATTERN.get(q['pattern'])
    if stage is None:
        errors.append(f'패턴은 {sorted(STAGE_BY_PATTERN)}')
    elif q['stage'] != stage:
        errors.append(f'{q["pattern"]} 패턴의 단계는 {stage}')
    if q['stage'] not in {'해석', '적용'}:
        errors.append('고수 문항의 단계는 해석 / 적용')

    # 정답 근거
    quote = q['evidence'].get('passage_quote') if isinstance(q['evidence'], dict) else None
    if not (isinstance(quote, str) and quote.strip()):
        errors.append('정답 근거(evidence.passage_quote) 없음')
    elif normalize(quote) not in normalize(s.get('passage')):
        errors.append('정답 근거(evidence.passage_quote)가 자료에 그대로 없음')

    # 선택지 분량·길이·수치
    total = sum(len(c) for c in choices)
    if total >= CHOICE_TOTAL_LIMIT:
        errors.append(f'선택지 4개 글자 수 합계 {total}자 (기준 {CHOICE_TOTAL_LIMIT}자 미만)')
    correct = choices[answer - 1]
    wrong_lengths = [len(c) for i, c in enumerate(choices, start=1) if i != answer]
    if len(correct) > LONG_ANSWER_RATIO * (sum(wrong_lengths) / 3):
        warnings.append('정답 선택지가 오답보다 눈에 띄게 김')
    if any(re.search(r'\d', c) for c in choices):
        warnings.append('선택지에 숫자가 있음 (정확한 수치를 묻는지 검수에서 확인)')

    # 선수 용어
    prereq = q['prereq']
    if not (isinstance(prereq, list) and 1 <= len(prereq) <= MAX_PREREQ
            and all(isinstance(p, dict) and isinstance(p.get('term'), str) and p['term'].strip()
                    and isinstance(p.get('category'), str) and p['category'].strip() for p in prereq)):
        errors.append(f'선수 용어(prereq)는 {{term, category}} 1~{MAX_PREREQ}개')
    else:
        for p in prereq:
            word = glossary.get((p['term'], p['category']))
            if word is None:
                errors.append(f'용어 사전에 없는 선수 용어 ({p["term"]}, {p["category"]}). 사전에 없으면 prereq_new로')
            elif word['chapter'] and is_int(s.get('chapter')) and word['chapter'] > s['chapter']:
                errors.append(f'선수 용어 {p["term"]}의 챕터({word["chapter"]}장)가 세트 챕터보다 뒤')
        if len({(p['term'], p['category']) for p in prereq}) != len(prereq):
            errors.append('선수 용어 중복')
    prereq_new = q.get('prereq_new', [])
    if not (isinstance(prereq_new, list) and all(isinstance(t, str) and t.strip() for t in prereq_new)):
        errors.append('prereq_new는 용어 문자열 목록')
    else:
        terms = {term for term, _ in glossary}
        for t in prereq_new:
            if t.strip() in terms:
                errors.append(f'prereq_new의 {t}는 용어 사전에 있음. prereq로 옮길 것')

    # 해설·선택지 해설
    wrong_numbers = {str(i) for i in range(1, 5) if i != answer}
    notes = q['choice_notes'] if isinstance(q['choice_notes'], dict) else {}
    if set(notes) != wrong_numbers:
        errors.append(f'choice_notes는 오답 번호 {sorted(wrong_numbers)}에만 작성')
    if not all(isinstance(n, dict) and isinstance(n.get('note'), str) and n['note'].strip() for n in notes.values()):
        errors.append('choice_notes 항목은 {term|null, note} 형식이고 note 필수')
    explanation = q['explanation']
    refs = set()
    for line in (line.strip() for line in explanation.splitlines() if line.strip()):
        ref = EXPLAIN_REF.match(line)
        if ref:
            refs.add(ref.group(1))
            if ref.group(1) == str(answer):
                errors.append('해설의 오답 설명이 정답 번호를 가리킴')
        refs.update(re.findall(r'(?<=[ ,])(\d)번', line))  # 한 줄에 '1번과 2번'처럼 여럿 언급
    if not wrong_numbers <= refs:
        warnings.append(f'해설에 설명 없는 오답 번호: {sorted(wrong_numbers - refs)}')

    # 문체 (docs 작성 규칙: '~다' 종결 금지, 이모지 금지)
    note_texts = [n.get('note', '') for n in notes.values() if isinstance(n, dict)]
    for field, text in (('explanation', explanation), ('prompt', q['prompt']),
                        ('choice_notes', '\n'.join(map(str, note_texts)))):
        if da_ending(text):
            errors.append(f'{field}의 문장이 "~다"로 끝남')
    if any(EMOJI.search(str(t)) for t in [q['prompt'], explanation, *choices, *note_texts]):
        errors.append('이모지 사용')
    return errors, warnings


def check_one(s, glossary):
    '''세트 1개 검사 → {'errors', 'warnings', 'questions': {question_key: {'errors', 'warnings'}}}'''
    result = {'errors': [], 'warnings': [], 'questions': {}}
    errors, warnings = result['errors'], result['warnings']
    missing = [k for k in SET_REQUIRED if k not in s]
    if missing:
        errors.append(f'필수 필드 없음: {missing}')
        return result
    errors.extend(type_errors(s, SET_STRINGS))
    if errors:
        return result

    # 형식
    m = SET_KEY_PATTERN.match(s['set_key'])
    if not m:
        errors.append('set_key 형식은 C<챕터>-<3자리 순번>')
    elif int(m.group(1)) != s['chapter']:
        errors.append('set_key의 챕터가 chapter 값과 다름')
    if not (is_int(s['chapter']) and 1 <= s['chapter'] <= 3):
        errors.append('chapter는 1~3 정수')
    if generator_error(s['generator']):
        errors.append(generator_error(s['generator']))
    if not s['title'].strip():
        errors.append('세트 제목(title) 없음')
    elif EMOJI.search(s['title']):
        errors.append('이모지 사용')

    # 세트 분류
    chapter_category = CHAPTER_CATEGORY.get(s['chapter'])
    if s['category'] != chapter_category:
        errors.append(f'세트 분류(category)는 챕터의 분류({chapter_category})')
    elif s['subcategory'] not in {v['subcategory'] for (_, c), v in glossary.items() if c == s['category']}:
        errors.append(f'세트 하위 분류가 용어 사전의 {s["category"]} 하위 분류 목록에 없음')
    elif isinstance(s['questions'], list) and not any(
            isinstance(q, dict) and q.get('subcategory') == s['subcategory'] for q in s['questions']):
        warnings.append('세트 하위 분류를 다루는 문항이 없음')

    # 자료
    passage = s['passage']
    if not passage.strip():
        errors.append('자료(passage) 없음')
    if s['passage_format'] not in PASSAGE_FORMATS:
        errors.append(f'passage_format은 {sorted(PASSAGE_FORMATS)}')
    elif s['passage_format'] == 'list':
        bad = [line for line in passage_lines(passage) if ': ' not in line]
        if bad:
            errors.append(f'list 형식 자료의 각 줄은 "항목: 값" 형식: {bad[:2]}')
    length = passage_length(passage)
    if passage and not PASSAGE_MIN <= length <= PASSAGE_MAX:
        warnings.append(f'자료 분량 {length}자 (기준 {PASSAGE_MIN}~{PASSAGE_MAX}자)')

    # 출처
    errors.extend(check_source(s['source']))

    # 문항
    questions = s['questions']
    if not (isinstance(questions, list) and all(isinstance(q, dict) for q in questions)):
        errors.append('questions는 문항 객체 목록')
        return result
    if not MIN_QUESTIONS <= len(questions) <= MAX_QUESTIONS:
        errors.append(f'세트 문항 {len(questions)}개 (기준 {MIN_QUESTIONS}~{MAX_QUESTIONS}개)')
    if [q.get('seq') for q in questions] != list(range(1, len(questions) + 1)):
        errors.append('문항 seq는 1부터 연속 (파일 안 순서대로)')
    for i, q in enumerate(questions, start=1):
        q_errors, q_warnings = check_question(q, s, glossary)
        key = text_key(q.get('question_key')) or f'{s["set_key"]}#{i}'
        if key in result['questions']:
            q_errors.append('question_key 중복')
            key = f'{key}#{i}'   # 앞 문항의 검사 결과를 덮어쓰지 않게 순번을 붙임
        result['questions'][key] = {'errors': q_errors, 'warnings': q_warnings}

    # 세트 구성
    stages = {text_key(q.get('stage')) for q in questions}
    for stage in ('해석', '적용'):
        if stage not in stages:
            errors.append(f'{stage} 단계 문항이 없음 (해석·적용 각 1개 이상)')
    for pattern, n in Counter(text_key(q.get('pattern')) for q in questions).items():
        if pattern and n > MAX_SAME_PATTERN:
            errors.append(f'{pattern} 패턴 {n}개 (세트 안 최대 {MAX_SAME_PATTERN}개)')
    answers = [q.get('answer') if is_int(q.get('answer')) else None for q in questions]
    if len(answers) > 1 and None not in answers and len(set(answers)) == 1:
        errors.append('세트 안 정답 번호가 모두 같음')
    elif any(a is not None and a == b for a, b in zip(answers, answers[1:])):
        warnings.append('연속한 문항의 정답 번호가 같음')
    return result


def check_all(items, glossary):
    '''세트별 검사 + 파일 전체 검사 → {set_key: 결과}, 전체 오류 목록'''
    results, global_errors = {}, []
    set_keys = Counter(text_key(s.get('set_key')) for _, _, s in items)
    question_keys = Counter(text_key(q.get('question_key')) for _, _, s in items
                            for q in (s.get('questions') if isinstance(s.get('questions'), list) else [])
                            if isinstance(q, dict))
    for name, line_no, s in items:
        result = check_one(s, glossary)
        result['where'] = f'{name} {line_no}행'
        key = text_key(s.get('set_key'))
        if key and set_keys[key] > 1:
            result['errors'].append('set_key 중복')
        if not key or key in results:
            key = f'{key or "세트"} ({name}:{line_no})'   # 앞 세트의 검사 결과를 덮어쓰지 않게 위치를 붙임
        results[key] = result
    for key, n in question_keys.items():
        if key and n > 1:
            global_errors.append(f'question_key {key}가 {n}번 나옴')
    return results, global_errors


def prereq_candidates(items):
    '''사전 추가 후보: prereq_new 용어 → 사용한 문항 키 목록'''
    candidates = defaultdict(list)
    for _, _, s in items:
        for q in s.get('questions') or []:
            if isinstance(q, dict) and isinstance(q.get('prereq_new'), list):
                for term in q['prereq_new']:
                    if isinstance(term, str) and term.strip():
                        candidates[term.strip()].append(q.get('question_key'))
    return dict(candidates)


def report(results, global_errors, candidates=None):
    total_errors, total_warnings, questions, passed_questions = len(global_errors), 0, 0, 0
    for set_key, r in results.items():
        for e in r['errors']:
            print(f'[오류] {set_key} ({r["where"]}): {e}')
        for w in r['warnings']:
            print(f'[경고] {set_key} ({r["where"]}): {w}')
        total_errors += len(r['errors'])
        total_warnings += len(r['warnings'])
        for key, qr in r['questions'].items():
            for e in qr['errors']:
                print(f'[오류] {key} ({r["where"]}): {e}')
            for w in qr['warnings']:
                print(f'[경고] {key} ({r["where"]}): {w}')
            total_errors += len(qr['errors'])
            total_warnings += len(qr['warnings'])
            questions += 1
            passed_questions += not qr['errors']
    for e in global_errors:
        print(f'[오류] {e}')
    for term, keys in sorted((candidates or {}).items()):
        print(f'[사전 추가 후보] {term}: {", ".join(map(str, keys))}')
    passed_sets = sum(1 for r in results.values() if not r['errors'] and not any(q['errors'] for q in r['questions'].values()))
    print(f'세트 {len(results)}개 (통과 {passed_sets}개), 문항 {questions}개 (통과 {passed_questions}개), '
          f'오류 {total_errors}건, 경고 {total_warnings}건')
    return total_errors


def source_ref(s):
    '''세트의 원천 키 (source_type, source_key)'''
    return s['source']['type'], str(s['source']['key'])


def excerpt_problems(sets, bodies):
    '''원천 존재와 발췌 일치 검사 (DB 조회 결과로 판정)

    - sets: 세트 목록, bodies: {(source_type, source_key): 원문 body 또는 None}
      - disclosure: source_key = rcept_no, press: source_key = '<source>:<source_key>'
    - 원천이 없거나 body가 비어 있으면 오류
    - passage의 각 줄('(중략)' 줄 제외)이 원문에 있어야 함. 비교는 공백 정규화 후 부분 문자열
      - 원문은 정규화본과 ' | ' 셀 구분자를 공백으로 바꾼 정규화본을 함께 사용
      - list 줄 '항목: 값'은 줄 그대로 또는 첫 ': '을 공백으로 바꾼 형태 중 하나가 있으면 통과
    '''
    problems = []
    for s in sets:
        ref = source_ref(s)
        where = f'{s["set_key"]}: 원천 {ref[0]} {ref[1]}'
        if ref not in bodies:
            problems.append(f'{where}가 DB에 없음')
            continue
        if not bodies[ref]:
            problems.append(f'{where}의 원문 body가 비어 있음')
            continue
        plain = normalize(bodies[ref])
        texts = [plain, normalize(CELL_SEPARATOR.sub(' ', plain))]
        for line in passage_lines(s['passage']):
            forms = {normalize(line)}
            if s['passage_format'] == 'list':
                forms.add(normalize(line.replace(': ', ' ', 1)))
            if not any(form in text for form in forms for text in texts):
                problems.append(f'{where} 원문에 없는 자료 줄: {line[:40]}')
    return problems


def read_bodies(conn, sets):
    '''세트 원천의 원문 body 조회 → {(source_type, source_key): body}'''
    refs = {source_ref(s) for s in sets}
    rcept_nos = sorted(key for kind, key in refs if kind == 'disclosure')
    press = sorted(key.partition(':')[::2] for kind, key in refs if kind == 'press')
    bodies = {}
    for rcept_no, body in conn.execute('SELECT rcept_no, body FROM raw_disclosures WHERE rcept_no = ANY(%s)',
                                       (rcept_nos,)).fetchall():
        bodies[('disclosure', rcept_no.strip())] = body
    if press:
        rows = conn.execute('''SELECT p.source, p.source_key, p.body FROM raw_press_releases p
                               JOIN unnest(%s::text[], %s::text[]) AS k(source, source_key)
                                 ON p.source = k.source AND p.source_key = k.source_key''',
                            ([a for a, _ in press], [b for _, b in press])).fetchall()
        for source, source_key, body in rows:
            bodies[('press', f'{source}:{source_key}')] = body
    return bodies


def set_row_of(s, auto_check):
    '''원본 세트 → learn_challenge_sets 칼럼 값 (Alembic 0006 칼럼)'''
    src = s['source']
    return {
        'set_key': s['set_key'], 'chapter_no': s['chapter'], 'category': s['category'],
        'subcategory': s['subcategory'], 'title': s['title'], 'passage': s['passage'],
        'passage_format': s['passage_format'], 'source_type': src['type'], 'source_key': str(src['key']),
        'source_url': src['url'], 'source_title': src['title'], 'publisher': src['publisher'],
        'published_at': src['published_at'], 'generator': s['generator'],
        'auto_check': json.dumps(auto_check, ensure_ascii=False),
        'reviewed': bool(s['reviewed']), 'reviewed_by': s.get('reviewed_by'), 'reviewed_at': s.get('reviewed_at'),
    }


def row_of(q, s, auto_check):
    '''원본 문항 → learn_questions 칼럼 값

    - set_id는 SQL에서 set_key로 조회하므로 행에는 set_key를 담음
    - materials: 패턴과 선수 용어 (선수 용어 칩의 단어 카드 연결용), evidence: 정답 근거 문장과 선택지 해설
    '''
    materials = {'pattern': q['pattern'], 'prereq': q['prereq'], 'prereq_new': q.get('prereq_new', [])}
    evidence = {'passage_quote': q['evidence']['passage_quote'], 'choice_notes': q['choice_notes']}
    return {
        'question_key': q['question_key'], 'purpose': 'challenge', 'chapter_no': s['chapter'], 'set_key': s['set_key'],
        'set_seq': q['seq'], 'level': '고수', 'stage': q['stage'], 'term': None, 'term_category': q['category'],
        'subcategory': q['subcategory'], 'prereq_terms': [p['term'] for p in q['prereq']], 'qtype': 'passage',
        'prompt': q['prompt'], 'materials': json.dumps(materials, ensure_ascii=False),
        'choices': json.dumps(q['choices'], ensure_ascii=False), 'answer': str(q['answer']),
        'explanation': q['explanation'], 'evidence': json.dumps(evidence, ensure_ascii=False),
        'source_url': None, 'case_key': f'set:{s["set_key"]}', 'generator': q['generator'], 'rule_version': RULE_VERSION,
        'auto_check': json.dumps(auto_check, ensure_ascii=False),
        'reviewed': bool(q['reviewed']), 'reviewed_by': q.get('reviewed_by'), 'reviewed_at': q.get('reviewed_at'),
    }


SET_CONTENT = ['chapter_no', 'category', 'subcategory', 'title', 'passage', 'passage_format', 'source_type',
               'source_key', 'source_url',
               'source_title', 'publisher', 'published_at']
SET_COLUMNS = ['set_key', *SET_CONTENT, 'generator', 'auto_check', 'reviewed', 'reviewed_by', 'reviewed_at']
CONTENT = ['chapter_no', 'set_id', 'set_seq', 'level', 'stage', 'term', 'term_category', 'subcategory', 'prereq_terms',
           'qtype', 'prompt', 'materials', 'choices', 'answer', 'explanation', 'evidence', 'source_url', 'case_key']
COLUMNS = ['question_key', 'purpose', *CONTENT, 'generator', 'rule_version', 'auto_check', 'reviewed', 'reviewed_by',
           'reviewed_at']
JSON_COLUMNS = {'materials', 'choices', 'evidence', 'auto_check'}
REVIEW_COLUMNS = ['reviewed', 'reviewed_by', 'reviewed_at']


def placeholder(column):
    '''칼럼별 INSERT 값 자리. set_id는 set_key로 세트 테이블에서 조회'''
    if column == 'set_id':
        return '(SELECT set_id FROM learn_challenge_sets WHERE set_key = %(set_key)s)'
    if column in JSON_COLUMNS:
        return f'%({column})s::jsonb'
    if column == 'prereq_terms':
        return '%(prereq_terms)s::text[]'
    return f'%({column})s'


def upsert_statement(table, key, columns, content, updates):
    '''키 기준 upsert 문. 내용이 같고 DB에 검수 기록이 있으면 검수 칼럼은 DB 값 유지'''
    values = ', '.join(placeholder(c) for c in columns)
    same = ' AND '.join(f'{table}.{c} IS NOT DISTINCT FROM EXCLUDED.{c}' for c in content)
    keep = f'({same}) AND {table}.reviewed_at IS NOT NULL'
    sets = ', '.join(f'{c} = EXCLUDED.{c}' for c in updates)
    reviews = ', '.join(f'{c} = CASE WHEN {keep} THEN {table}.{c} ELSE EXCLUDED.{c} END' for c in REVIEW_COLUMNS)
    reviews += f', review_result = CASE WHEN ({same}) THEN {table}.review_result END'  # 내용이 바뀌면 NULL
    return (f'INSERT INTO {table} ({", ".join(columns)}) VALUES ({values}) '
            f'ON CONFLICT ({key}) DO UPDATE SET {sets}, {reviews}')


def set_upsert_sql():
    return upsert_statement('learn_challenge_sets', 'set_key', SET_COLUMNS, SET_CONTENT,
                            [*SET_CONTENT, 'generator', 'auto_check'])


def upsert_sql():
    return upsert_statement('learn_questions', 'question_key', COLUMNS, CONTENT,
                            [*CONTENT, 'generator', 'rule_version', 'auto_check'])


def csv_level(glossary, pair):
    '''glossary_terms.csv의 최고 수준 (하수 / 중수만 유효, 그 밖이면 None)'''
    level = (glossary.get(pair) or {}).get('max_level')
    return level if level in ('하수', '중수') else None


def max_level_changes(eligible, current_high, glossary):
    '''용어별 최고 수준 갱신 대상 계산 (계획서 5장 ⑥)

    - eligible: 출제 가능 세트의 검수 완료 문항 선수 용어 {(용어, 분류)}
    - current_high: DB에서 현재 max_level이 '고수'인 {(용어, 분류)}
    - 반환: ('고수'로 올릴 목록, [(용어, 분류, 되돌릴 값)] 목록)
    '''
    promote = sorted(set(eligible) - set(current_high))
    revert = [(term, category, csv_level(glossary, (term, category)))
              for term, category in sorted(set(current_high) - set(eligible))]
    return promote, revert


ELIGIBLE_PREREQ_SQL = '''
    WITH eligible AS (
        SELECT s.set_id FROM learn_challenge_sets s
        JOIN learn_questions q ON q.set_id = s.set_id AND q.reviewed AND NOT q.paused
        WHERE s.reviewed
        GROUP BY s.set_id HAVING count(*) >= %s
    )
    SELECT DISTINCT p ->> 'term', p ->> 'category'
    FROM learn_questions q JOIN eligible e ON e.set_id = q.set_id,
         jsonb_array_elements(COALESCE(q.materials -> 'prereq', '[]'::jsonb)) AS p
    WHERE q.reviewed AND NOT q.paused AND q.purpose = 'challenge'
'''


def load(conn, items, results, glossary):
    '''세트·문항 upsert, 원본에서 빠진 세트·문항 출제 제외, 용어별 최고 수준 갱신을 한 트랜잭션으로 처리'''
    sets = [s for _, _, s in items]
    set_rows = [set_row_of(s, {'rule_version': RULE_VERSION, 'warnings': results[s['set_key']]['warnings']}) for s in sets]
    rows = [row_of(q, s, {'rule_version': RULE_VERSION,
                          'warnings': results[s['set_key']]['questions'][q['question_key']]['warnings']})
            for s in sets for q in s['questions']]
    chapters = sorted({s['chapter'] for s in sets})
    with conn.cursor() as cur:
        cur.executemany(set_upsert_sql(), set_rows)
        cur.executemany(upsert_sql(), rows)
        cur.execute('''UPDATE learn_challenge_sets SET reviewed = FALSE, review_result = NULL
                       WHERE chapter_no = ANY(%s) AND reviewed AND NOT (set_key = ANY(%s))''',
                    (chapters, [r['set_key'] for r in set_rows]))
        hidden_sets = cur.rowcount
        # 파이프라인 자동 생성 도전 문항(set_id NULL)은 대상에서 제외
        cur.execute('''UPDATE learn_questions SET reviewed = FALSE, review_result = NULL
                       WHERE purpose = 'challenge' AND set_id IS NOT NULL AND chapter_no = ANY(%s) AND reviewed
                         AND NOT (question_key = ANY(%s))''', (chapters, [r['question_key'] for r in rows]))
        hidden = cur.rowcount
        eligible = {tuple(r) for r in cur.execute(ELIGIBLE_PREREQ_SQL, (MIN_REVIEWED,)).fetchall()}
        current_high = {tuple(r) for r in cur.execute('''SELECT term, category FROM glossary
                                                         WHERE max_level = '고수' ''').fetchall()}
        promote, revert = max_level_changes(eligible, current_high, glossary)
        cur.executemany('''UPDATE glossary SET max_level = '고수', updated_at = now()
                           WHERE term = %s AND category = %s''', promote)
        cur.executemany('UPDATE glossary SET max_level = %s, updated_at = now() WHERE term = %s AND category = %s',
                        [(level, term, category) for term, category, level in revert])
    conn.commit()
    return {'sets': len(set_rows), 'questions': len(rows), 'hidden_sets': hidden_sets, 'hidden': hidden,
            'promoted': len(promote), 'reverted': len(revert)}


def coverage(items, glossary):
    '''챕터·하위 분류별 세트 수 → {(챕터, 분류, 하위 분류): {자료 종류: 세트 수}}

    - 용어 사전에 있는 모든 (챕터, 분류, 하위 분류)를 0으로 먼저 채움 (아직 세트가 없는 하위 분류도 표시)
    - 세트는 세트 분류(category, subcategory)와 출처 종류(source.type)로 셈
    '''
    table = {}
    for (_, category), word in glossary.items():
        if word['chapter'] and CHAPTER_CATEGORY.get(word['chapter']) == category and word['subcategory']:
            table.setdefault((word['chapter'], category, word['subcategory']), {k: 0 for k in SOURCE_LABELS})
    for _, _, s in items:
        src = s.get('source') if isinstance(s.get('source'), dict) else {}
        key = (s.get('chapter'), text_key(s.get('category')), text_key(s.get('subcategory')))
        counts = table.setdefault(key, {k: 0 for k in SOURCE_LABELS})
        if src.get('type') in counts:
            counts[src['type']] += 1
    return dict(sorted(table.items(), key=lambda kv: tuple(str(x) for x in kv[0])))


def report_coverage(table, target=SETS_PER_SUBCATEGORY):
    '''하위 분류별 세트 수 출력 → 목표에 못 미친 하위 분류 수'''
    short = 0
    for (chapter, category, subcategory), counts in table.items():
        total = sum(counts.values())
        detail = ', '.join(f'{SOURCE_LABELS[k]} {n}' for k, n in counts.items())
        gap = max(0, target - total)
        short += gap > 0
        print(f'{chapter}장 {category} > {subcategory}: {total}세트 ({detail})'
              + (f' - 목표 {target}세트까지 {gap}세트 부족' if gap else ''))
    print(f'하위 분류 {len(table)}개 중 목표({target}세트) 미달 {short}개')
    return short


def run(command, use_db=False, directory=SET_DIR):
    items = read_sets(directory)
    glossary = read_glossary()
    if command == 'status':
        report_coverage(coverage(items, glossary))
        return 0
    results, global_errors = check_all(items, glossary)
    if report(results, global_errors, prereq_candidates(items)):
        print('오류가 있어 적재하지 않음' if command == 'load' else '오류 있음')
        return 1
    if not items:
        print(f'원본 세트 없음 ({directory})')
        return 0
    if command == 'load' or use_db:
        import psycopg
        from load_raw import connect, log
        with connect() as conn:
            problems = excerpt_problems([s for _, _, s in items], read_bodies(conn, [s for _, _, s in items]))
            for p in problems:
                print(f'[오류] {p}')
            if problems:
                print('원천·발췌 오류가 있어 적재하지 않음' if command == 'load' else '원천·발췌 오류 있음')
                return 1
            if command == 'check':
                print('DB 원천·발췌 검사 통과')
                return 0
            try:
                done = load(conn, items, results, glossary)
            except (psycopg.errors.UndefinedColumn, psycopg.errors.InvalidColumnReference) as e:
                conn.rollback()
                print(f'[오류] learn_challenge_sets 칼럼 없음. alembic upgrade head 필요 (Alembic 0006) - {e}')
                return 1
        log(f'learn_challenge_sets 세트 {done["sets"]}개, learn_questions 도전 문항 {done["questions"]}개 적재 '
            f'(원본에서 빠져 출제 제외 세트 {done["hidden_sets"]}개, 문항 {done["hidden"]}개), '
            f'최고 수준 고수 지정 {done["promoted"]}개, 되돌림 {done["reverted"]}개')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='도전 자료 세트 자동 검사와 적재')
    parser.add_argument('command', choices=['check', 'load', 'status'])
    parser.add_argument('--db', action='store_true', help='check에서 DB 원천 존재·발췌 일치까지 검사')
    args = parser.parse_args()
    sys.exit(run(args.command, args.db))
