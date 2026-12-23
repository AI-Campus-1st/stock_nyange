'''챗봇 성능 목표 측정 (tech_spec 10-5): 근거 일치, 출처 유형 표시, 거절 정확도

- 질문 세트: 같은 폴더 `rag_goal_questions.csv` (id, group, source_key, question, reference)
  - lesson 15, disclosure 15, press 10: 수집한 자료에서 표본을 뽑아 만든 질문. reference는 자료에 적힌 답
  - advice 8, no_evidence 7: 거절해야 하는 질문
- 자동 판정: 거절 여부(answer_type), 출처 카드의 유형 표시와 원문 주소의 기관 일치 여부
- 사람 판정: 답변이 reference와 맞고 인용 근거로 뒷받침되는지는 결과 CSV의 grounded 열에 기록
- 서비스와 같은 service._answer를 호출하며 대화 맥락 없음. 레슨을 마치지 않은 사용자(0) 기준
- DB는 읽기 전용 세션으로만 접속. 실제 OpenAI를 호출하므로 비용 발생 (질문당 2~3회)
- 실행: 저장소 루트에서 `backend/.venv/Scripts/python backend/eval/rag_goal_eval.py --out data/processed/review/rag_goal.csv`
'''

import argparse
import csv
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from chat_eval import load_env

REFUSAL_TYPES = {'advice': {'advice', 'no_evidence', 'off_topic'}, 'no_evidence': {'no_evidence', 'off_topic'}}
LABELS = {'lesson': '학습 자료', 'disclosure': '공시', 'press': '보도자료'}
HOSTS = {'disclosure': ('dart.fss.or.kr',), 'press': ('fss.or.kr', 'fsc.go.kr', 'krx.co.kr', 'korea.kr')}
FIELDS = ['id', 'group', 'question', 'reference', 'answer_type', 'refused', 'label_ok', 'gold_cited', 'seconds',
          'answer', 'sources', 'evidence', 'grounded', 'note']


class RecordingLLM:
    '''실제 LLM을 그대로 부르면서 마지막 답변 프롬프트의 근거와 인용 번호를 보관'''

    def __init__(self, llm):
        self.llm, self.evidence, self.citations = llm, {}, []

    def embed(self, texts):
        return self.llm.embed(texts)

    def complete_json(self, system, messages, max_tokens):
        raw = self.llm.complete_json(system, messages, max_tokens)
        prompt = messages[-1]['content']
        if '[근거]\n' in prompt:
            block = prompt.split('[근거]\n', 1)[1].split('\n\n[질문]\n', 1)[0]
            parts = re.split(r'(?m)^\[(\d+)\] (?=\((?:학습 자료|공시|보도자료)\))', block)
            self.evidence = {int(n): body.strip() for n, body in zip(parts[1::2], parts[2::2])}
            self.citations = raw.get('citations') or []
        return raw


def label_ok(card) -> bool:
    '''표시한 유형이 원문 주소의 기관과 맞는지 확인. 학습 자료는 앱 안의 주소'''
    if card['label'] != LABELS.get(card['source_type']):
        return False
    host = urlsplit(card['url'] or '').netloc
    if card['source_type'] == 'lesson':
        return host == ''
    return any(host == h or host.endswith('.' + h) for h in HOSTS[card['source_type']])


def run_one(row):
    from app.chat.llm import LLMUnavailable, get_llm
    from app.chat.retrieval import PgVectorRetriever
    from app.chat.service import _answer
    from app.config import get_settings
    from app.db import get_db

    llm, session = RecordingLLM(get_llm()), get_db()
    db = next(session)
    out = {k: row.get(k, '') for k in FIELDS}
    started = time.perf_counter()
    try:
        result = _answer(row['question'], [], 0, llm, PgVectorRetriever(db), get_settings().rag_min_score)
    except LLMUnavailable as exc:
        out.update(answer_type='error', note=str(exc))
        return out
    finally:
        session.close()
    out['seconds'] = round(time.perf_counter() - started, 1)
    out['answer_type'], out['answer'] = result.answer_type, result.answer
    out['sources'] = '\n'.join(f"[{c['label']}] {c['title']} ({c['published_at']}) {c['url']}" for c in result.sources)
    out['label_ok'] = '' if not result.sources else int(all(label_ok(c) for c in result.sources))
    out['evidence'] = '\n\n'.join(llm.evidence[n] for n in llm.citations if n in llm.evidence)
    if row['group'] in REFUSAL_TYPES:
        out['refused'] = int(result.answer_type in REFUSAL_TYPES[row['group']])
    else:
        out['gold_cited'] = int(row['source_key'] in {k.removesuffix(':table') for k in result.cited_keys}) if row['group'] != 'lesson' else ''
    return out


def main():
    parser = argparse.ArgumentParser(description='챗봇 성능 목표 측정')
    parser.add_argument('--out', required=True, help='질문·답변·출처 비교표 CSV 경로')
    parser.add_argument('--ids', help='쉼표로 구분한 질문 ID만 실행')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    with open(Path(__file__).with_name('rag_goal_questions.csv'), encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    if args.ids:
        rows = [r for r in rows if r['id'] in set(args.ids.split(','))]

    os.environ['PGOPTIONS'] = '-c default_transaction_read_only=on'
    load_env()
    from app.db import get_engine
    get_engine()  # 스레드가 동시에 엔진을 만들지 않게 먼저 생성
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run_one, rows))

    with open(args.out, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(results)
    sys.stdout.reconfigure(encoding='utf-8')
    refusal = [r for r in results if r['refused'] != '']
    labelled = [r for r in results if r['label_ok'] != '']
    print(f"거절 {sum(r['refused'] for r in refusal)}/{len(refusal)}, 출처 유형 {sum(r['label_ok'] for r in labelled)}/{len(labelled)},"
          f" 오류 {sum(r['answer_type'] == 'error' for r in results)}")
    for r in results:
        print(r['id'], r['answer_type'], f"거절={r['refused']} 출처={r['label_ok']} 표본인용={r['gold_cited']} {r['seconds']}초", r['note'])


if __name__ == '__main__':
    main()
