'''애널리스트 업계 분석 LLM 요약본 생성 (심화 F-54, 배치 `summarize_analyst`)

- 입력: 요약일로부터 최근 1개월(달력 기준, 경계일 포함) 안의 업종별 증권사별 최신 의견
  - 업종명, 증권사명, 업계 의견, 발표일, 리포트 제목만 보냄 (docs/tech_spec.md 8-2, 사용자 정보 없음)
  - 최근 1개월 안에 의견이 없는 업종은 넣지 않음. 넣을 업종이 없으면 LLM을 부르지 않음
- 출력: 전체 흐름 1문장 + 업종마다 1~2문장 → `mart_analyst_summaries`에 하루 1행 저장 (같은 날 다시 실행하면 덮어씀)
- 검사: 입력과 업종 목록이 다르거나 권유·목표주가·전망 단정 표현이 있으면 저장하지 않고 실패 처리
  - 실패해도 직전 요약본이 남아 화면은 그 요약본을 생성일과 함께 표시 (docs/tech_spec.md 6-11)
- 모델: `.env`의 `LLM_CHAT_MODEL`, 프롬프트 버전 `analyst-v1`
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/llm/analyst_summary.py`
'''
import calendar
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'collect'))

from psycopg.types.json import Jsonb  # noqa: E402

from load_raw import ENV, connect, log  # noqa: E402

PROMPT_VERSION = 'analyst-v1'
DISPLAY_MONTHS = 1  # backend/app/analyst.py DISPLAY_MONTHS와 같은 값
KST = timezone(timedelta(hours=9))
MAX_TOKENS = 2000
# 권유·목표주가·전망 단정 표현 (요약본 문장 규칙, docs/tech_spec.md 6-11)
BANNED = ['매수', '매도', '사세요', '파세요', '추천', '목표주가', '목표가', '투자하세요', '담으세요',
          '오를 것', '내릴 것', '상승할 것', '하락할 것', '수익을 낼', '유망']

SYSTEM = '''너는 증권사 리포트의 업종 의견을 초보 투자자에게 전하는 요약 작성자야.
입력은 최근 1개월 안에 증권사가 낸 업종별 최신 의견(비중확대·중립·비중축소)과 리포트 제목이야.
규칙:
- 증권사 의견을 옮겨 전하는 문장만 써. 예: "미래에셋증권은 반도체를 비중확대로 봤어요"
- 매수·매도 권유, 추천, 목표주가, 주가·업황이 오르거나 내릴 것이라는 단정은 쓰지 마
- 입력에 없는 업종·증권사·숫자·사실은 쓰지 마. 리포트 제목에 있는 내용만 참고해
- 해요체로 짧고 쉽게 써
- 입력의 모든 업종을 빠짐없이, 입력에 적힌 업종명 그대로 써
응답은 JSON 객체 하나:
{"overview": "전체 흐름 1문장", "sectors": [{"sector": "업종명", "text": "1~2문장"}]}'''


def months_before(day, months):
    '''달력 기준 months개월 전 같은 날. 그 날짜가 없으면 그 달의 마지막 날 (backend/app/analyst.py와 같은 규칙)'''
    total = day.year * 12 + day.month - 1 - months
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def load_inputs(conn, today):
    '''최근 1개월 안의 업종별 증권사별 최신 의견. [{'sector', 'opinions': [{broker, opinion, published_at, title}]}]'''
    start = months_before(today, DISPLAY_MONTHS)
    rows = conn.execute(
        '''SELECT DISTINCT ON (sector, broker) sector, broker, opinion, published_at, title
           FROM raw_analyst_opinions
           WHERE target_type = 'sector' AND published_at BETWEEN %s AND %s
           ORDER BY sector, broker, published_at DESC, post_id DESC''', (start, today)).fetchall()
    sectors = {}
    for sector, broker, opinion, published_at, title in rows:
        sectors.setdefault(sector, []).append(
            {'broker': broker, 'opinion': opinion, 'published_at': published_at.isoformat(), 'title': title})
    return start, [{'sector': s, 'opinions': o} for s, o in sectors.items()]


def check(result, inputs):
    '''LLM 응답을 검사해 화면에 보여 줄 요약본 문자열 반환. 규칙 위반이면 ValueError'''
    overview = result.get('overview')
    lines = result.get('sectors')
    if not isinstance(overview, str) or not overview.strip() or not isinstance(lines, list):
        raise ValueError('응답 형식 오류')
    by_sector = {}
    for line in lines:
        if not isinstance(line, dict) or not isinstance(line.get('text'), str) or not line['text'].strip():
            raise ValueError('업종 문장 형식 오류')
        by_sector[line.get('sector')] = line['text'].strip()
    expected = [item['sector'] for item in inputs]
    if set(by_sector) != set(expected):
        raise ValueError(f'업종 목록 불일치: {sorted(map(str, set(by_sector) ^ set(expected)))}')
    text = '\n'.join([overview.strip()] + [f'{sector}: {by_sector[sector]}' for sector in expected])
    banned = [word for word in BANNED if word in text]
    if banned:
        raise ValueError(f'금지 표현: {banned}')
    return text


def complete(client, model, inputs):
    response = client.chat.completions.create(
        model=model,
        messages=[{'role': 'system', 'content': SYSTEM},
                  {'role': 'user', 'content': json.dumps(inputs, ensure_ascii=False)}],
        response_format={'type': 'json_object'},
        max_completion_tokens=MAX_TOKENS,
    )
    return json.loads(response.choices[0].message.content or '{}')


def save(conn, today, start, text, inputs, model):
    conn.execute(
        '''INSERT INTO mart_analyst_summaries (summary_date, summary, sectors, source_start, llm_model, prompt_version)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (summary_date) DO UPDATE SET
               summary = EXCLUDED.summary, sectors = EXCLUDED.sectors, source_start = EXCLUDED.source_start,
               llm_model = EXCLUDED.llm_model, prompt_version = EXCLUDED.prompt_version, generated_at = now()''',
        (today, text, Jsonb([item['sector'] for item in inputs]), start, model, PROMPT_VERSION))


def run(today=None, client=None):
    '''오늘 요약본 생성·저장. LLM 오류나 검사 실패는 예외로 올려 pipeline_runs에 실패로 기록 (직전 요약본은 유지)'''
    today = today or datetime.now(KST).date()
    model = ENV.get('LLM_CHAT_MODEL') or os.getenv('LLM_CHAT_MODEL')
    with connect() as conn:
        start, inputs = load_inputs(conn, today)
        if not inputs:
            log(f'{start} ~ {today} 업종 의견 없음. 요약본을 만들지 않음')
            return
        if client is None:
            api_key = ENV.get('OPENAI_API_KEY') or os.getenv('OPENAI_API_KEY')
            if not api_key or not model:
                raise RuntimeError('.env에 OPENAI_API_KEY 또는 LLM_CHAT_MODEL이 없음')
            from openai import OpenAI
            client = OpenAI(api_key=api_key, timeout=60, max_retries=3)
        text = check(complete(client, model, inputs), inputs)
        save(conn, today, start, text, inputs, model)
    log(f'요약본 저장: {today}, 업종 {len(inputs)}개')


if __name__ == '__main__':
    run()
