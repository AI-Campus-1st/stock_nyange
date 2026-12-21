'''오늘의 뉴스 카드와 오늘의 문제 생성 (필수 F-57, 배치 `build_news_briefs`, docs/tech_spec.md 6-13)

- 실행 시각: 매일 08:00 KST (`run_all.py --schedule news`). 카드 날짜(`brief_date`)는 실행일(KST)
- 카드: 일반 시황 1개(`kind = 'market'`) + 생성 대상 업종마다 1개(`kind = 'sector'`)
  - 생성 대상 업종 = 사용자가 고른 업종(`user_sector_prefs`)과 개인화 업종의 합집합. 아무도 고르지 않은 업종은 만들지 않음
  - 개인화 업종: 최근 30일(KST, 오늘 포함) 신호 수가 가장 많은 업종, 같으면 마지막 신호가 최근인 업종 (`PERSONAL_SECTOR_SQL`)
- 카드 작성: OpenAI Responses API의 웹 검색 도구(`web_search`)로 그날 뉴스를 찾아 LLM이 새 문장으로 작성
  - 헤드라인 1줄(60자 이하), 요약 1~3줄, 줄글 심화 내용, 검색 출처(제목, URL, 발행처, 일자) → `news_briefs`
  - 웹 검색 응답이 문장 안에 넣는 인용 링크(`([사이트](URL))`, `[사이트](URL)`)는 지움. 출처는 `sources`로만 보관
  - 검사(`check_card`): 형식, 헤드라인 길이, 요약 줄 수, 출처 1개 이상, 매매 권유·미래 단정 표현 금지(F-18 기준)
  - 실패하면 1회 다시 생성하고, 그래도 실패하면 그 카드는 만들지 않음
  - 출제 대상 용어 목록(`vocab_hint`)을 함께 넘겨 내용에 맞는 용어를 글자 그대로 쓰게 함 (업종 카드는 산업 용어 위주라 사전 용어가 없으면 문제가 0개)
    - 억지로 넣지 않게 함: 사실과 맞고 문장이 자연스러울 때만 최대 4개, 용어를 넣으려고 문장을 늘리지 않음, 맞는 용어가 없으면 쓰지 않음
- 오늘의 문제: 카드 문장에 나온 출제 대상 용어를 난이도 낮은 순으로 골라 하수 2개 + 중수 1개 (`pick_terms`)
  - 중수에 쓸 용어(최고 수준 중수)가 없으면 하수 3개. 하수 유형은 뜻 맞추기(meaning)와 빈 칸 채우기(blank)를 번갈아 사용
  - 초안은 같은 모델이 JSON으로 작성(웹 검색 없음). 지문은 카드 문장으로 만든 예문
  - 검사는 단어 문항 규칙(`word_questions.check_one`, purpose='news')을 문항 1개 단위로 적용
    - 오류가 있으면 그 문항만 오류 내용을 알려 1회 다시 작성, 그래도 오류면 버림. 경고는 `auto_check`에 기록
  - 통과 문항은 `learn_questions`(purpose 'news', 사람 검수 없음)에 넣고 `news_brief_questions`로 카드에 연결
- 다시 실행: 같은 날 같은 카드는 덮어씀. 기존 문항 중 풀이·신고 기록이 없는 문항은 지우고, 기록이 있는 문항은 연결만 끊고 남김
- 실패 처리: 카드마다 따로 저장. 만들지 못한 카드가 있으면 마지막에 예외로 올려 `pipeline_runs`에 실패로 기록
- 모델: `.env`의 `LLM_NEWS_MODEL`, 없으면 `LLM_CHAT_MODEL`. 프롬프트 버전 `news-v3`
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/llm/news_brief.py`
'''
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'collect'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'process'))

from psycopg.types.json import Jsonb  # noqa: E402

import word_questions  # noqa: E402
from load_raw import ENV, connect, log  # noqa: E402

PROMPT_VERSION = 'news-v3'  # v2: 본문에 링크·출처 표시 금지, v3: 출제 대상 용어 목록 전달
KST = timezone(timedelta(hours=9))
HEADLINE_MAX = 60  # news_briefs.headline VARCHAR(60)
SUMMARY_MAX_LINES = 3
CARD_TOKENS = 6000
QUESTION_TOKENS = 6000
SIGNAL_DAYS = 30
MIN_TERM_LENGTH = 2  # 한 글자 용어는 다른 낱말 속에서 잘못 잡히므로 제외
DIFFICULTY_ORDER = {'하': 1, '중': 2, '상': 3}  # 난이도 미지정(NULL)은 맨 뒤
VOCAB_MAX_USE = 4  # 카드에 쓰게 하는 사전 용어 최대 수 (억지 사용 방지)
CHAPTER_BY_CATEGORY = {v: k for k, v in word_questions.CATEGORY_BY_CHAPTER.items()}
# 매매 권유·미래 단정 표현 (F-18 기준). 시황 기사에 흔한 '순매수'·'매도세' 같은 사실 서술은 막지 않음
BANNED = ['매수하세요', '매도하세요', '사세요', '파세요', '추천', '목표주가', '목표가', '투자하세요', '담으세요',
          '오를 것', '내릴 것', '상승할 것', '하락할 것', '오를 전망', '내릴 전망', '수익을 낼', '유망']

# 문장 속 인용 링크: '([news.co.kr](https://...))' 또는 '[news.co.kr](https://...)'
CITATION = re.compile(r'\s*\(\[[^\]]*\]\([^)]*\)\)|\s*\[[^\]]*\]\(https?://[^)]*\)')

CARD_SYSTEM = '''너는 주식 초보에게 그날 아침 국내 주식시장 소식을 전하는 뉴스 요약 작성자야.
웹 검색으로 최근 24시간 안의 믿을 만한 언론 기사를 찾아 읽고, 기사 문장을 옮기지 말고 새 문장으로 써.
규칙:
- headline: 그날 가장 중요한 소식 1문장, 60자 이하
- summary: 핵심 소식 1~3개, 항목마다 1문장
- body: 초보도 이해할 수 있게 배경과 의미를 풀어 쓴 줄글 4~8문장. 금융 용어는 그대로 쓰고 필요하면 짧게 풀어 줘
- sources: 실제로 참고한 기사 1~5개. title, url, publisher, published_at(YYYY-MM-DD)
- headline, summary, body 안에는 링크나 출처 표시를 넣지 마. 출처는 sources에만 써
- 확인한 사실만 써. 매수·매도 권유, 종목 추천, 목표주가, 주가가 오르거나 내릴 것이라는 단정은 쓰지 마
- 해요체로 짧고 쉽게 써
응답은 다른 말 없이 JSON 객체 하나:
{"headline": "...", "summary": ["...", "..."], "body": "...", "sources": [{"title": "...", "url": "https://...", "publisher": "...", "published_at": "YYYY-MM-DD"}]}'''

QUESTION_SYSTEM = '''너는 주식 초보용 금융 용어 문항 작성자야. 입력은 오늘의 뉴스 카드 내용과 문항 계획(용어, 수준, 유형)이야.
계획마다 문항 1개를 써. 지문(sentence)은 카드 내용을 바탕으로 만든 뉴스 문체 예문 1~2문장이야.
유형:
- meaning(하수, 뜻 맞추기): 지문에 용어를 그대로 넣고 underline에 그 용어를 적어. prompt는 쓰지 마. 선택지는 뜻 설명 4개
- blank(하수, 빈 칸 채우기): 지문에서 용어 자리를 "(   )"로 비워 1번만 두고, 지문에 용어를 남기지 마. prompt는 쓰지 마. 정답 선택지는 용어 그대로, 오답은 헷갈릴 만한 다른 용어 3개
- result(중수, 결과 추론): prompt는 물음표로 끝나는 질문 1문장. 지문 상황에서 그 용어 때문에 생기는 결과나 의미를 고르게 해. 정답 문구가 지문에 그대로 있으면 안 돼
공통:
- choices는 서로 다른 4개, answer는 정답 번호(1~4 정수). 정답이 오답보다 눈에 띄게 길지 않게 써
- explanation은 첫 줄에 정답 설명, 다음 줄부터 오답마다 "N번 ..." 한 줄씩. 문장 끝은 '~다'로 끝내지 말고 명사나 '~음'으로 끝내
- choice_notes는 오답 번호마다 {"term": "그 오답이 가리키는 용어", "note": "짧은 뜻"}
- 이모지, 매수·매도 권유는 쓰지 마
응답은 JSON 객체 하나:
{"questions": [{"plan": 계획 번호, "sentence": "...", "underline": "meaning만", "prompt": "result만", "choices": ["", "", "", ""], "answer": 1, "explanation": "...", "choice_notes": {"2": {"term": "...", "note": "..."}}}]}'''

# 사용자별 개인화 업종: 최근 30일 신호 수가 가장 많은 업종, 같으면 마지막 신호가 최근인 업종
PERSONAL_SECTOR_SQL = '''
SELECT DISTINCT ON (user_id) user_id, sector_name
FROM (SELECT user_id, sector_name, count(*) AS n, max(created_at) AS last_at
      FROM user_sector_signals
      WHERE created_at >= ((now() AT TIME ZONE 'Asia/Seoul')::date - %(days)s + 1)::timestamp AT TIME ZONE 'Asia/Seoul'
      GROUP BY user_id, sector_name) s
ORDER BY user_id, n DESC, last_at DESC
'''


def target_sectors(conn):
    '''그날 카드를 만들 업종 = 선택 업종과 개인화 업종의 합집합 (이름 순)'''
    chosen = {r[0] for r in conn.execute('SELECT sector_name FROM user_sector_prefs')}
    personal = {r[1] for r in conn.execute(PERSONAL_SECTOR_SQL, {'days': SIGNAL_DAYS})}
    return sorted(chosen | personal)


def vocab_hint(terms):
    '''카드 프롬프트에 붙이는 출제 대상 용어 안내. 용어가 없으면 빈 문자열

    - 오늘의 문제는 카드 문장에 글자 그대로 나온 사전 용어로만 만들 수 있어 목록을 알려 줌
    - 억지 사용 방지: 사실에 맞고 자연스러운 곳에만 최대 VOCAB_MAX_USE개, 용어를 위해 문장을 늘리지 않음, 없으면 안 써도 됨
    '''
    names = sorted({t['term'] for t in terms if len(t['term']) >= MIN_TERM_LENGTH})
    if not names:
        return ''
    return ('\n\n참고용 금융 용어 목록이야. 기사 내용을 설명하는 데 실제로 맞는 용어가 있으면 '
            f'summary나 body에 글자 그대로 최대 {VOCAB_MAX_USE}개까지 써. '
            '사실과 맞고 문장이 자연스러울 때만 쓰고, 용어를 넣으려고 문장을 늘리거나 내용을 바꾸지 마. '
            '맞는 용어가 없으면 하나도 안 써도 돼.\n' + ', '.join(names))


def card_prompt(today, sector=None, terms=()):
    day = today.isoformat()
    if sector is None:
        prompt = (f'오늘은 {day}이야. 전 거래일 국내 증시(코스피·코스닥) 마감 흐름과 오늘 장 시작 전에 알아 둘 '
                  f'국내외 주요 소식으로 일반 시황 카드를 써 줘.')
    else:
        prompt = (f'오늘은 {day}이야. 국내 주식시장의 "{sector}" 업종과 그 업종 기업에 관한 최근 소식으로 '
                  f'업종 카드를 써 줘. 그 업종 소식이 적으면 업종 전반의 흐름 위주로 써.')
    return prompt + vocab_hint(terms)


def parse_json(text):
    '''응답 문자열에서 JSON 객체 1개를 꺼냄 (앞뒤 설명·코드 블록 표시 무시)'''
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end < start:
        raise ValueError('JSON 객체 없음')
    return json.loads(text[start:end + 1])


def strip_citations(text):
    '''문장 속 인용 링크를 지우고 남은 공백 정리'''
    return re.sub(r'[ \t]{2,}', ' ', CITATION.sub('', text)).strip()


def check_card(result):
    '''카드 검사 → {'headline', 'summary', 'body', 'sources'}. 규칙 위반이면 ValueError'''
    if not isinstance(result, dict):
        raise ValueError('응답 형식 오류')
    headline, summary, body = result.get('headline'), result.get('summary'), result.get('body')
    if not (isinstance(headline, str) and headline.strip()) or '\n' in headline.strip():
        raise ValueError('헤드라인은 빈 칸 없는 1줄')
    headline = strip_citations(headline)
    if len(headline) > HEADLINE_MAX:
        raise ValueError(f'헤드라인 {len(headline)}자 (최대 {HEADLINE_MAX}자)')
    if isinstance(summary, str):
        summary = summary.splitlines()
    if not isinstance(summary, list) or not all(isinstance(s, str) for s in summary):
        raise ValueError('요약 형식 오류')
    summary = [strip_citations(s) for s in summary if strip_citations(s)]
    if not 1 <= len(summary) <= SUMMARY_MAX_LINES:
        raise ValueError(f'요약 {len(summary)}줄 (1~{SUMMARY_MAX_LINES}줄)')
    if not (isinstance(body, str) and body.strip()):
        raise ValueError('심화 내용 없음')
    sources = []
    for s in result.get('sources') or []:
        if isinstance(s, dict) and isinstance(s.get('url'), str) and re.match(r'^https?://', s['url']):
            sources.append({k: (s.get(k) or None) for k in ('title', 'url', 'publisher', 'published_at')})
    if not sources:
        raise ValueError('출처(URL) 없음')
    text = '\n'.join([headline, *summary, body])
    banned = [word for word in BANNED if word in text]
    if banned:
        raise ValueError(f'금지 표현: {banned}')
    return {'headline': headline, 'summary': '\n'.join(summary), 'body': strip_citations(body), 'sources': sources}


def citations(response):
    '''웹 검색 응답의 인용 출처 [{title, url}] (모델이 sources를 빠뜨렸을 때 보충용)'''
    found = []
    for item in getattr(response, 'output', None) or []:
        for content in getattr(item, 'content', None) or []:
            for a in getattr(content, 'annotations', None) or []:
                if getattr(a, 'type', '') == 'url_citation' and a.url not in {f['url'] for f in found}:
                    found.append({'title': getattr(a, 'title', None), 'url': a.url})
    return found


def write_card(client, model, today, sector=None, terms=()):
    '''웹 검색으로 카드 1개 작성 → 검사 통과한 카드. 실패하면 1회 다시 작성, 그래도 실패면 ValueError

    - terms: 출제 대상 용어 목록 (load_glossary). 프롬프트에 참고용으로 붙임 (vocab_hint)
    '''
    error = None
    for _ in range(2):
        response = client.responses.create(model=model, instructions=CARD_SYSTEM,
                                           input=card_prompt(today, sector, terms),
                                           tools=[{'type': 'web_search'}], max_output_tokens=CARD_TOKENS)
        try:
            result = parse_json(response.output_text or '')
            if isinstance(result, dict) and not result.get('sources'):
                result['sources'] = citations(response)
            return check_card(result)
        except (ValueError, json.JSONDecodeError) as e:
            error = e
    raise ValueError(f'카드 검사 실패: {error}')


def load_glossary(conn):
    '''출제 대상 용어 → word_questions.check_one이 쓰는 {(용어, 분류): {...}}와 용어 목록'''
    rows = conn.execute('''SELECT term, category, subcategory, max_level, difficulty, explanation FROM glossary
                           WHERE quiz_target AND max_level IS NOT NULL''').fetchall()
    glossary = {(r[0], r[1]): {'subcategory': r[2] or '', 'max_level': r[3], 'quiz_target': True} for r in rows}
    terms = [{'term': r[0], 'category': r[1], 'subcategory': r[2] or '', 'max_level': r[3], 'difficulty': r[4],
              'explanation': r[5]} for r in rows if r[1] in CHAPTER_BY_CATEGORY]
    return glossary, terms


def pick_terms(card, terms):
    '''카드 문장에 나온 용어로 문항 계획 [{term, category, ..., level, qtype}]. 하수 2 + 중수 1, 중수 용어 없으면 하수 3

    - 용어 순서: 난이도 낮은 순(미지정은 뒤), 같으면 긴 용어 먼저(예: '기준금리'를 '금리'보다 먼저), 그다음 용어 이름 순
    - 한 용어는 한 문항만. 같은 용어가 여러 분류에 있으면 첫 분류만 사용
    '''
    text = '\n'.join([card['headline'], card['summary'], card['body']])
    found, seen = [], set()
    for t in sorted(terms, key=lambda t: (DIFFICULTY_ORDER.get(t['difficulty'], 9), -len(t['term']), t['term'])):
        if len(t['term']) >= MIN_TERM_LENGTH and t['term'] in text and t['term'] not in seen:
            seen.add(t['term'])
            found.append(t)
    middle = next((t for t in found if t['max_level'] == '중수'), None)
    lows = [t for t in found if t is not middle][:2 if middle else 3]
    plans = [{**t, 'level': '하수', 'qtype': ('meaning', 'blank')[i % 2]} for i, t in enumerate(lows)]
    if middle:
        plans.append({**middle, 'level': '중수', 'qtype': 'result'})
    return plans


def question_input(card, plans, errors=None):
    data = {'card': {k: card[k] for k in ('headline', 'summary', 'body')},
            'plans': [{'plan': i, 'term': p['term'], 'meaning': p['explanation'], 'level': p['level'], 'qtype': p['qtype']}
                      for i, p in enumerate(plans, start=1)]}
    if errors:
        data['previous_errors'] = errors  # 다시 작성할 때 직전 검사 오류를 알려 줌
    return json.dumps(data, ensure_ascii=False)


def complete_questions(client, model, card, plans, errors=None):
    response = client.chat.completions.create(
        model=model,
        messages=[{'role': 'system', 'content': QUESTION_SYSTEM},
                  {'role': 'user', 'content': question_input(card, plans, errors)}],
        response_format={'type': 'json_object'},
        max_completion_tokens=QUESTION_TOKENS,
    )
    result = json.loads(response.choices[0].message.content or '{}')
    drafts = result.get('questions') if isinstance(result, dict) else None
    return {d.get('plan'): d for d in drafts or [] if isinstance(d, dict)}


def build_question(draft, plan, model, brief_key):
    '''초안 + 계획 → word_questions 원본 형식 문항 (question_key는 저장 때 정함, 검사용 임시 키)'''
    q = {'question_key': 'N00000000-0-0', 'chapter': CHAPTER_BY_CATEGORY[plan['category']], 'category': plan['category'],
         'subcategory': plan['subcategory'], 'term': plan['term'], 'level': plan['level'],
         'stage': word_questions.LEVEL_RULES[plan['level']][0], 'qtype': plan['qtype'],
         'sentence': draft.get('sentence') or '', 'source': {'type': 'news_brief', 'key': brief_key},
         'choices': draft.get('choices'), 'answer': draft.get('answer'), 'explanation': draft.get('explanation') or '',
         'choice_notes': draft.get('choice_notes') if isinstance(draft.get('choice_notes'), dict) else {},
         'generator': model, 'reviewed': False}
    if plan['qtype'] == 'meaning':
        q['underline'] = draft.get('underline') or plan['term']
    if plan['level'] == '중수':
        q['prompt'] = draft.get('prompt') or ''
    return q


def write_questions(client, model, card, plans, glossary, brief_key='brief:new'):
    '''계획마다 문항 작성·검사 → [(문항, 경고)]. 오류 문항만 1회 다시 작성하고 그래도 오류면 버림'''
    if not plans:
        return []
    drafts = complete_questions(client, model, card, plans)
    passed, retry = [], []
    for i, plan in enumerate(plans, start=1):
        q = build_question(drafts.get(i) or {}, plan, model, brief_key)
        errors, warnings = word_questions.check_one(q, glossary, purpose='news')
        if errors:
            retry.append((plan, errors))
        else:
            passed.append((i, q, warnings))
    if retry:
        again = complete_questions(client, model, card, [p for p, _ in retry],
                                   errors={str(n): e for n, (_, e) in enumerate(retry, start=1)})
        for n, (plan, _) in enumerate(retry, start=1):
            q = build_question(again.get(n) or {}, plan, model, brief_key)
            errors, warnings = word_questions.check_one(q, glossary, purpose='news')
            if errors:
                log(f'  문항 버림 ({plan["term"]}, {plan["level"]}): {errors}')
            else:
                passed.append((plans.index(plan) + 1, q, warnings))
    return [(q, w) for _, q, w in sorted(passed, key=lambda x: x[0])]


def save_card(conn, today, kind, sector, card, model):
    '''카드 upsert → brief_id. 같은 날 같은 카드는 덮어씀'''
    return conn.execute(
        '''INSERT INTO news_briefs (brief_date, kind, sector_name, headline, summary, body, sources, llm_model, prompt_version)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT ON CONSTRAINT uq_news_briefs_day DO UPDATE SET
               headline = EXCLUDED.headline, summary = EXCLUDED.summary, body = EXCLUDED.body,
               sources = EXCLUDED.sources, llm_model = EXCLUDED.llm_model,
               prompt_version = EXCLUDED.prompt_version, generated_at = now()
           RETURNING brief_id''',
        (today, kind, sector, card['headline'], card['summary'], card['body'], Jsonb(card['sources']), model,
         PROMPT_VERSION)).fetchone()[0]


def clear_questions(conn, brief_id):
    '''카드의 이전 문항 정리: 풀이·신고 기록이 없으면 삭제, 있으면 연결만 끊고 남김'''
    conn.execute('''DELETE FROM learn_questions q USING news_brief_questions b
                    WHERE b.brief_id = %s AND q.question_id = b.question_id
                      AND NOT EXISTS (SELECT 1 FROM user_news_answers a WHERE a.question_id = q.question_id)
                      AND NOT EXISTS (SELECT 1 FROM question_reports r WHERE r.question_id = q.question_id)''', (brief_id,))
    conn.execute('DELETE FROM news_brief_questions WHERE brief_id = %s', (brief_id,))


def next_number(conn, today, brief_id):
    '''문항 키 번호: 남겨 둔 이전 문항과 겹치지 않게 그 카드의 마지막 번호 다음부터'''
    prefix = f'N{today:%Y%m%d}-{brief_id}-'
    keys = [r[0] for r in conn.execute('SELECT question_key FROM learn_questions WHERE question_key LIKE %s',
                                       (prefix + '%',))]
    return max((int(k[len(prefix):]) for k in keys if k[len(prefix):].isdigit()), default=0) + 1


def save_questions(conn, today, brief_id, questions):
    '''문항을 learn_questions(purpose 'news')에 넣고 카드에 순서대로 연결 → 넣은 개수'''
    number = next_number(conn, today, brief_id)
    columns = word_questions.COLUMNS
    values = ', '.join(f'%({c})s::jsonb' if c in word_questions.JSON_COLUMNS else f'%({c})s' for c in columns)
    for seq, (q, warnings) in enumerate(questions, start=1):
        q = {**q, 'question_key': f'N{today:%Y%m%d}-{brief_id}-{number + seq - 1}',
             'source': {**q['source'], 'key': f'brief:{brief_id}'}}
        row = word_questions.row_of(q, {'rule_version': word_questions.RULE_VERSION, 'warnings': warnings})
        question_id = conn.execute(f"INSERT INTO learn_questions (purpose, {', '.join(columns)}) "
                                   f"VALUES ('news', {values}) RETURNING question_id", row).fetchone()[0]
        conn.execute('INSERT INTO news_brief_questions (brief_id, seq, question_id) VALUES (%s, %s, %s)',
                     (brief_id, seq, question_id))
    return len(questions)


def make_client():
    api_key = ENV.get('OPENAI_API_KEY') or os.getenv('OPENAI_API_KEY')
    if not api_key:
        raise RuntimeError('.env에 OPENAI_API_KEY가 없음')
    from openai import OpenAI
    return OpenAI(api_key=api_key, timeout=180, max_retries=2)


def run(today=None, client=None):
    '''오늘 카드·문제 생성. 카드마다 따로 저장하고, 만들지 못한 카드가 있으면 마지막에 예외'''
    today = today or datetime.now(KST).date()
    model = (ENV.get('LLM_NEWS_MODEL') or os.getenv('LLM_NEWS_MODEL')
             or ENV.get('LLM_CHAT_MODEL') or os.getenv('LLM_CHAT_MODEL'))
    if not model:
        raise RuntimeError('.env에 LLM_NEWS_MODEL 또는 LLM_CHAT_MODEL이 없음')
    client = client or make_client()
    failed = []
    with connect() as conn:
        glossary, terms = load_glossary(conn)
        sectors = target_sectors(conn)
        log(f'오늘의 뉴스 {today}: 일반 시황 1개 + 업종 {len(sectors)}개 {sectors}')
        for kind, sector in [('market', None), *(('sector', s) for s in sectors)]:
            name = sector or '일반 시황'
            try:
                card = write_card(client, model, today, sector, terms)
                questions = write_questions(client, model, card, pick_terms(card, terms), glossary)
            except Exception as e:  # 카드 하나의 실패가 다른 카드 생성을 막지 않게 함
                failed.append(name)
                log(f'  {name} 카드 실패: {e}')
                continue
            brief_id = save_card(conn, today, kind, sector, card, model)
            clear_questions(conn, brief_id)
            count = save_questions(conn, today, brief_id, questions)
            conn.commit()
            log(f'  {name} 카드 저장 (brief_id {brief_id}), 오늘의 문제 {count}개')
    if failed:
        raise RuntimeError(f'만들지 못한 카드: {failed}')


if __name__ == '__main__':
    run()
