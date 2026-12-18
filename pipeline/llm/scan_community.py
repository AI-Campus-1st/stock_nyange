'''커뮤니티 글·댓글 주기 DB 스캔 재판별 (심화 F-48·F-49, 배치 `scan_community`)

- 대상과 우선순위 (docs/tech_spec.md 6-8)
  - ① 판별 대기(status = 'pending')
  - ② 마지막 판별 이후 신고 접수(last_reported_at > moderated_at)
  - ③ 마지막 판별이 현재 프롬프트 버전의 LLM 판별이 아님 (이전 버전, 금칙어 판단, 판별 기록 없음)
  - 게시 중(visible, pending)인 행만. 관리자 확인 대기(held, flagged)와 관리자가 숨긴 행(hidden)은 관리자 결정을 덮어쓰지 않도록 제외
  - 한 번에 글·댓글 각각 최대 BATCH_LIMIT건(합계 500건), 같은 순위면 최근 것부터. 남은 대상은 다음 실행에서 처리
- 판별 입력·응답은 backend/app/moderation.py와 같음
  - 프롬프트·판별 유형·버전: shared/community_moderation.json
  - 글은 제목·본문·지정 종목명, 댓글은 본문만 보냄 (닉네임·user_id 제외, tech_spec 8-2)
- 결과 반영: ok·투자 권유면 visible(권유는 기록만 남겨 관리자 이상탐지로 모니터링), 홍보면 held(보류), 욕설·개인정보면 flagged(게시 + 관리자 알림)
  - 욕설·개인정보는 응답 mask 중 글에 있는 문구를 masked_spans에 저장(응답에서 *로 가림). 하나도 없으면 held(보류)
  - backend/app/moderation.py Verdict.status와 같은 규칙. community_moderations에 trigger_type = 'scan' 1행
  - 판별하는 동안 작성자가 고쳤거나 지웠으면(updated_at이 바뀌거나 행이 없음) 반영하지 않음. 수정 때 이미 다시 판별함
  - 댓글이 게시 중 ↔ 보류·숨김으로 바뀌면 글의 comment_count 조정 (backend와 같은 규칙: 보류·숨긴 댓글은 세지 않음)
  - 건마다 커밋해 중간에 멈춰도 앞의 결과는 남음
- LLM 실패나 잘못된 응답은 그 건만 건너뜀(다음 스캔에서 다시 판별)
  - 실패가 1건이라도 있으면 마지막에 예외로 올려 pipeline_runs에 실패로 기록
- 모델: `.env`의 `LLM_CHAT_MODEL`
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/llm/scan_community.py`
  - 운영은 run_all.py의 community 일정(30분 간격 cron, pipeline/crontab.example)
'''
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'collect'))

from load_raw import ENV, ROOT, connect, log  # noqa: E402

RULES = json.loads((ROOT / 'shared' / 'community_moderation.json').read_text(encoding='utf-8'))
SYSTEM = '\n'.join(RULES['system'])
LABELS = set(RULES['labels'])
PROMPT_VERSION = RULES['prompt_version']
BATCH_LIMIT = 250  # 글·댓글 각각
MAX_TOKENS = 300
REASON_CHARS = 200
STATUS = {'ok': 'visible', 'advice': 'visible', 'spam': 'held'}  # 욕설·개인정보는 가릴 문구가 있으면 flagged, 없으면 held
SHOWN = ('visible', 'pending', 'flagged')  # 댓글 수에 세는 상태 (backend community.SHOWN과 같음)

# 대상 조건과 우선순위. 판별 기록이 없으면 moderated_at을 아주 옛날로 보고 신고 시각과 비교
PRIORITY = '''CASE WHEN t.status = 'pending' THEN 0
                   WHEN t.last_reported_at > COALESCE(t.moderated_at, '-infinity') THEN 1 ELSE 2 END'''
TARGET = f'''(t.status = 'pending' OR t.last_reported_at > COALESCE(t.moderated_at, '-infinity')
             OR t.prompt_version IS DISTINCT FROM %(version)s)
            AND t.status IN ('visible', 'pending')'''


def load_targets(conn):
    '''재판별 대상 (kind, id, payload, status, updated_at, post_id) 목록. 글 먼저, 그다음 댓글'''
    posts = conn.execute(
        f'''SELECT t.post_id, t.title, t.body, s.stock_name, t.status, t.updated_at
            FROM community_posts t
            LEFT JOIN stock_sectors s
              ON s.stock_code = t.stock_code AND s.base_date = (SELECT max(base_date) FROM stock_sectors)
            WHERE {TARGET}
            ORDER BY {PRIORITY}, t.created_at DESC
            LIMIT %(limit)s''', {'version': PROMPT_VERSION, 'limit': BATCH_LIMIT}).fetchall()
    comments = conn.execute(
        f'''SELECT t.comment_id, t.body, t.status, t.updated_at, t.post_id
            FROM community_comments t
            WHERE {TARGET}
            ORDER BY {PRIORITY}, t.created_at DESC
            LIMIT %(limit)s''', {'version': PROMPT_VERSION, 'limit': BATCH_LIMIT}).fetchall()
    return ([('post', pid, {'title': title, 'body': body, 'stock': stock}, status, updated, pid)
             for pid, title, body, stock, status, updated in posts]
            + [('comment', cid, {'body': body}, status, updated, pid)
               for cid, body, status, updated, pid in comments])


def status_of(verdict, mask):
    '''backend/app/moderation.py Verdict.status와 같은 규칙'''
    return STATUS.get(verdict) or ('flagged' if mask else 'held')


def found_spans(mask, payload):
    '''가릴 문구 중 제목·본문에 그대로 있는 것만 (backend/app/moderation.py found_spans와 같음)'''
    if not isinstance(mask, list):
        return ()
    text = '\n'.join(filter(None, (payload.get('title'), payload.get('body'))))
    spans = {m.strip() for m in mask if isinstance(m, str) and m.strip() and m.strip() in text}
    return tuple(sorted(spans, key=len, reverse=True))


def judge(client, model, payload):
    '''(verdict, reason, mask). 실패나 잘못된 응답이면 ValueError (OpenAI 오류는 그대로 올림)'''
    response = client.chat.completions.create(
        model=model,
        messages=[{'role': 'system', 'content': SYSTEM},
                  {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}],
        response_format={'type': 'json_object'},
        max_completion_tokens=MAX_TOKENS,
    )
    raw = json.loads(response.choices[0].message.content or '{}')
    verdict = raw.get('verdict') if isinstance(raw, dict) else None
    if verdict not in LABELS:
        raise ValueError(f'판별 유형이 아닌 응답: {verdict!r}')
    reason = raw.get('reason')
    mask = found_spans(raw.get('mask'), payload) if verdict not in STATUS else ()
    return verdict, (reason.strip()[:REASON_CHARS] if isinstance(reason, str) else '') or None, mask


def apply(conn, kind, row_id, verdict, reason, model, old_status, updated_at, post_id, mask=()):
    '''판별 결과 반영. 그 사이 수정·삭제됐으면 False'''
    table, key = ('community_posts', 'post_id') if kind == 'post' else ('community_comments', 'comment_id')
    status = status_of(verdict, mask)
    changed = conn.execute(
        f'''UPDATE {table} SET status = %s, hidden_reason = %s, masked_spans = %s::jsonb, moderated_at = now(), prompt_version = %s
            WHERE {key} = %s AND updated_at = %s''',
        (status, None if status == 'visible' else verdict, json.dumps(list(mask), ensure_ascii=False) if mask else None,
         PROMPT_VERSION, row_id, updated_at)).rowcount
    if not changed:
        return False
    conn.execute(
        f'''INSERT INTO community_moderations ({key}, trigger_type, method, verdict, reason, model, prompt_version)
            VALUES (%s, 'scan', 'llm', %s, %s, %s, %s)''', (row_id, verdict, reason, model, PROMPT_VERSION))
    if kind == 'comment':
        delta = (status in SHOWN) - (old_status in SHOWN)
        if delta:
            conn.execute('UPDATE community_posts SET comment_count = comment_count + %s WHERE post_id = %s',
                         (delta, post_id))
    return True


def run(client=None):
    model = ENV.get('LLM_CHAT_MODEL') or os.getenv('LLM_CHAT_MODEL')
    with connect() as conn:
        targets = load_targets(conn)
        conn.commit()
        if not targets:
            log('재판별 대상 없음')
            return
        if client is None:
            api_key = ENV.get('OPENAI_API_KEY') or os.getenv('OPENAI_API_KEY')
            if not api_key or not model:
                raise RuntimeError('.env에 OPENAI_API_KEY 또는 LLM_CHAT_MODEL이 없음')
            from openai import OpenAI
            client = OpenAI(api_key=api_key, timeout=30, max_retries=2)
        counts = {'done': 0, 'skipped': 0, 'failed': 0, 'held': 0, 'flagged': 0, 'advice': 0}
        for kind, row_id, payload, old_status, updated_at, post_id in targets:
            try:
                verdict, reason, mask = judge(client, model, payload)
            except Exception as exc:  # OpenAI 오류·JSON 오류·잘못된 유형 모두 그 건만 건너뜀
                counts['failed'] += 1
                log(f'{kind} {row_id} 판별 실패: {type(exc).__name__} {exc}')
                continue
            if apply(conn, kind, row_id, verdict, reason, model, old_status, updated_at, post_id, mask):
                counts['done'] += 1
                counts['held'] += status_of(verdict, mask) == 'held'
                counts['flagged'] += status_of(verdict, mask) == 'flagged'
                counts['advice'] += verdict == 'advice'
            else:
                counts['skipped'] += 1
            conn.commit()
    log(f"재판별 {counts['done']}건 (보류 {counts['held']}, 관리자 알림 {counts['flagged']}, 권유 게시 {counts['advice']}), 수정·삭제로 건너뜀 {counts['skipped']}, "
        f"실패 {counts['failed']} / 대상 {len(targets)}")
    if counts['failed']:
        raise RuntimeError(f"판별 실패 {counts['failed']}건. 다음 스캔에서 다시 판별")


if __name__ == '__main__':
    run()
