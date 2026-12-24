'''관리자 웹 DB 접속과 조회·변경 SQL

- 접속: 환경변수(.env) POSTGRES_*. 컨테이너 안에서는 POSTGRES_HOST=db, 호스트에서 직접 실행하면 127.0.0.1로 바꿔 접속
  (migrations/env.py와 같은 규칙)
- 모든 변경 함수는 감사 기록(admin_audit_logs)을 같은 트랜잭션에서 남기고 commit
- 화면에서 받은 값은 모두 SQL 파라미터(%s)로 넘김 (문자열 이어 붙이기 금지)
'''
import os
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import news, security
from .signals import NEWS_LOOKBACK_DAYS

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / '.env')  # 저장소에서 직접 실행할 때만 해당, 이미 있는 환경변수가 우선
except ImportError:
    pass

RESCAN_NOTE = '관리자 재판별 요청'


def _host():
    host = os.getenv('POSTGRES_HOST') or '127.0.0.1'
    if host == 'localhost':
        return '127.0.0.1'
    if host == 'db':
        try:
            socket.gethostbyname(host)
        except OSError:
            return '127.0.0.1'
    return host


def connect():
    return psycopg.connect(host=_host(), port=os.getenv('POSTGRES_PORT') or 5432, dbname=os.getenv('POSTGRES_DB') or 'finance',
                           user=os.getenv('POSTGRES_USER', ''), password=os.getenv('POSTGRES_PASSWORD', ''),
                           connect_timeout=10, row_factory=dict_row)


def now_utc():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 감사 기록, 관리자 계정
# ---------------------------------------------------------------------------


def audit(conn, admin, action, target_type=None, target_id=None, detail=None):
    '''admin: {'admin_id', 'username'} 또는 로그인 실패처럼 아이디만 있는 dict'''
    conn.execute(
        'INSERT INTO admin_audit_logs (admin_id, username, action, target_type, target_id, detail) VALUES (%s, %s, %s, %s, %s, %s)',
        (admin.get('admin_id'), admin['username'], action, target_type, None if target_id is None else str(target_id),
         Jsonb(detail or {})))


def login_lock_remaining(conn, username):
    '''남은 잠금 시간(timedelta), 잠기지 않았으면 None (계산은 security.lock_remaining)

    - 마지막 성공 로그인 이후의 실패만 봄
    - 판단 기간 + 잠금 시간(30분) 안의 실패면 충분: 그보다 오래된 실패로 시작한 잠금은 이미 끝남
    - 현재 시각도 DB의 now()를 써서 기록 시각(created_at)과 같은 시계로 비교
    '''
    minutes = security.LOGIN_FAIL_WINDOW_MINUTES + security.LOGIN_LOCK_MINUTES
    rows = conn.execute(
        '''SELECT created_at FROM admin_audit_logs
           WHERE username = %s AND action = 'login_failed' AND created_at > now() - make_interval(mins => %s)
             AND created_at > COALESCE((SELECT max(created_at) FROM admin_audit_logs WHERE username = %s AND action = 'login'),
                                      '-infinity')
           ORDER BY created_at''', (username, minutes, username)).fetchall()
    now = conn.execute('SELECT now() AS now').fetchone()['now']
    return security.lock_remaining([r['created_at'] for r in rows], now)


USERNAME_MAX = 30  # admin_users.username, admin_audit_logs.username 열 길이 (VARCHAR(30))


def login(conn, username, password):
    '''성공하면 관리자 dict, 실패하면 (None, 사유). 실패·성공 모두 감사 기록

    - 아이디가 USERNAME_MAX자를 넘으면 그런 관리자는 없으므로 실패. 앞 USERNAME_MAX자를 잠금 확인·실패 기록 키로 사용
      (그대로 기록하면 열 길이를 넘어 INSERT 오류)
    '''
    username = (username or '').strip()
    too_long = len(username) > USERNAME_MAX
    key = username[:USERNAME_MAX]
    remaining = login_lock_remaining(conn, key)
    if remaining:
        return None, security.lock_message(remaining)
    row = None if too_long else conn.execute(
        'SELECT admin_id, username, display_name, password_hash, is_active FROM admin_users WHERE username = %s',
        (username,)).fetchone()
    if row is None or not row['is_active'] or not security.verify_password(row['password_hash'], password or ''):
        audit(conn, {'username': key or '(빈 아이디)'}, 'login_failed', detail={'username_too_long': True} if too_long else None)
        conn.commit()
        return None, '아이디 또는 비밀번호가 맞지 않아요'
    conn.execute('UPDATE admin_users SET last_login_at = now() WHERE admin_id = %s', (row['admin_id'],))
    admin = {'admin_id': row['admin_id'], 'username': row['username'], 'display_name': row['display_name']}
    audit(conn, admin, 'login')
    conn.commit()
    return admin, None


def admin_state(conn, admin_id):
    '''로그인 유지 확인용 관리자 계정 상태 {'is_active', 'password_hash'}. 계정이 없으면 None
    - 화면을 다시 그릴 때마다 호출해 비활성화·비밀번호 변경을 반영 (app.py)
    '''
    return conn.execute('SELECT is_active, password_hash FROM admin_users WHERE admin_id = %s', (admin_id,)).fetchone()


def create_admin(conn, username, display_name, password):
    row = conn.execute('INSERT INTO admin_users (username, display_name, password_hash) VALUES (%s, %s, %s) RETURNING admin_id',
                       (username, display_name, security.hash_password(password))).fetchone()
    audit(conn, {'admin_id': row['admin_id'], 'username': username}, 'admin_create', 'admin', row['admin_id'], {'via': 'cli'})
    conn.commit()
    return row['admin_id']


def change_admin_password(conn, admin, current, new):
    '''비밀번호 변경. 성공하면 None, 실패하면 오류 문구
    - 다른 브라우저에 열려 있던 같은 관리자의 화면은 다음 갱신 때 로그아웃 (app.py가 비밀번호 해시 변경을 확인)
    - 현재 비밀번호와 같은 값은 거절 (회원 앱 비밀번호 변경의 SAME_PASSWORD와 같은 규칙)
    '''
    row = conn.execute('SELECT password_hash FROM admin_users WHERE admin_id = %s', (admin['admin_id'],)).fetchone()
    if row is None or not security.verify_password(row['password_hash'], current):
        return '현재 비밀번호가 맞지 않아요'
    if new == current:
        return '현재 비밀번호와 다른 비밀번호로 정해 주세요'
    conn.execute('UPDATE admin_users SET password_hash = %s WHERE admin_id = %s', (security.hash_password(new), admin['admin_id']))
    audit(conn, admin, 'admin_password_change', 'admin', admin['admin_id'])
    conn.commit()
    return None


def list_audit_logs(conn, limit=200, action=None):
    sql = 'SELECT created_at, username, action, target_type, target_id, detail FROM admin_audit_logs'
    params = []
    if action:
        sql += ' WHERE action = %s'
        params.append(action)
    sql += ' ORDER BY created_at DESC LIMIT %s'
    params.append(limit)
    return conn.execute(sql, params).fetchall()


def dashboard_counts(conn):
    return conn.execute(
        '''SELECT (SELECT count(*) FROM users) AS users,
                  (SELECT count(*) FROM users WHERE status = 'suspended') AS suspended,
                  (SELECT count(*) FROM users WHERE must_change_password) AS temp_password,
                  (SELECT count(*) FROM glossary) AS glossary,
                  (SELECT count(*) FROM community_posts WHERE created_at > now() - interval '7 days') AS posts_7d,
                  (SELECT count(*) FROM community_reports WHERE created_at > now() - interval '7 days') AS reports_7d,
                  (SELECT count(*) FROM community_restrictions
                    WHERE revoked_at IS NULL AND (ends_at IS NULL OR ends_at > now())) AS active_restrictions,
                  (SELECT count(*) FROM bug_reports WHERE status = 'new') AS new_bugs,
                  (SELECT count(*) FROM question_reports WHERE status = 'new') AS new_question_reports,
                  (SELECT count(*) FROM learn_questions q WHERE q.paused
                    AND EXISTS (SELECT 1 FROM question_reports r WHERE r.question_id = q.question_id)) AS paused_questions''').fetchone()


def pipeline_status(conn):
    '''파이프라인 단계별 마지막 실행 상태와 마지막 성공 시각 (pipeline_runs)'''
    return conn.execute(
        '''SELECT DISTINCT ON (step) step, schedule, status AS last_status, started_at AS last_started_at, error AS last_error,
                  (SELECT max(finished_at) FROM pipeline_runs s WHERE s.step = r.step AND s.status = 'success') AS last_success_at
           FROM pipeline_runs r ORDER BY step, started_at DESC''').fetchall()


def price_base_date(conn):
    '''앱 데이터 기준일: KRX 일별 시세의 마지막 거래일'''
    return conn.execute('SELECT max(trade_date) AS d FROM raw_prices WHERE source = %s', ('krx',)).fetchone()['d']


# ---------------------------------------------------------------------------
# 용어 사전
# ---------------------------------------------------------------------------

GLOSSARY_COLUMNS = 'term, category, subcategory, english, explanation, source_hint, frequency, max_level, has_challenge, source, quiz_target, difficulty, updated_at'


def list_glossary(conn, category=None, query=None, quiz_target=None, source=None):
    '''source는 출처 1곳. 여러 곳을 '; '로 병기한 용어도 그중 하나면 포함'''
    sql = f'SELECT {GLOSSARY_COLUMNS} FROM glossary WHERE TRUE'
    params = []
    if category:
        sql += ' AND category = %s'
        params.append(category)
    if query:
        sql += ' AND (term ILIKE %s OR english ILIKE %s OR explanation ILIKE %s)'
        params += [f'%{query}%'] * 3
    if quiz_target is not None:
        sql += ' AND quiz_target = %s'
        params.append(quiz_target)
    if source:
        sql += " AND %s = ANY(string_to_array(source, '; '))"
        params.append(source)
    return conn.execute(sql + ' ORDER BY category, subcategory NULLS LAST, term', params).fetchall()


def save_word(conn, admin, word, original_key=None):
    '''original_key가 없으면 추가(같은 (용어, 분류)가 있으면 오류), 있으면 그 행을 수정

    - 다른 분류에 있는 같은 용어와 용어 난이도가 다르면 오류 (load_raw.py glossary_rows가 읽지 못하는 CSV가 되지 않도록)
    '''
    other = conn.execute('''SELECT category, difficulty FROM glossary
                            WHERE term = %s AND category <> %s AND difficulty IS DISTINCT FROM %s''',
                         (word['term'], word['category'], word['difficulty'])).fetchone()
    if other:
        return (f'같은 용어는 모든 분류에서 출제 대상 여부와 용어 난이도가 같아야 해요 ({other["category"]}의 {word["term"]}: '
                f'난이도 {other["difficulty"] or "없음"}). 함께 바꾸려면 원본 CSV에서 고쳐 주세요')
    if original_key is None:
        exists = conn.execute('SELECT 1 FROM glossary WHERE term = %s AND category = %s', (word['term'], word['category'])).fetchone()
        if exists:
            return f'이미 있는 단어예요: {word["term"]} ({word["category"]})'
        conn.execute('''INSERT INTO glossary (term, category, subcategory, english, explanation, source_hint, frequency, source,
                                              quiz_target, difficulty, max_level)
                        VALUES (%(term)s, %(category)s, %(subcategory)s, %(english)s, %(explanation)s, %(source_hint)s, %(frequency)s,
                                %(source)s, %(quiz_target)s, %(difficulty)s, %(max_level)s)''',
                     word)
        audit(conn, admin, 'glossary_add', 'glossary', f'{word["term"]}|{word["category"]}', word)
    else:
        if (word['term'], word['category']) != tuple(original_key):
            return '용어와 분류(기본 키)는 수정할 수 없어요. 새 단어로 추가해 주세요'
        before = conn.execute(f'SELECT {GLOSSARY_COLUMNS} FROM glossary WHERE term = %s AND category = %s', original_key).fetchone()
        if before is None:
            return '수정할 단어를 찾지 못했어요'
        conn.execute('''UPDATE glossary SET subcategory = %(subcategory)s, english = %(english)s, explanation = %(explanation)s,
                        source_hint = %(source_hint)s, frequency = %(frequency)s, source = %(source)s,
                        quiz_target = %(quiz_target)s, difficulty = %(difficulty)s, max_level = %(max_level)s,
                        updated_at = now()
                        WHERE term = %(term)s AND category = %(category)s''', word)
        changed = {k: [before[k], word[k]] for k in ('subcategory', 'english', 'explanation', 'source_hint', 'frequency', 'source',
                                                     'quiz_target', 'difficulty', 'max_level')
                   if before[k] != word[k]}
        audit(conn, admin, 'glossary_edit', 'glossary', f'{word["term"]}|{word["category"]}', changed)
    conn.commit()
    return None


# ---------------------------------------------------------------------------
# 뉴스 (빅카인즈 엑셀 업로드)
# ---------------------------------------------------------------------------


def news_status(conn):
    '''수집 뉴스 현황: 기사 수, 첫 기사·마지막 기사 날짜, 마지막 적재 시각'''
    return conn.execute('''SELECT count(*) AS total, min(news_date) AS first_date, max(news_date) AS last_date,
                                  max(collected_at) AS loaded_at FROM raw_news''').fetchone()


def save_news(conn, admin, rows, file_name):
    '''news.read_rows가 만든 행을 raw_news에 upsert하고 결과(새 기사 수, 갱신 기사 수, 기간) 반환

    - 임시 테이블에 COPY로 한 번에 넣은 뒤 raw_news로 옮김 (load_raw.py upsert와 같은 방식)
    - 이미 있는 뉴스 식별자는 새 파일 내용으로 갱신하므로 기간이 겹치는 파일을 올려도 중복 없음
    - 식별자 순서로 넣어, 두 관리자가 같은 기간을 동시에 올려도 서로의 행 잠금을 기다리다 멈추지 않게 함
    '''
    cols = ', '.join(news.COLUMNS)
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in news.COLUMNS if c != 'news_id')
    with conn.cursor() as cur:
        cur.execute('CREATE TEMP TABLE tmp_raw_news (LIKE raw_news INCLUDING DEFAULTS) ON COMMIT DROP')
        with cur.copy(f'COPY tmp_raw_news ({cols}) FROM STDIN') as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute('SELECT count(*) AS n FROM raw_news WHERE news_id IN (SELECT news_id FROM tmp_raw_news)')
        updated = cur.fetchone()['n']
        cur.execute(f'''INSERT INTO raw_news ({cols}) SELECT DISTINCT ON (news_id) {cols} FROM tmp_raw_news ORDER BY news_id
                        ON CONFLICT (news_id) DO UPDATE SET {updates}, collected_at = now()''')
        inserted = cur.rowcount - updated
    dates = [row[news.COLUMNS.index('news_date')] for row in rows]
    result = {'inserted': inserted, 'updated': updated, 'from': min(dates).isoformat(), 'to': max(dates).isoformat()}
    audit(conn, admin, 'news_upload', 'news', file_name, result)
    conn.commit()
    return result


# ---------------------------------------------------------------------------
# 회원 계정
# ---------------------------------------------------------------------------


def list_users(conn, query=None, status=None, limit=200):
    sql = '''SELECT u.user_id, u.nickname, u.created_at, u.status, u.must_change_password, u.temp_password_expires_at,
                    COALESCE(lp.lessons, 0) AS lessons_completed, COALESCE(cp.posts, 0) AS posts,
                    l.completed_on
             FROM users u
             LEFT JOIN (SELECT user_id, count(DISTINCT lesson_id) AS lessons FROM user_lesson_progress WHERE completed_at IS NOT NULL
                        GROUP BY user_id) lp ON lp.user_id = u.user_id
             LEFT JOIN (SELECT user_id, count(*) AS posts FROM community_posts GROUP BY user_id) cp ON cp.user_id = u.user_id
             LEFT JOIN user_learning l ON l.user_id = u.user_id
             WHERE TRUE'''
    params = []
    if query:
        sql += ' AND u.nickname ILIKE %s'
        params.append(f'%{query}%')
    if status:
        sql += ' AND u.status = %s'
        params.append(status)
    sql += ' ORDER BY u.created_at DESC LIMIT %s'
    params.append(limit)
    return conn.execute(sql, params).fetchall()


def set_user_status(conn, admin, user_id, status, reason):
    conn.execute('UPDATE users SET status = %s WHERE user_id = %s', (status, user_id))
    audit(conn, admin, 'user_suspend' if status == 'suspended' else 'user_activate', 'user', user_id, {'reason': reason})
    conn.commit()


def issue_temp_password(conn, admin, user_id, reason):
    '''임시 비밀번호 발급: 해시만 저장하고 원문과 만료 시각 반환 (원문은 감사 기록에도 남기지 않음)

    - 그 회원의 로그인 세션(sessions)을 모두 삭제. 다른 기기에 남은 세션도 임시 비밀번호로 다시 로그인해야 함
      (회원의 비밀번호 변경 API가 다른 세션을 지우는 것과 같은 이유. 분실 요청이 계정 도용 때문일 수 있음)
    - 감사 기록에 삭제한 세션 수 기록
    '''
    temp = security.generate_temp_password()
    expires = security.temp_password_expiry(now_utc())
    conn.execute('''UPDATE users SET password_hash = %s, must_change_password = TRUE, temp_password_expires_at = %s
                    WHERE user_id = %s''', (security.hash_password(temp), expires, user_id))
    sessions = conn.execute('DELETE FROM sessions WHERE user_id = %s', (user_id,)).rowcount
    audit(conn, admin, 'user_temp_password', 'user', user_id,
          {'reason': reason, 'expires_at': expires.isoformat(), 'sessions_deleted': sessions})
    conn.commit()
    return temp, expires


# ---------------------------------------------------------------------------
# 커뮤니티
# ---------------------------------------------------------------------------


def load_community(conn, days=30):
    '''선동 의심 점수 계산에 쓸 자료 (signals.score_all 입력 형식)'''
    since = now_utc() - timedelta(days=days)
    posts = conn.execute('''SELECT post_id, user_id, stock_code, title, body, status, hidden_reason, created_at
                            FROM community_posts WHERE created_at >= %s''', (since,)).fetchall()
    comments = conn.execute('''SELECT comment_id, post_id, user_id, body, status, hidden_reason, created_at
                               FROM community_comments WHERE created_at >= %s''', (since,)).fetchall()
    moderations = conn.execute('''SELECT post_id, comment_id, verdict, decided_at FROM community_moderations
                                  WHERE decided_at >= %s''', (since,)).fetchall()
    reports = conn.execute('SELECT post_id, comment_id, user_id, created_at FROM community_reports WHERE created_at >= %s',
                           (since,)).fetchall()
    likes = conn.execute('SELECT post_id, user_id, created_at FROM community_likes WHERE created_at >= %s', (since,)).fetchall()
    user_ids = sorted({p['user_id'] for p in posts} | {c['user_id'] for c in comments})
    users = conn.execute('SELECT user_id, nickname, created_at, status FROM users WHERE user_id = ANY(%s)', (user_ids,)).fetchall()
    # 커뮤니티 해금 후 학습한 날 수 (레슨 완료·도전 풀이·단어 복습, 한국 날짜, 해금일 다음 날부터)
    # 해금일 = 수료일과 2주·4주 연속 배지를 받은 날 중 이른 날 (app.badges.community_open과 같은 조건). 모르면 빠짐
    learning = {r['user_id']: r['n'] for r in conn.execute(
        '''WITH unlocked AS (
               SELECT ul.user_id, LEAST(ul.completed_on,
                      (SELECT min((b->>'earned_on')::date) FROM jsonb_array_elements(ul.badges) b
                       WHERE b->>'code' IN ('streak_2', 'streak_4'))) AS unlocked_on
               FROM user_learning ul WHERE ul.user_id = ANY(%(ids)s)),
           days AS (
               SELECT user_id, (completed_at AT TIME ZONE 'Asia/Seoul')::date AS day FROM user_lesson_progress
               WHERE completed_at IS NOT NULL AND user_id = ANY(%(ids)s)
               UNION ALL
               SELECT user_id, (answered_at AT TIME ZONE 'Asia/Seoul')::date FROM user_challenge_attempts
               WHERE user_id = ANY(%(ids)s)
               UNION ALL
               SELECT user_id, last_answered_on FROM user_words
               WHERE last_answered_on IS NOT NULL AND user_id = ANY(%(ids)s))
           SELECT u.user_id, count(DISTINCT d.day) AS n FROM unlocked u
           LEFT JOIN days d ON d.user_id = u.user_id AND d.day > u.unlocked_on
           WHERE u.unlocked_on IS NOT NULL GROUP BY u.user_id''', {'ids': user_ids}).fetchall()}
    codes = sorted({p['stock_code'] for p in posts if p['stock_code']})
    prices = {}
    if codes:
        rows = conn.execute('''SELECT stock_code, trade_date, max(close) AS close FROM raw_prices
                               WHERE stock_code = ANY(%s) AND trade_date >= %s GROUP BY stock_code, trade_date
                               ORDER BY stock_code, trade_date''', (codes, (since - timedelta(days=120)).date())).fetchall()
        for r in rows:
            prices.setdefault(r['stock_code'], []).append((r['trade_date'], float(r['close'])))
    # 같은 문구 복사 판단에서 기사만 퍼 온 글을 가려내기 위한 수집 뉴스 (제목, 본문 첫 200자)
    news = conn.execute('SELECT title, body_head FROM raw_news WHERE news_date >= %s',
                        ((since - timedelta(days=NEWS_LOOKBACK_DAYS)).date(),)).fetchall()
    return {'users': users, 'posts': posts, 'comments': comments, 'moderations': moderations, 'reports': reports,
            'likes': likes, 'learning': learning, 'prices': prices, 'news': news}


def user_activity(conn, user_id, days=30):
    since = now_utc() - timedelta(days=days)
    posts = conn.execute('''SELECT p.post_id, p.stock_code, p.title, p.body, p.status, p.hidden_reason, p.like_count,
                                   p.report_count, p.created_at,
                                   (SELECT verdict FROM community_moderations m WHERE m.post_id = p.post_id
                                    ORDER BY decided_at DESC LIMIT 1) AS last_verdict
                            FROM community_posts p WHERE p.user_id = %s AND p.created_at >= %s ORDER BY p.created_at DESC''',
                         (user_id, since)).fetchall()
    comments = conn.execute('''SELECT comment_id, post_id, body, status, hidden_reason, created_at FROM community_comments
                               WHERE user_id = %s AND created_at >= %s ORDER BY created_at DESC''', (user_id, since)).fetchall()
    return posts, comments


def recent_reports(conn, limit=100):
    return conn.execute(
        '''SELECT r.created_at, r.reason, reporter.nickname AS reporter,
                  COALESCE(p.post_id, c.post_id) AS post_id, r.comment_id,
                  COALESCE(p.title, '(댓글)') AS title, COALESCE(p.body, c.body) AS body,
                  author.user_id AS author_id, author.nickname AS author,
                  COALESCE(p.status, c.status) AS status, COALESCE(p.report_count, c.report_count) AS report_count
           FROM community_reports r
           JOIN users reporter ON reporter.user_id = r.user_id
           LEFT JOIN community_posts p ON p.post_id = r.post_id
           LEFT JOIN community_comments c ON c.comment_id = r.comment_id
           LEFT JOIN users author ON author.user_id = COALESCE(p.user_id, c.user_id)
           ORDER BY r.created_at DESC LIMIT %s''', (limit,)).fetchall()


def request_rescan(conn, admin, post_ids, note=RESCAN_NOTE):
    '''주기 DB 스캔(F-48)이 먼저 다시 판별하도록 표시

    - 스캔 규칙 ② "마지막 판별 이후 신고가 들어온 글"과 같은 조건(last_reported_at > moderated_at)을 만들어 우선 재판별 대상에 넣음
    - 게시 상태(status)는 바꾸지 않음 (숨김은 LLM 판별 결과로만 결정)
    '''
    if not post_ids:
        return 0
    cur = conn.execute('UPDATE community_posts SET last_reported_at = now() WHERE post_id = ANY(%s)', (list(post_ids),))
    audit(conn, admin, 'post_rescan_request', 'post', ','.join(map(str, post_ids)), {'note': note})
    conn.commit()
    return cur.rowcount


REVIEW_STATUS = ('held', 'flagged')  # 관리자 확인 대기: 보류(작성자에게만 보임) / 알림(게시 중)
SHOWN = ('visible', 'pending', 'flagged')  # 댓글 수에 세는 상태 (backend community.SHOWN과 같음)


def _target_rows(where):
    '''글·댓글을 한 목록으로 (kind, id, post_id, title, body, stock_code, status, hidden_reason, masked_spans, created_at, 작성자, 판별 사유)'''
    return f'''SELECT 'post' AS kind, p.post_id AS id, p.post_id, p.title, p.body, p.stock_code, p.status, p.hidden_reason,
                      p.masked_spans, p.created_at, u.user_id, u.nickname,
                      (SELECT reason FROM community_moderations m WHERE m.post_id = p.post_id
                       ORDER BY decided_at DESC LIMIT 1) AS llm_reason
               FROM community_posts p JOIN users u ON u.user_id = p.user_id WHERE {where.format(t='p', key='post_id')}
               UNION ALL
               SELECT 'comment', c.comment_id, c.post_id, NULL, c.body, NULL, c.status, c.hidden_reason, c.masked_spans, c.created_at,
                      u.user_id, u.nickname,
                      (SELECT reason FROM community_moderations m WHERE m.comment_id = c.comment_id
                       ORDER BY decided_at DESC LIMIT 1)
               FROM community_comments c JOIN users u ON u.user_id = c.user_id WHERE {where.format(t='c', key='comment_id')}'''


def list_review(conn):
    '''관리자 확인 대기(held, flagged) 글·댓글, 오래된 것부터'''
    return conn.execute(_target_rows("{t}.status IN ('held', 'flagged')") + ' ORDER BY created_at').fetchall()


def list_advice(conn, days=30):
    '''최근 days일 동안 마지막 판별이 투자 권유(advice)인 게시 중 글·댓글, 최신순 (이상탐지 모니터링용)'''
    last = "(SELECT verdict FROM community_moderations m WHERE m.{key} = {t}.{key} ORDER BY decided_at DESC LIMIT 1)"
    return conn.execute(_target_rows(f"{{t}}.created_at >= %s AND {{t}}.status IN ('visible', 'pending') AND {last} = 'advice'")
                        + ' ORDER BY created_at DESC', (now_utc() - timedelta(days=days),) * 2).fetchall()


def decide_review(conn, admin, kind, row_id, action, ban_days=None):
    '''관리자 확인 대기 처리. action: approve(게시 유지·승인) / hide(숨김, 작성자에게 사유 표시)
    / ban(숨김 + 작성 금지 ban_days일, None이면 해제할 때까지)

    - 그 사이 작성자가 고쳐 다시 판별됐거나 지웠으면(held·flagged가 아님) 아무것도 바꾸지 않고 False
    - approve(문제없음)는 가린 문구(masked_spans)도 지워 원문대로 게시. 숨김은 가림을 그대로 둠
    - 숨긴 행은 주기 DB 스캔이 다시 판별하지 않음 (scan_community.py는 게시 중인 행만 대상)
    '''
    table, key = ('community_posts', 'post_id') if kind == 'post' else ('community_comments', 'comment_id')
    old = conn.execute(f'SELECT status FROM {table} WHERE {key} = %s', (row_id,)).fetchone()
    status = 'visible' if action == 'approve' else 'hidden'
    row = conn.execute(f'''UPDATE {table} SET status = %s, hidden_reason = CASE WHEN %s = 'visible' THEN NULL ELSE hidden_reason END,
                                masked_spans = CASE WHEN %s = 'visible' THEN NULL ELSE masked_spans END,
                                moderated_at = now() WHERE {key} = %s AND status IN ('held', 'flagged')
                            RETURNING user_id, post_id, hidden_reason''', (status, status, status, row_id)).fetchone()
    if row is None:
        conn.rollback()
        return False
    if kind == 'comment':  # 보류 댓글은 댓글 수에 없었고, 알림 댓글은 있었음
        delta = (status in SHOWN) - (old['status'] in SHOWN)
        if delta:
            conn.execute('UPDATE community_posts SET comment_count = comment_count + %s WHERE post_id = %s',
                         (delta, row['post_id']))
    audit(conn, admin, f'review_{action}', kind, row_id,
          {'user_id': row['user_id'], 'from': old['status'], 'ban_days': ban_days})
    if action == 'ban':
        add_restriction(conn, admin, row['user_id'], 'write_ban',
                        f'{"글" if kind == "post" else "댓글"} #{row_id} 관리자 검토 ({row["hidden_reason"]})', ban_days)
    conn.commit()
    return True


def list_restrictions(conn, active_only=True, user_id=None):
    sql = '''SELECT r.restriction_id, r.user_id, u.nickname, r.kind, r.daily_limit, r.reason, r.starts_at, r.ends_at,
                    a.display_name AS admin, r.revoked_at, rb.display_name AS revoked_by
             FROM community_restrictions r JOIN users u ON u.user_id = r.user_id
             LEFT JOIN admin_users a ON a.admin_id = r.admin_id LEFT JOIN admin_users rb ON rb.admin_id = r.revoked_by
             WHERE TRUE'''
    params = []
    if active_only:
        sql += ' AND r.revoked_at IS NULL AND (r.ends_at IS NULL OR r.ends_at > now())'
    if user_id is not None:
        sql += ' AND r.user_id = %s'
        params.append(user_id)
    return conn.execute(sql + ' ORDER BY r.created_at DESC', params).fetchall()


def add_restriction(conn, admin, user_id, kind, reason, days=None, daily_limit=None):
    ends = now_utc() + timedelta(days=days) if days else None
    row = conn.execute('''INSERT INTO community_restrictions (user_id, kind, daily_limit, reason, ends_at, admin_id)
                          VALUES (%s, %s, %s, %s, %s, %s) RETURNING restriction_id''',
                       (user_id, kind, daily_limit if kind == 'write_limit' else None, reason, ends, admin['admin_id'])).fetchone()
    audit(conn, admin, 'restriction_add', 'user', user_id,
          {'restriction_id': row['restriction_id'], 'kind': kind, 'days': days, 'daily_limit': daily_limit, 'reason': reason})
    conn.commit()
    return row['restriction_id']


def revoke_restriction(conn, admin, restriction_id):
    conn.execute('UPDATE community_restrictions SET revoked_at = now(), revoked_by = %s WHERE restriction_id = %s AND revoked_at IS NULL',
                 (admin['admin_id'], restriction_id))
    audit(conn, admin, 'restriction_revoke', 'restriction', restriction_id)
    conn.commit()


# ---------------------------------------------------------------------------
# 사용자 통계·이탈 분석 (analytics 입력 형식)
# ---------------------------------------------------------------------------

KST_DATE = "(%s AT TIME ZONE 'Asia/Seoul')::date"


def load_stats(conn, since_date):
    '''since_date 이후 활동과 회원별 학습 상태. 날짜는 모두 한국 시간 기준'''
    users = conn.execute(f'''SELECT user_id, nickname, status, {KST_DATE % 'created_at'} AS created_on FROM users''').fetchall()
    activity = [(r['user_id'], r['activity_date']) for r in conn.execute(
        'SELECT user_id, activity_date FROM user_activity_days WHERE activity_date >= %s', (since_date,)).fetchall()]
    lessons = {}
    for r in conn.execute('''SELECT p.user_id, l.chapter_no, l.seq, p.learned_on, p.completed_at
                             FROM user_lesson_progress p JOIN learn_lessons l ON l.lesson_id = p.lesson_id''').fetchall():
        lessons.setdefault(r['user_id'], []).append(r)
    words = {r['user_id']: {'correct': r['correct'], 'wrong': r['wrong'], 'retry': r['retry']} for r in conn.execute(
        '''SELECT user_id, sum(correct_count) AS correct, sum(wrong_count) AS wrong, count(*) FILTER (WHERE status = 'retry') AS retry
           FROM user_words GROUP BY user_id''').fetchall()}
    learning = {r['user_id']: {'completed_on': r['completed_on']} for r in conn.execute(
        'SELECT user_id, completed_on FROM user_learning').fetchall()}
    surveys = conn.execute(f'''SELECT reasons, comment, member_days, lessons_completed, course_completed, last_chapter,
                                      {KST_DATE % 'created_at'} AS created_on
                               FROM withdrawal_surveys WHERE created_at >= %s ORDER BY created_at DESC''', (since_date,)).fetchall()
    return {'users': users, 'activity': activity, 'lessons': lessons, 'words': words, 'learning': learning, 'surveys': surveys}


def load_revenue(conn):
    orders = conn.execute(f'''SELECT order_id, user_id, package_id, coins, amount_krw, provider, {KST_DATE % 'paid_at'} AS paid_on
                              FROM coin_orders WHERE status = 'paid' AND paid_at IS NOT NULL''').fetchall()
    signup = {r['user_id']: r['created_on'] for r in conn.execute(
        f'SELECT user_id, {KST_DATE % "created_at"} AS created_on FROM users').fetchall()}
    return orders, signup


# ---------------------------------------------------------------------------
# 버그 제보 (앱 버그 제보 + 문항 신고)
# ---------------------------------------------------------------------------


# 처리 상태를 관리하는 제보 테이블 (테이블 이름은 SQL에 직접 들어가므로 이 목록의 값만 사용)
TICKET_TABLES = {'bug': 'bug_reports', 'question': 'question_reports'}


def count_new_bugs(conn):
    '''새(new) 앱 버그 제보 수와 새 문항 신고 수'''
    row = conn.execute('''SELECT (SELECT count(*) FROM bug_reports WHERE status = 'new') AS bug,
                                  (SELECT count(*) FROM question_reports WHERE status = 'new') AS question''').fetchone()
    return {'bug': row['bug'], 'question': row['question']}


def list_bugs(conn, status=None, limit=200):
    sql = '''SELECT b.report_id, b.created_at, b.category, b.screen, b.body, b.app_version, b.status, b.admin_note,
                    b.updated_at, b.resolved_at, u.nickname, a.display_name AS assignee, b.assignee_id
             FROM bug_reports b LEFT JOIN users u ON u.user_id = b.user_id
             LEFT JOIN admin_users a ON a.admin_id = b.assignee_id WHERE TRUE'''
    params = []
    if status:
        sql += ' AND b.status = %s'
        params.append(status)
    sql += ' ORDER BY (b.status = %s) DESC, b.created_at DESC LIMIT %s'
    params += ['new', limit]
    return conn.execute(sql, params).fetchall()


def list_question_reports(conn, status=None, limit=200):
    '''문항 신고 목록과 문항 원문. same_question_reports는 같은 문항에 들어온 전체 신고 수'''
    sql = '''SELECT r.report_id, r.created_at, r.reason, r.comment, r.status, r.admin_note, r.resolved_at,
                    r.assignee_id, a.display_name AS assignee, u.nickname,
                    q.question_id, q.purpose, q.chapter_no, q.term, q.qtype, q.prompt, q.choices, q.answer,
                    q.explanation, q.source_url, q.reviewed, q.reviewed_by, q.reviewed_at, q.review_result, q.paused,
                    count(*) OVER (PARTITION BY r.question_id) AS same_question_reports
             FROM question_reports r JOIN learn_questions q ON q.question_id = r.question_id
             LEFT JOIN users u ON u.user_id = r.user_id
             LEFT JOIN admin_users a ON a.admin_id = r.assignee_id'''
    rows = conn.execute(sql + ' ORDER BY (r.status = %s) DESC, r.created_at DESC', ('new',)).fetchall()
    # 같은 문항 신고 수는 상태 필터와 관계없이 세야 하므로 창 함수 계산 뒤에 거름
    if status:
        rows = [r for r in rows if r['status'] == status]
    return rows[:limit]


def list_admins(conn):
    return conn.execute('SELECT admin_id, display_name FROM admin_users WHERE is_active ORDER BY display_name').fetchall()


def update_ticket(conn, admin, kind, report_id, status, assignee_id, note):
    '''앱 버그 제보(kind = bug) 또는 문항 신고(kind = question)의 상태·담당·메모 저장. 오류 문구 또는 None'''
    table = TICKET_TABLES[kind]
    before = conn.execute(f'SELECT status, assignee_id, admin_note FROM {table} WHERE report_id = %s', (report_id,)).fetchone()
    if before is None:
        return '제보를 찾지 못했어요'
    conn.execute(f'''UPDATE {table} SET status = %s, assignee_id = %s, admin_note = %s, updated_at = now(),
                     resolved_at = CASE WHEN %s IN ('resolved', 'wontfix') THEN COALESCE(resolved_at, now()) ELSE NULL END
                     WHERE report_id = %s''', (status, assignee_id, note or None, status, report_id))
    changed = {k: [before[k], v] for k, v in (('status', status), ('assignee_id', assignee_id), ('admin_note', note or None))
               if before[k] != v}
    audit(conn, admin, f'{kind}_report_update', f'{kind}_report', report_id, changed)
    conn.commit()
    return None


def serving_state(q):
    '''문항 출제 상태 (백엔드 출제 조건과 같은 기준)
    - paused: 관리자 출제 중지 / serving: 출제 중 / waiting: 검수 때문에 출제 안 함
    - 단어 문항은 검수 완료 여부와 관계없이 출제하고 검수 결과가 수정 필요·폐기면 제외. 도전 문항은 검수 완료만 출제
    '''
    if q['paused']:
        return 'paused'
    served = q['review_result'] in (None, 'pass') if q['purpose'] == 'word' else q['reviewed']
    return 'serving' if served else 'waiting'


def set_question_serving(conn, admin, question_id, serve, reason):
    '''문항 출제 중지(serve = False) 또는 재개(True). 사유 필수
    - 중지: paused = TRUE (검수 여부는 그대로, 문항 재적재가 바꾸지 않음)
    - 재개: paused = FALSE만 바꿔 중지 전 출제 상태로 되돌림 (검수 여부·검수자·시각은 그대로)
      - 검수 때문에 출제하지 않는(waiting) 문항은 재개해도 출제되지 않음
    '''
    if not reason:
        return '사유를 입력해 주세요'
    row = conn.execute('SELECT paused FROM learn_questions WHERE question_id = %s', (question_id,)).fetchone()
    if row is None:
        return '문항을 찾지 못했어요'
    if row['paused'] != serve:
        return '이미 그 상태예요'
    conn.execute('UPDATE learn_questions SET paused = %s WHERE question_id = %s', (not serve, question_id))
    audit(conn, admin, 'question_resume' if serve else 'question_pause', 'question', question_id, {'reason': reason})
    conn.commit()
    return None
