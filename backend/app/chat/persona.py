'''냥이 말투 보정: 문장 2개마다와 마지막 문장 끝에 '냥'을 붙임

- 문장 끝 기준: '요' + (근거 번호 [1]) + (. ? ! 또는 줄바꿈 또는 글 끝)
  - 마침표만 보지 않으므로 3.5% 같은 숫자, 문장 중간 괄호, 마침표 없는 목록 줄도 구분
  - '~습니다', '~다'로 끝난 문장은 문장 끝으로 세지 않고 그대로 둠
- 모델이 직접 붙인 '냥'은 먼저 지운 뒤 위치 규칙대로 다시 붙임
- 모델 답변과 고정 문구 모두 응답 직전에 이 함수를 거침
'''

import re

NYANG = '냥'
NYANG_EVERY = 2  # 문장 N개마다 '냥'

# '요'로 끝나는 명사: 문장 끝에 와도 말투 어미가 아니므로 제외
NOUNS_ENDING_IN_YO = ('필요', '중요', '주요', '수요', '개요', '소요', '강요', '요요')

# 근거 번호 [1], [1][2], [1], [2] 와 그 뒤 문장부호·줄바꿈·글 끝
_TAIL = r'(?=(?:\s*\[\d+\](?:\s*,\s*\[\d+\])*)*\s*(?:[.!?]|\n|$))'
_SENTENCE_END = re.compile(r'(?<=[가-힣])요' + _TAIL)
_MODEL_NYANG = re.compile(r'(?<=[가-힣])요' + NYANG + _TAIL)


def _is_noun(text: str, yo_index: int) -> bool:
    return text[max(0, yo_index - 1):yo_index + 1] in NOUNS_ENDING_IN_YO


def apply_nyang(text: str) -> str:
    '''문장 끝 '요' 중 2번째, 4번째 ... 와 마지막 위치에 '냥'을 붙인 문자열 반환'''
    text = _MODEL_NYANG.sub('요', text)
    ends = [m.start() for m in _SENTENCE_END.finditer(text) if not _is_noun(text, m.start())]
    if not ends:
        return text
    targets = {pos for n, pos in enumerate(ends, start=1) if n % NYANG_EVERY == 0}
    targets.add(ends[-1])
    # 뒤에서부터 끼워 넣어 앞쪽 위치가 밀리지 않게 함
    for pos in sorted(targets, reverse=True):
        text = text[:pos + 1] + NYANG + text[pos + 1:]
    return text
