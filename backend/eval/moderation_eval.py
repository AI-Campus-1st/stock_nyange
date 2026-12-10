'''커뮤니티 판별 정확도 측정 (F-49): 고정 예시 세트를 N회 판별해 유형별 정답률 집계

- 예시 세트: 같은 폴더 `moderation_cases.csv` (id, expected, kind, stock, title, body)
  - expected: ok / advice / spam / abuse / privacy. 유형별 20건 (8건은 판별이 분명한 문장, 12건은 경계 사례)
  - kind: post(제목·본문·종목명 전송) / comment(본문만 전송)
- 서비스와 같은 판별 함수(app.moderation.judge)와 같은 시간 초과(LLM_MODERATION_TIMEOUT_SECONDS, 기본 5초) 사용
  - 시간 초과·오류로 금칙어 판단이 된 건은 'LLM 실패'로 따로 셈
- 금칙어만 썼을 때(LLM 실패 대비)의 결과도 함께 출력 (API 호출 없음)
- 실제 OpenAI를 호출하므로 비용 발생 (1회당 예시 수만큼 호출). DB는 쓰지 않음
- 실행: 저장소 루트에서 `backend/.venv/Scripts/python backend/eval/moderation_eval.py --runs 3`
  - 모델은 `.env`의 `LLM_CHAT_MODEL`. `--model`로 바꿀 수 있음
'''

import argparse
import collections
import csv
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from chat_eval import load_env  # noqa: E402


def load_cases():
    with open(Path(__file__).with_name('moderation_cases.csv'), encoding='utf-8') as f:
        return list(csv.DictReader(f))


def run_case(llm, case):
    from app.moderation import judge
    if case['kind'] == 'comment':
        return judge(llm, case['body'])
    return judge(llm, case['body'], title=case['title'], stock_name=case['stock'] or None)


def report(title, results):
    '''results: [(case, verdict, method)]'''
    by_label = collections.defaultdict(lambda: [0, 0])
    wrong = collections.Counter()
    for case, verdict, _ in results:
        by_label[case['expected']][1] += 1
        if verdict == case['expected']:
            by_label[case['expected']][0] += 1
        else:
            wrong[(case['id'], case['expected'], verdict)] += 1
    hit = sum(h for h, _ in by_label.values())
    total = sum(n for _, n in by_label.values())
    # 기획안 2-10 목표: 위반 글 숨김 재현율 90% 이상, 정상 글 오숨김 10% 이하 (유형이 달라도 숨겼으면 재현으로 셈)
    bad = [v for c, v, _ in results if c['expected'] != 'ok']
    good = [v for c, v, _ in results if c['expected'] == 'ok']
    recall = sum(v not in ('ok', 'pending') for v in bad) / len(bad)
    false_hide = sum(v not in ('ok', 'pending') for v in good) / len(good)
    print(f'\n## {title}: 유형 일치 {hit}/{total} ({hit / total:.0%}), 위반 숨김 재현율 {recall:.0%}, '
          f'정상 오숨김 {false_hide:.0%}')
    for label, (h, n) in sorted(by_label.items()):
        print(f'- {label}: {h}/{n}')
    failed = sum(1 for _, _, method in results if method == 'keyword')
    if failed:
        print(f'- LLM 실패로 금칙어 판단: {failed}건')
    for (case_id, expected, verdict), count in sorted(wrong.items()):
        print(f'  오답 {case_id}: 기대 {expected}, 판별 {verdict} ({count}회)')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', type=int, default=1)
    parser.add_argument('--model')
    args = parser.parse_args()
    load_env()
    if args.model:
        os.environ['LLM_CHAT_MODEL'] = args.model

    from app.config import get_settings
    from app.moderation import get_moderation_llm, keyword_verdict, rules
    cases = load_cases()
    print(f'모델 {get_settings().llm_chat_model or "없음"}, 프롬프트 {rules().prompt_version}, '
          f'예시 {len(cases)}건 × {args.runs}회')

    # 금칙어에 걸리지 않으면 pending(게시)이므로 ok로 셈
    report('금칙어만', [(c, keyword_verdict('\n'.join(filter(None, [c['title'], c['body']]))).replace('pending', 'ok'),
                       'keyword-only') for c in cases])
    llm = get_moderation_llm()
    if llm is None:
        sys.exit('OPENAI_API_KEY 또는 LLM_CHAT_MODEL이 없음 (--model로 지정 가능)')
    results = []
    for _ in range(args.runs):
        for case in cases:
            v = run_case(llm, case)
            results.append((case, v.verdict, v.method))
    report('LLM 판별', results)


if __name__ == '__main__':
    main()
