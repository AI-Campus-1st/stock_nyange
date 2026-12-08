'''용어 사전 직접 답변과 근거 주입 (#219)

- 1단계: "환율이 뭐야?"처럼 뜻만 묻는 질문이고 단어가 사전에 정확히 있으면 LLM 없이 사전 뜻풀이로 답함
  - 뜻풀이 글자는 바꾸지 않고 따옴표로 인용. 영어 이름·분류는 본문 대신 term_notes로 전달 (화면에서 회색 글씨)
  - 같은 단어가 여러 분류에 있으면 뜻풀이가 같을 때 한 번, 다를 때 분류별로 모두 표시
- 2단계: 그 밖의 질문에 사전 단어가 들어 있으면 그 단어의 사전 문서를 근거 후보에 추가 (retrieval.pick_glossary)
- 단어 비교는 공백을 무시함. 단어 칸에 없으면 영어 이름(PER, ROE 등)과도 비교
  - 1단계는 대소문자 무시, 2단계는 대소문자 구분 (retrieval.find_term, glossary_chunks)
'''

import re

# 공백을 지운 질문 끝에 오는 "뜻을 묻는" 표현
DEFINITION_SUFFIXES = (
    '뭐야', '뭐예요', '뭐에요', '뭔가요', '뭐지', '뭐임', '뭐냐', '뭔데', '무엇인가요', '무엇이야', '무엇인지',
    '무슨뜻이야', '무슨뜻이에요', '무슨뜻', '뜻이뭐야', '뜻이뭐예요', '뜻알려줘', '뜻알려줘요', '뜻이야', '뜻', '의미가뭐야', '의미',
)
JOSA = ('이라는게', '라는게', '이란', '란', '이', '가', '은', '는', '의')


def definition_candidates(question: str) -> list[str]:
    '''뜻만 묻는 질문이면 단어 후보(공백 제거), 아니면 빈 목록. 예: "환율이 뭐야?" → ["환율이", "환율"]'''
    q = re.sub(r'\s+', '', question).rstrip('?？!.~')
    candidates = []
    for suffix in DEFINITION_SUFFIXES:
        if not q.endswith(suffix) or len(q) == len(suffix):
            continue
        head = q[:-len(suffix)]
        candidates.append(head)
        candidates += [head[:-len(j)] for j in JOSA if head.endswith(j) and len(head) > len(j)]
    return list(dict.fromkeys(candidates))


def _has_batchim(word: str) -> bool | None:
    ch = word[-1]
    if not '가' <= ch <= '힣':
        return None
    return (ord(ch) - ord('가')) % 28 != 0


def _josa(word: str, with_batchim: str, without: str, unknown: str) -> str:
    batchim = _has_batchim(word)
    return unknown if batchim is None else with_batchim if batchim else without


def glossary_answer(rows: list[dict]) -> str:
    '''한 단어의 사전 행(분류별)으로 답변 본문 작성. 뜻풀이가 다르면 분류별 목록'''
    term = rows[0]['term']
    topic = term + _josa(term, '은', '는', '은(는)')
    explanations = list(dict.fromkeys(r['explanation'] for r in rows))
    if len(explanations) == 1:
        exp = explanations[0]
        return f"{topic} '{exp}'{_josa(exp, '이라는', '라는', '(이)라는')} 뜻이다."
    lines = [f'- {r["category"]}: {r["explanation"]}' for r in rows]
    return f'{topic} 분류에 따라 뜻이 다르다.\n' + '\n'.join(lines)


def term_notes(rows: list[dict]) -> list[dict]:
    return [{'term': r['term'], 'english': r['english'], 'category': r['category'], 'subcategory': r['subcategory']}
            for r in rows]
