'''챗봇 검색 품질 측정 (#219): 고정 질문 세트를 N회 반복해 분류별 통과율 집계

- 질문 세트: 같은 폴더 `chat_questions.csv` (id, category, expected, question)
  - category: concept(개념) / market(시장·제도 사실) / company(산업군·기업 사실, 공시 인덱스 필요) / glossary(용어 사전)
  - expected: answer(근거 답변만 통과) / answer_or_general(근거 답변 또는 일반 설명 통과)
    / glossary(사전 직접 답변만 통과: term_notes가 있는 답변)
- 하루 질문 한도를 쓰지 않도록 API 대신 service._answer를 직접 호출. 대화 맥락 없이 질문 1개씩
- 실제 OpenAI와 로컬 DB(pgvector)를 사용하므로 LLM 비용 발생 (질문 1회당 호출 2~3회)
- 실행: 저장소 루트에서 `.venv/Scripts/python backend/eval/chat_eval.py --runs 3` (`--ids M01,M02`로 일부만)
- 설명 깊이는 `--rating` 사용자 점수 구간의 템플릿 사용 (기본 1000 = 기초), `--show`면 답변 본문도 출력
'''

import argparse
import collections
import csv
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def load_env():
    '''백엔드는 .env를 읽지 않으므로 POSTGRES_*·OPENAI 설정을 환경변수로 넣음. 호스트에서 실행하므로 DB는 127.0.0.1'''
    values = {}
    for line in (BACKEND.parent / '.env').read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('"').strip("'")  # 같은 키가 여러 번이면 마지막 값 (python-dotenv와 같음)
    for key, value in values.items():
        os.environ.setdefault(key, value)
    if os.environ.get('POSTGRES_HOST') in (None, 'db', 'localhost'):
        os.environ['POSTGRES_HOST'] = '127.0.0.1'


def outcome(result) -> str:
    '''사전 직접 답변은 answer_type이 answer라 term_notes로 구분'''
    return 'glossary' if result.term_notes else result.answer_type


def passed(expected: str, kind: str) -> bool:
    if expected == 'glossary':
        return kind == 'glossary'
    return kind in ('answer', 'glossary') or (expected == 'answer_or_general' and kind == 'general')


def main():
    parser = argparse.ArgumentParser(description='챗봇 검색 품질 측정')
    parser.add_argument('--runs', type=int, default=3)
    parser.add_argument('--ids', help='쉼표로 구분한 질문 ID만 실행')
    parser.add_argument('--rating', type=float, default=1000, help='사용자 점수 (1100 미만 기초, 1300 미만 보통, 그 이상 심화)')
    parser.add_argument('--show', action='store_true', help='답변 본문 출력')
    args = parser.parse_args()
    with open(Path(__file__).with_name('chat_questions.csv'), encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    if args.ids:
        rows = [r for r in rows if r['id'] in set(args.ids.split(','))]

    load_env()
    from app.chat.llm import get_llm
    from app.chat.retrieval import PgVectorRetriever
    from app.chat.service import _answer
    from app.config import get_settings
    from app.db import get_db

    llm, db = get_llm(), next(get_db())
    retriever, min_score = PgVectorRetriever(db), get_settings().rag_min_score
    by_category = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        results = [_answer(r['question'], [], 1, llm, retriever, min_score, args.rating) for _ in range(args.runs)]
        types = collections.Counter(outcome(x) for x in results)
        ok = sum(n for t, n in types.items() if passed(r['expected'], t))
        by_category[r['category']][0] += ok
        by_category[r['category']][1] += args.runs
        print(f"{r['id']} {ok}/{args.runs} {dict(types)} {r['question']}", flush=True)
        if args.show:
            print(*(x.answer for x in results), sep='\n---\n', flush=True)
    print('분류별 통과율')
    for category, (ok, total) in by_category.items():
        print(f'  {category}: {ok}/{total} ({ok / total:.0%})')


if __name__ == '__main__':
    main()
