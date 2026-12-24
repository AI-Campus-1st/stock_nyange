'''용어 사전 입력 검증과 CSV 내보내기

- 검증 규칙은 pipeline/collect/load_raw.py의 glossary_rows와 같게 유지 (분류 3개, 용어·쉬운 풀이 필수)
  - 관리자 웹 컨테이너에는 admin/ 폴더만 들어가므로 pipeline 코드를 불러오지 않고 규칙을 여기에 둠
  - 같은 용어는 분류가 달라도 용어 난이도가 같아야 하는 규칙은 다른 행을 조회해야 하므로 db.save_word에서 검사
- 기본 키는 (용어, 분류). 같은 용어도 분류(챕터)가 다르면 별도 행
- CSV 내보내기는 shared/glossary_terms.csv와 같은 열 순서. 관리자 웹에서 고친 내용을 원본 CSV에 반영할 때 사용
  - load_raw.py glossary를 다시 실행하면 CSV 내용으로 덮어쓰므로, 웹에서 고친 용어는 CSV에도 반영해야 유지됨
- 출처(source)는 쉬운 풀이의 출처, 출제 대상(quiz_target)은 레슨·단어 문항 출제 여부 (CSV에서는 T / F)
- 출제 대상이면 용어 난이도(difficulty)와 최고 수준(max_level) 필수. 하나라도 없으면 pipeline/process/lessons.py가 레슨을 만들지 못함
- 출제 대상이 아니면 용어 난이도는 비우고, 최고 수준은 그대로 둠
- 고수는 최고 수준과 별도 열(has_challenge). 도전 자료 세트를 적재할 때 계산하므로 웹에서는 보기만 하고 CSV에 넣지 않음
'''
import csv
import io

CATEGORIES = ('주식·시장', '금융·경제', '기업·공시')   # docs/quiz/quiz.md 출제 분류
CHAPTER_OF = {'주식·시장': '1장 주식', '금융·경제': '2장 금융', '기업·공시': '3장 공시'}
DIFFICULTIES = ('하', '중', '상')   # 용어 난이도 (docs/quiz/term_difficulty.md 3-1)
MAX_LEVELS = ('하수', '중수')   # 최고 수준 (docs/quiz/quiz.md 용어별 최고 수준)
LIMITS = {'category': 20, 'subcategory': 30, 'english': 120}
CSV_COLUMNS = ['챕터', '분류', '하위 분류', '용어', '영문/약어', '쉬운 풀이', '주로 나오는 자료 (예시)', '자료 빈도', '최고 수준',
               '출처', '출제 대상', '용어 난이도']


def _clean(value):
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def validate_word(form):
    '''입력값을 검사해 저장용 dict 반환. 문제가 있으면 ValueError(사유 목록)

    form 키: term, category, subcategory, english, explanation, source_hint, frequency, source, quiz_target, difficulty, max_level
    - quiz_target이 없으면 True (출제 대상)
    '''
    word = {key: _clean(form.get(key))
            for key in ('term', 'category', 'subcategory', 'english', 'explanation', 'source_hint', 'source', 'difficulty',
                        'max_level')}
    word['quiz_target'] = bool(form.get('quiz_target', True))
    problems = []
    if not word['term']:
        problems.append('용어를 입력해 주세요')
    if word['category'] not in CATEGORIES:
        problems.append(f'분류는 {", ".join(CATEGORIES)} 중 하나')
    if not word['explanation']:
        problems.append('쉬운 풀이를 입력해 주세요')
    if not word['quiz_target']:
        word['difficulty'] = None
    elif word['difficulty'] not in DIFFICULTIES or word['max_level'] not in MAX_LEVELS:
        problems.append('출제 대상이면 용어 난이도와 최고 수준을 모두 골라 주세요')
    for key, limit in LIMITS.items():
        if word[key] and len(word[key]) > limit:
            problems.append(f'{key}는 {limit}자 이하')
    frequency = _clean(form.get('frequency'))
    if frequency is None:
        word['frequency'] = None
    elif frequency.isdigit():
        word['frequency'] = int(frequency)
    else:
        problems.append('자료 빈도는 0 이상의 정수')
    if problems:
        raise ValueError(problems)
    return word


def to_csv(rows):
    '''glossary 행(dict) 목록을 shared/glossary_terms.csv 형식 문자열로 변환 (엑셀에서 열리도록 BOM 포함)'''
    buffer = io.StringIO()
    buffer.write('﻿')
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    order = {c: i for i, c in enumerate(CATEGORIES)}
    for r in sorted(rows, key=lambda r: (order.get(r['category'], 9), r.get('subcategory') or '', r['term'])):
        writer.writerow([CHAPTER_OF.get(r['category'], ''), r['category'], r.get('subcategory') or '', r['term'],
                         r.get('english') or '', r['explanation'], r.get('source_hint') or '',
                         '' if r.get('frequency') is None else r['frequency'], r.get('max_level') or '',
                         r.get('source') or '', 'F' if r.get('quiz_target') is False else 'T', r.get('difficulty') or ''])
    return buffer.getvalue()
