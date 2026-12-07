'''냥이 말투 보정: 문장 2개마다와 마지막 문장 끝에 '냥'을 붙임

- 순서
  1. 모델이 직접 붙인 '냥'을 지움 (위치 규칙대로 다시 붙이기 위함)
  2. '필요', '중요' 같은 '~요' 명사로 끝난 문장을 존댓말로 끝맺음 (필요 → 필요해요)
  3. 문장 끝을 찾아 2번째, 4번째 ... 와 마지막 문장 끝에 '냥'
- 문장 끝 기준: '요' 또는 '다' + (근거 번호 [1]) + (. ? ! 또는 줄바꿈 또는 글 끝)
  - 마침표만 보지 않으므로 3.5% 같은 숫자, 문장 중간 괄호, 마침표 없는 목록 줄도 구분
- 모델 답변과 고정 문구 모두 응답 직전에 이 함수를 거침
'''

import re

NYANG = '냥'
NYANG_EVERY = 2  # 문장 N개마다 '냥'

# '요'로 끝나는 명사와 문장을 끝맺을 때 붙이는 어미
NOUN_ENDINGS = {
    '필요': '해요', '중요': '해요',
    '소요': '돼요',
    '강요': '예요', '수요': '예요', '개요': '예요', '요요': '예요', '주요': '예요',
}

# 근거 번호 [1], [1][2], [1], [2] 와 그 뒤 문장부호·줄바꿈·글 끝
_TAIL = r'(?=(?:\s*\[\d+\](?:\s*,\s*\[\d+\])*)*\s*(?:[.!?]|\n|$))'
_MODEL_NYANG = re.compile(r'(?<=[가-힣])([요다])' + NYANG + _TAIL)
_NOUN_END = re.compile('(' + '|'.join(NOUN_ENDINGS) + ')' + _TAIL)
_SENTENCE_END = re.compile(r'(?<=[가-힣])[요다]' + _TAIL)


def _finish_noun(match: re.Match) -> str:
    noun = match.group(1)
    return noun + NOUN_ENDINGS[noun]


def apply_nyang(text: str) -> str:
    '''문장 끝 중 2번째, 4번째 ... 와 마지막 위치에 '냥'을 붙인 문자열 반환'''
    text = _MODEL_NYANG.sub(r'\1', text)
    text = _NOUN_END.sub(_finish_noun, text)
    ends = [m.start() for m in _SENTENCE_END.finditer(text)]
    if not ends:
        return text
    targets = {pos for n, pos in enumerate(ends, start=1) if n % NYANG_EVERY == 0}
    targets.add(ends[-1])
    # 뒤에서부터 끼워 넣어 앞쪽 위치가 밀리지 않게 함
    for pos in sorted(targets, reverse=True):
        text = text[:pos + 1] + NYANG + text[pos + 1:]
    return text
