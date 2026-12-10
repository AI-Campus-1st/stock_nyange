'''커뮤니티 글·댓글 판별 (F-49, docs/tech_spec.md 6-8)

- 프롬프트·판별 유형·금칙어는 shared/community_moderation.json 한 곳에서 관리 (주기 DB 스캔 배치와 같은 파일)
- LLM에는 제목·본문과 지정 종목명만 보냄. 닉네임·user_id는 보내지 않음 (tech_spec 8-2)
- 응답 JSON {verdict, reason}의 verdict가 판별 유형이 아니면 실패로 봄
- LLM 실패(설정 없음, 시간 초과, 오류, 잘못된 응답) 시 금칙어로 1차 판단
  - 걸리면 그 유형으로 숨김, 아니면 pending(판별 대기)으로 게시
  - 금칙어 판단은 prompt_version을 비워 두어 다음 DB 스캔에서 LLM으로 다시 판별
'''

import json
import re
from dataclasses import dataclass
from functools import lru_cache

from app.chat.llm import LLMClient, LLMUnavailable, OpenAIClient
from app.config import REPO_ROOT, get_settings

RULES_PATH = REPO_ROOT / 'shared' / 'community_moderation.json'
MAX_TOKENS = 300
REASON_CHARS = 200


@dataclass(frozen=True)
class Rules:
    prompt_version: str
    labels: frozenset[str]
    system: str
    keywords: dict[str, list[re.Pattern]]  # 유형별 정규식. 파일에 적힌 순서(우선순위)대로 검사


@lru_cache
def rules() -> Rules:
    data = json.loads(RULES_PATH.read_text(encoding='utf-8'))
    return Rules(prompt_version=data['prompt_version'], labels=frozenset(data['labels']),
                 system='\n'.join(data['system']),
                 keywords={label: [re.compile(p, re.IGNORECASE) for p in patterns]
                           for label, patterns in data['keywords'].items()})


@dataclass(frozen=True)
class Verdict:
    verdict: str                # ok / advice / spam / abuse / privacy / pending
    method: str                 # llm / keyword
    reason: str | None = None
    model: str | None = None
    prompt_version: str | None = None

    @property
    def status(self) -> str:
        return {'ok': 'visible', 'pending': 'pending'}.get(self.verdict, 'hidden')


def keyword_verdict(text: str) -> str:
    for label, patterns in rules().keywords.items():
        if any(p.search(text) for p in patterns):
            return label
    return 'pending'


def judge(llm: LLMClient | None, body: str, title: str | None = None, stock_name: str | None = None) -> Verdict:
    '''글(title 있음) 또는 댓글(title 없음) 1건 판별'''
    r = rules()
    payload = {'title': title, 'body': body, 'stock': stock_name} if title is not None else {'body': body}
    if llm is not None:
        try:
            raw = llm.complete_json(r.system, [{'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}],
                                    MAX_TOKENS)
            verdict = raw.get('verdict')
            if verdict in r.labels:
                reason = raw.get('reason')
                reason = reason.strip()[:REASON_CHARS] if isinstance(reason, str) else ''
                return Verdict(verdict, 'llm', reason or None, get_settings().llm_chat_model or None, r.prompt_version)
        except LLMUnavailable:
            pass
    return Verdict(keyword_verdict('\n'.join(filter(None, [title, body]))), 'keyword')


def get_moderation_llm() -> LLMClient | None:
    '''의존성: 판별용 LLM. 설정이 없으면 None(금칙어 판단만). 재시도 없이 시간 초과(기본 5초) 한 번만 기다림'''
    s = get_settings()
    try:
        return OpenAIClient(s.openai_api_key, s.llm_chat_model, s.embed_model, s.moderation_timeout_seconds,
                            max_retries=0)
    except LLMUnavailable:
        return None
