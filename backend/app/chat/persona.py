'''냥이 말투 보정: 모든 설명 문장 끝에 '냥'을 붙임 (반말 냥체)

- 순서
  1. 답변 본문의 근거 번호([1])를 지움 (출처는 출처 카드로 표시)
     모델이 답변 첫머리에 붙인 자기 지칭("냥이야.", "냥이가 쉽게 정리하면,")도 지움
  2. 줄마다 목록(-, *, 1.)·표(|) 줄은 건너뜀
  3. 모델이 직접 붙인 '냥'을 지우고 규칙대로 다시 붙임
- 붙이는 위치
  - 설명 "~다." → "~다냥.", 제안 "~자." → "~자냥."
  - 질문 "~니?", "~어?" 등 → 끝 글자를 바꿔 "~냥?" (예: 궁금하니? → 궁금하냥?)
- 문장 끝 기준: '다'·'자' + (. ! 또는 줄 끝). 숫자·영문·괄호·따옴표로 끝난 문장은 건드리지 않음
- 모델 답변과 고정 문구 모두 응답 직전에 이 함수를 거침
'''

import re

NYANG = '냥'

_CITATION = re.compile(r'\s*\[\d+\]')
# 답변 첫머리의 자기 지칭: '냥이야.' 또는 '냥이가 ~하면,' (짧은 머리말만, 본문 문장은 건드리지 않음)
_SELF_INTRO = re.compile(r'^\s*냥이(?:야|다|예요|에요)\s*[.!,]\s*|^\s*냥이가\s[^.,\n]{0,20}(?:하면|보면),\s*')
_LIST_LINE = re.compile(r'\s*(?:[-*|]|\d+\.\s)')
_END = r'(?=\s*(?:[.!]|$))'
# 투자·이자·증자 같은 '~자' 명사는 제안 어미가 아님
_STATEMENT = re.compile(r'(다|(?<![투이적흑출감증융])자)' + NYANG + '?' + _END)
_QUESTION = re.compile(r'([가-힣])(?=\s*\?)')
_QUESTION_ENDINGS = '니어야까지'


def _question(match: re.Match) -> str:
    ch = match.group(1)
    if ch == NYANG:
        return ch
    return NYANG if ch in _QUESTION_ENDINGS else ch + NYANG


def _line(line: str) -> str:
    if _LIST_LINE.match(line):
        return line
    line = _STATEMENT.sub(r'\1' + NYANG, line)
    return _QUESTION.sub(_question, line)


def apply_nyang(text: str) -> str:
    '''근거 번호를 지우고 설명 문장 끝마다 '냥'을 붙인 문자열 반환'''
    text = _SELF_INTRO.sub('', _CITATION.sub('', text), count=1)
    return '\n'.join(_line(line) for line in text.split('\n'))
