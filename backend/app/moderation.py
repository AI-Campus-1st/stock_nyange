'''커뮤니티 글·댓글 판별 (F-49, docs/tech_spec.md 6-8)

- 프롬프트·판별 유형·금칙어 정규식은 shared/community_moderation.json 한 곳에서 관리 (주기 DB 스캔 배치와 같은 파일)
- 욕설·음란 단어 목록은 shared/community_banned_words.txt (한 줄에 한 단어, abuse 유형으로 검사)
  - 한글 등은 다른 단어 속에 있어도 걸림, 영문은 앞뒤가 알파벳이 아닐 때만 (단어 단위)
- LLM에는 제목·본문과 지정 종목명만 보냄. 닉네임·user_id는 보내지 않음 (tech_spec 8-2)
- 판별 순서: 금칙어 → 머신러닝 1차 필터(app/ml_filter.py) → LLM (moderate)
  - 머신러닝은 LLM에 보낼 글을 고르기만 하고 숨김·보류·알림은 하지 않음. 기준선 아래 글은 ok로 게시(method ml)
- 금칙어는 LLM보다 먼저 검사 (keyword_match, 파일에 적힌 유형 순서대로). 처리는 community.py
  - 욕설(abuse)·개인정보(privacy): 등록·수정 거부, 작성자가 고쳐 다시 올림
  - 홍보(spam): LLM 없이 held(보류). 작성자에게는 게시된 것처럼 보이고 관리자가 승인·숨김·작성 금지
  - 투자 권유는 금칙어로 거르지 않고 LLM 판별에 맡김
- LLM 판별 결과: ok·advice → visible(advice는 기록만 남겨 관리자 이상탐지로 모니터링), spam → held, abuse·privacy → flagged(게시 + 관리자 알림)
  - abuse·privacy는 응답의 mask(가릴 문구 목록) 중 글에 실제로 있는 문구만 남겨 게시 응답에서 *로 가림 (community.mask_text)
  - 가릴 문구를 글에서 하나도 찾지 못하면 held(보류)로 바꿔 원문이 다른 회원에게 보이지 않게 함
- 응답 JSON {verdict, reason, mask}의 verdict가 판별 유형이 아니면 실패로 봄
- LLM 실패(설정 없음, 시간 초과, 오류, 잘못된 응답) 시 pending(판별 대기)으로 게시
  - 실패 원인을 판별 기록(community_moderations.reason)에 'LLM 실패: 원인'으로 남김 (작성자에게는 보내지 않음)
  - 금칙어는 이미 통과한 글이므로 다시 보지 않음. prompt_version을 비워 두어 다음 DB 스캔에서 LLM으로 다시 판별
'''

import json
import re
from dataclasses import dataclass, replace
from functools import lru_cache

from app.chat.llm import LLMClient, LLMUnavailable, OpenAIClient
from app.config import REPO_ROOT, get_settings
from app.ml_filter import MLResult, screen

RULES_PATH = REPO_ROOT / 'shared' / 'community_moderation.json'
WORDS_PATH = REPO_ROOT / 'shared' / 'community_banned_words.txt'
MAX_TOKENS = 300
REASON_CHARS = 200
MASKED_LABELS = ('abuse', 'privacy')  # 해당 문구를 가리고 게시하는 판별 유형


@dataclass(frozen=True)
class Rules:
    prompt_version: str
    labels: frozenset[str]
    system: str
    keywords: dict[str, list[re.Pattern]]  # 유형별 정규식. 파일에 적힌 순서(우선순위)대로 검사


def word_list_pattern(words: list[str]) -> re.Pattern:
    '''단어 목록을 정규식 하나로 (긴 단어 먼저). 영문 단어는 앞뒤가 알파벳이 아닐 때만 맞음'''
    parts = [rf'(?<![a-z]){re.escape(w)}(?![a-z])' if re.fullmatch(r'[\x20-\x7e]+', w) else re.escape(w)
             for w in sorted(set(words), key=len, reverse=True)]
    return re.compile('|'.join(parts), re.IGNORECASE)


@lru_cache
def rules() -> Rules:
    data = json.loads(RULES_PATH.read_text(encoding='utf-8'))
    keywords = {label: [re.compile(p, re.IGNORECASE) for p in patterns] for label, patterns in data['keywords'].items()}
    words = [w.strip() for w in WORDS_PATH.read_text(encoding='utf-8').splitlines() if w.strip()]
    if words:
        keywords.setdefault('abuse', []).append(word_list_pattern(words))
    return Rules(prompt_version=data['prompt_version'], labels=frozenset(data['labels']),
                 system='\n'.join(data['system']), keywords=keywords)


@dataclass(frozen=True)
class Verdict:
    verdict: str                # ok / advice / spam / abuse / privacy / pending
    method: str                 # llm / keyword / ml (머신러닝 점수가 기준선 아래라 LLM 없이 게시)
    reason: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    ml: MLResult | None = None  # 금칙어를 통과해 머신러닝 1차 필터를 거쳤으면 그 결과 (판별 기록의 ml_* 열)
    mask: tuple[str, ...] = ()  # 욕설·개인정보로 가릴 문구 (글에 실제로 있는 것만)

    @property
    def status(self) -> str:
        '''ok·투자 권유 → visible(권유는 이상탐지로 모니터링), 판별 대기 → pending, 홍보 → held(보류)
        욕설·개인정보 → 가릴 문구가 있으면 flagged(마스킹해 게시 + 관리자 알림), 없으면 held(보류)'''
        if self.verdict in MASKED_LABELS:
            return 'flagged' if self.mask else 'held'
        return {'ok': 'visible', 'advice': 'visible', 'pending': 'pending', 'spam': 'held'}[self.verdict]


def keyword_match(*texts: str | None) -> tuple[str, str] | None:
    '''(금칙어 유형, 걸린 문구). 유형은 파일에 적힌 순서대로 검사, 없으면 None'''
    text = '\n'.join(filter(None, texts))
    for label, patterns in rules().keywords.items():
        for p in patterns:
            if m := p.search(text):
                return label, m.group(0)
    return None


def keyword_verdict(text: str) -> str:
    '''금칙어가 걸린 첫 유형, 없으면 pending (판별 품질 측정 backend/eval/moderation_eval.py에서 씀)'''
    hit = keyword_match(text)
    return hit[0] if hit else 'pending'


def judge(llm: LLMClient | None, body: str, title: str | None = None, stock_name: str | None = None) -> Verdict:
    '''글(title 있음) 또는 댓글(title 없음) 1건 판별'''
    r = rules()
    payload = {'title': title, 'body': body, 'stock': stock_name} if title is not None else {'body': body}
    if llm is None:
        return failed('설정 없음 (OPENAI_API_KEY 또는 LLM_CHAT_MODEL)')
    try:
        raw = llm.complete_json(r.system, [{'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}],
                                MAX_TOKENS)
    except LLMUnavailable as exc:  # 시간 초과(APITimeoutError), 한도 초과(RateLimitError), JSON 아님 등
        return failed(str(exc))
    verdict = raw.get('verdict')
    if verdict not in r.labels:
        return failed(f'판별 유형이 아닌 응답: {verdict!r}')
    reason = raw.get('reason')
    reason = reason.strip()[:REASON_CHARS] if isinstance(reason, str) else ''
    mask = found_spans(raw.get('mask'), title, body) if verdict in MASKED_LABELS else ()
    return Verdict(verdict, 'llm', reason or None, get_settings().llm_chat_model or None, r.prompt_version, mask=mask)


def found_spans(mask, *texts: str | None) -> tuple[str, ...]:
    '''LLM이 준 가릴 문구 중 제목·본문에 그대로 있는 것만 (중복 제거, 긴 것 먼저). 목록이 아니면 빈 튜플'''
    if not isinstance(mask, list):
        return ()
    text = '\n'.join(filter(None, texts))
    spans = {m.strip() for m in mask if isinstance(m, str) and m.strip() and m.strip() in text}
    return tuple(sorted(spans, key=len, reverse=True))


def moderate(llm: LLMClient | None, body: str, title: str | None = None, stock_name: str | None = None) -> Verdict:
    '''금칙어를 통과한 글·댓글 1건: 머신러닝 1차 필터 → 필요하면 LLM 판별 (app/ml_filter.py)

    - 기준선 아래이고 무작위 확인에 뽑히지 않으면 LLM 없이 ok로 게시
      - prompt_version을 현재 버전으로 남겨 주기 DB 스캔이 다시 판별하지 않음 (신고·프롬프트 변경 시에만 재판별)
    - 그 밖(기준선 이상, 무작위 확인, 머신러닝 실패)은 지금처럼 LLM 판별. LLM이 실패하면 pending
    '''
    ml = screen(body, title)
    if not ml.needs_llm:
        reason = f'머신러닝 점수 {ml.score:.4f} < 기준선 {ml.threshold:.4f}'
        return Verdict('ok', 'ml', reason, ml.model_version, rules().prompt_version, ml)
    return replace(judge(llm, body, title=title, stock_name=stock_name), ml=ml)


def failed(cause: str) -> Verdict:
    '''LLM 실패: 판별 대기로 게시하고 원인을 판별 기록에 남김 (금칙어는 등록 전에 이미 통과)'''
    return Verdict('pending', 'keyword', f'LLM 실패: {cause}'[:REASON_CHARS])


def get_moderation_llm() -> LLMClient | None:
    '''의존성: 판별용 LLM. 설정이 없으면 None(금칙어 판단만). 재시도 없이 시간 초과(기본 5초) 한 번만 기다림'''
    s = get_settings()
    try:
        return OpenAIClient(s.openai_api_key, s.llm_chat_model, s.embed_model, s.moderation_timeout_seconds,
                            max_retries=0)
    except LLMUnavailable:
        return None
