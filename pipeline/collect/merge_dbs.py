'''팀원별로 따로 기동한 DB 여러 개를 새 DB 하나로 병합 (Issue #221)

- 전제
  - 원본 DB: 팀원별 덤프를 같은 PostgreSQL 서버에 DB 이름만 달리해 복원 (예: src_1, src_2, src_3)
  - 대상 DB: 빈 DB를 만들고 `alembic upgrade head`로 최신 스키마 적용. 병합 대상 테이블이 모두 비어 있어야 실행
  - 원본 DB끼리 Alembic 기록·스키마가 달라도 됨. 원본과 대상에 공통으로 있는 칼럼만 옮김
- 방식
  - 대상 DB에 postgres_fdw(다른 DB의 테이블을 이 DB의 테이블처럼 조회하는 확장)로 원본 DB를 연결
  - 원본 순서대로 `INSERT ... ON CONFLICT`로 적재. 같은 키의 행이 이미 있으면 우선순위가 더 높을 때만 덮어씀
  - 우선순위가 같으면 먼저 적재한 원본(인자 순서가 앞인 DB)의 행 유지
- 우선순위 (RANKS)
  - 검수 완료 → 검수 시각 최신 → 생성·수집 시각 최신
  - RANKS에 없는 테이블은 collected_at 최신, collected_at도 없으면 원본 순서
- 자동 번호 키 테이블 (SERIALS)
  - 자연 키(내용으로 같은 행을 판단하는 칼럼)로 원본 간 같은 행을 찾음
  - 첫 번째 원본의 번호는 그대로 유지. 이후 원본에만 있는 행은 시퀀스 다음 번호를 새로 받음
  - 자연 키가 NULL인 행, 자연 키 칼럼이 없는 옛 스키마 원본의 행은 같은 행을 찾을 수 없어 모두 새 행으로 적재 (건수 출력)
  - 이 번호를 참조하는 칼럼(REMAPS)은 (원본, 옛 번호) → 새 번호 대응표로 바꿈
- learn_lesson_words: 레슨별로 우선순위에서 이긴 원본의 단어 목록만 적재
  - 한 단어는 한 레슨에만 넣을 수 있어(UNIQUE (term, category)) 다른 레슨과 겹치는 단어는 건너뛰고 목록 출력
- 제외: 사용자·운영 테이블 (is_excluded). 대상 DB에서 비워 둠
- 마무리: 자동 번호 시퀀스를 각 테이블 최댓값 다음으로 맞추고, 원본 연결(fdw 서버·임시 스키마·확장) 삭제
- 연결 생성부터 적재·삭제까지 한 트랜잭션. 중간에 실패하면 전부 취소되어 대상 DB에 아무것도 남지 않음
- 접속: `.env`의 POSTGRES_* 값 (DB 이름만 인자로 지정)
  - 원본 연결은 DB 서버 안에서 다시 접속하는 것이므로 `--fdw-host`·`--fdw-port`는 DB 서버 기준 (Docker 컨테이너면 기본값 그대로)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/merge_dbs.py --target finance_merged src_1 src_2 src_3`
  - `--check`: 적재 없이 테이블별 원본 행 수와 원본에 없는 칼럼만 출력
'''
import argparse
import sys
import time
from pathlib import Path

import psycopg
from alembic.config import Config
from alembic.script import ScriptDirectory
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))  # 파일 경로로 실행해도 같은 폴더 모듈을 찾도록
from load_raw import ENV, ROOT, db_host, log  # noqa: E402 - 접속 규칙을 load_raw.py와 공유

# 병합하지 않는 사용자·운영 테이블 (개발 중 시험 데이터)
EXCLUDED = {
    'alembic_version', 'users', 'sessions', 'admin_users', 'admin_audit_logs', 'bug_reports',
    'coin_ledger', 'coin_orders', 'question_reports', 'withdrawal_surveys', 'llm_usage', 'pipeline_runs',
}
EXCLUDED_PREFIXES = ('user_', 'community_')

# 같은 키의 행끼리 비교할 우선순위 식. 앞의 식부터 비교하고 값이 클수록 우선. {t}는 비교할 행의 별칭
# NULL은 비교 결과가 NULL이 되므로 coalesce로 가장 낮은 값으로 바꿈
REVIEWED = ['coalesce({t}.reviewed, false)', "coalesce({t}.reviewed_at, '-infinity')"]


def latest(column):
    return f"coalesce({{t}}.{column}, '-infinity')"


RANKS = {
    'learn_questions': REVIEWED + [latest('created_at')],
    'learn_challenge_sets': REVIEWED + [latest('created_at')],
    'learn_lessons': REVIEWED,
    'mart_disclosure_labels': REVIEWED + [latest('classified_at')],
    # used(문항에 사용) > rejected(탈락 결정) > candidate(후보)
    'learn_term_examples': ["CASE {t}.status WHEN 'used' THEN 2 WHEN 'rejected' THEN 1 ELSE 0 END",
                            latest('extracted_at')],
    'glossary': [latest('updated_at')],
    'corp_master': [latest('updated_at')],
    'learn_example_scans': [latest('scanned_at')],
    'mart_analyst_summaries': [latest('generated_at')],
}

# 자동 번호 키 테이블: (번호 칼럼, 자연 키 칼럼 목록)
SERIALS = {
    'learn_lessons': ('lesson_id', ['chapter_no', 'seq']),
    'learn_challenge_sets': ('set_id', ['set_key']),
    'learn_questions': ('question_id', ['question_key']),
    'learn_term_examples': ('example_id', ['term', 'category', 'source_type', 'source_key', 'sentence']),
    'public_docs': ('doc_id', ['source_type', 'source_key', 'chunk_index']),
}

# 자동 번호를 참조하는 칼럼: {테이블: {칼럼: 참조하는 SERIALS 테이블}}
REMAPS = {
    'learn_questions': {'set_id': 'learn_challenge_sets'},
    'learn_lesson_words': {'lesson_id': 'learn_lessons'},
}

# 참조 대상 행에서 이긴 원본의 행만 적재: {테이블: (칼럼, 참조하는 SERIALS 테이블)}
WINNER_ONLY = {'learn_lesson_words': ('lesson_id', 'learn_lessons')}


def is_excluded(table):
    return table in EXCLUDED or table.startswith(EXCLUDED_PREFIXES)


def ident(name):
    '''칼럼·테이블 이름을 SQL 식별자(큰따옴표)로 감쌈'''
    return '"' + name.replace('"', '""') + '"'


def idents(names, prefix=''):
    return ', '.join(prefix + ident(n) for n in names)


def source_schema(index):
    return f'merge_src_{index}'


# --- 대상 DB 카탈로그 조회 ---

def merge_tables(conn):
    '''병합할 테이블 목록을 외래 키 순서(참조되는 테이블 먼저)로 정렬해 반환'''
    tables = [r[0] for r in conn.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")]
    tables = [t for t in tables if not is_excluded(t)]
    deps = {t: set() for t in tables}
    for child, parent in conn.execute('''
        SELECT conrelid::regclass::text, confrelid::regclass::text FROM pg_constraint
        WHERE contype = 'f' AND connamespace = 'public'::regnamespace
    '''):
        if child in deps and parent in deps and child != parent:
            deps[child].add(parent)
    ordered = []
    while deps:
        ready = sorted(t for t, parents in deps.items() if not parents - set(ordered))
        if not ready:
            raise RuntimeError(f'외래 키 순환으로 순서를 정할 수 없음: {sorted(deps)}')
        ordered += ready
        for t in ready:
            del deps[t]
    return ordered


def columns(conn, schema, table):
    '''테이블 칼럼 이름 목록 (정의 순서). 테이블이 없으면 빈 목록'''
    return [r[0] for r in conn.execute('''
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position
    ''', (schema, table))]


def primary_key(conn, table):
    return [r[0] for r in conn.execute('''
        SELECT a.attname FROM pg_index i
        JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
        WHERE i.indrelid = %s::regclass AND i.indisprimary
        ORDER BY array_position(i.indkey, a.attnum)
    ''', (f'public.{table}',))]


def serial_columns(conn, table):
    '''자동 번호(serial·identity) 칼럼 목록'''
    return [r[0] for r in conn.execute('''
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
          AND (is_identity = 'YES' OR column_default LIKE 'nextval(%%')
    ''', (table,))]


def rank_exprs(table, target_cols):
    if table in RANKS:
        return RANKS[table]
    if 'collected_at' in target_cols:
        return [latest('collected_at')]
    return []


# --- 준비·정리 ---

def alembic_head():
    '''저장소 마이그레이션의 최신 버전 (예: 0010)'''
    config = Config(str(ROOT / 'alembic.ini'))
    return ScriptDirectory.from_config(config).get_current_head()


def check_target(conn, tables):
    '''대상 DB가 최신 스키마이고 병합 대상 테이블이 비어 있는지 확인'''
    if conn.execute("SELECT to_regclass('public.alembic_version')").fetchone()[0] is None:
        raise RuntimeError('대상 DB에 alembic_version이 없음. 먼저 `alembic upgrade head` 실행')
    version = conn.execute('SELECT version_num FROM alembic_version').fetchone()
    head = alembic_head()
    if version is None or version[0] != head:
        raise RuntimeError(f'대상 DB 버전 {version and version[0]}이 최신({head})이 아님. `alembic upgrade head` 실행')
    filled = [t for t in tables if conn.execute(f'SELECT EXISTS (SELECT 1 FROM {ident(t)})').fetchone()[0]]
    if filled:
        raise RuntimeError(f'대상 DB의 병합 대상 테이블에 이미 행이 있음: {filled}')


def attach_sources(conn, sources, tables, args):
    '''원본 DB마다 fdw 서버·접속 계정·스키마를 만들고 병합 대상 테이블을 외부 테이블로 가져옴

    - 반환: 이 스크립트가 postgres_fdw 확장을 새로 만들었는지 (정리할 때 원래 있던 확장은 남김)
    '''
    created = conn.execute(
        "SELECT NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgres_fdw')").fetchone()[0]
    conn.execute('CREATE EXTENSION IF NOT EXISTS postgres_fdw')
    for index, dbname in enumerate(sources, start=1):
        server = sql.Identifier(source_schema(index))
        conn.execute(sql.SQL(
            'CREATE SERVER {} FOREIGN DATA WRAPPER postgres_fdw '
            "OPTIONS (host {}, port {}, dbname {}, fetch_size '10000')"
        ).format(server, sql.Literal(args.fdw_host), sql.Literal(str(args.fdw_port)), sql.Literal(dbname)))
        conn.execute(sql.SQL('CREATE USER MAPPING FOR CURRENT_USER SERVER {} OPTIONS (user {}, password {})').format(
            server, sql.Literal(ENV['POSTGRES_USER']), sql.Literal(ENV['POSTGRES_PASSWORD'])))
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(server))
        # 원본에 없는 테이블은 LIMIT TO 목록에 있어도 무시됨
        conn.execute(sql.SQL('IMPORT FOREIGN SCHEMA public LIMIT TO ({}) FROM SERVER {} INTO {}').format(
            sql.SQL(', ').join(sql.Identifier(t) for t in tables), server, server))
    # 원본별 옛 번호 → 새 번호 대응표, 행별로 이긴 원본 기록 (트랜잭션이 끝나면 자동 삭제)
    conn.execute('CREATE TEMP TABLE merge_map (tbl TEXT, src INT, old_id BIGINT, new_id BIGINT, '
                 'PRIMARY KEY (tbl, src, old_id)) ON COMMIT DROP')
    conn.execute('CREATE TEMP TABLE merge_winner (tbl TEXT, new_id BIGINT, src INT, '
                 'PRIMARY KEY (tbl, new_id)) ON COMMIT DROP')
    return created


def detach_sources(conn, count, drop_extension):
    '''원본 연결 삭제. 접속 비밀번호가 대상 DB 카탈로그에 남지 않도록 사용자 매핑까지 지움'''
    for index in range(1, count + 1):
        name = sql.Identifier(source_schema(index))
        conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(name))
        conn.execute(sql.SQL('DROP SERVER {} CASCADE').format(name))
    if drop_extension:
        conn.execute('DROP EXTENSION postgres_fdw')


def reset_sequences(conn, tables):
    '''자동 번호 시퀀스를 각 테이블 최댓값 다음으로 맞춤. 빈 테이블은 1부터'''
    for table in tables:
        for column in serial_columns(conn, table):
            conn.execute(f'''
                SELECT setval(pg_get_serial_sequence('public.{table}', '{column}'),
                              coalesce(max({ident(column)}), 1), max({ident(column)}) IS NOT NULL)
                FROM {ident(table)}
            ''')


# --- 적재 ---

def conflict_clause(table, conflict_cols, update_cols, ranks):
    '''같은 키의 행이 있을 때: 우선순위가 더 높으면 덮어쓰고, 우선순위 규칙이 없으면 기존 행 유지'''
    if not conflict_cols:
        return 'ON CONFLICT DO NOTHING'
    if not ranks or not update_cols:
        return f'ON CONFLICT ({idents(conflict_cols)}) DO NOTHING'
    new = ', '.join(r.format(t='EXCLUDED') for r in ranks)
    cur = ', '.join(r.format(t='cur') for r in ranks)
    sets = ', '.join(f'{ident(c)} = EXCLUDED.{ident(c)}' for c in update_cols)
    return f'ON CONFLICT ({idents(conflict_cols)}) DO UPDATE SET {sets} WHERE ROW({new}) > ROW({cur})'


def stage(conn, table, index, cols, serial):
    '''원본 행을 임시 테이블 stg로 복사하면서 참조 번호를 새 번호로 바꿈

    - stg 칼럼: 옮길 칼럼(cols) + old_id(옛 번호, 자동 번호 테이블만)
    - 대응표에 없는 참조 번호가 있으면 잘못 연결되지 않도록 중단
    '''
    remaps = REMAPS.get(table, {})
    select = []
    joins = []
    for col in cols:
        if col in remaps:
            alias = f'm_{col}'
            select.append(f'{alias}.new_id AS {ident(col)}')
            joins.append(f'LEFT JOIN merge_map {alias} ON {alias}.tbl = %s AND {alias}.src = {index} '
                         f'AND {alias}.old_id = s.{ident(col)}')
        else:
            select.append(f's.{ident(col)}')
    if serial:
        select.append(f's.{ident(serial)} AS old_id')
    unmapped = [f's.{ident(c)} IS NOT NULL AND m_{c}.new_id IS NULL' for c in cols if c in remaps]
    flag = f", ({' OR '.join(unmapped)}) AS unmapped" if unmapped else ', false AS unmapped'
    params = [remaps[c] for c in cols if c in remaps]
    conn.execute('DROP TABLE IF EXISTS stg')
    conn.execute(f'''
        CREATE TEMP TABLE stg AS SELECT {', '.join(select)}{flag}
        FROM {source_schema(index)}.{ident(table)} s {' '.join(joins)}
    ''', params)
    bad = conn.execute('SELECT count(*) FROM stg WHERE unmapped').fetchone()[0]
    if bad:
        raise RuntimeError(f'{table}: 원본 {index}의 참조 번호 {bad}건이 대응표에 없음 ({list(remaps)})')


def merge_plain(conn, table, index, cols, pk, ranks):
    '''자동 번호가 없는 테이블: 원본(또는 stg)에서 바로 upsert. (새로 추가, 덮어씀) 행 수 반환'''
    update_cols = [c for c in cols if c not in pk]
    if table in REMAPS:
        stage(conn, table, index, cols, None)
        source = 'stg s'
    else:
        source = f'{source_schema(index)}.{ident(table)} s'
    where = ''
    if table in WINNER_ONLY:
        col, parent = WINNER_ONLY[table]
        where = (f'WHERE EXISTS (SELECT 1 FROM merge_winner w WHERE w.tbl = {sql_str(parent)} '
                 f'AND w.new_id = s.{ident(col)} AND w.src = {index})')
        # 다른 레슨과 겹치는 단어 등 모든 고유 제약 충돌은 건너뜀 (건너뛴 행은 skipped_lesson_words로 확인)
        conflict = 'ON CONFLICT DO NOTHING'
    else:
        conflict = conflict_clause(table, pk, update_cols, ranks)
    row = conn.execute(f'''
        WITH up AS (
            INSERT INTO {ident(table)} AS cur ({idents(cols)})
            SELECT {idents(cols, 's.')} FROM {source} {where}
            {conflict}
            RETURNING (xmax = 0) AS inserted
        )
        SELECT count(*) FILTER (WHERE inserted), count(*) FILTER (WHERE NOT inserted) FROM up
    ''').fetchone()
    return row


def merge_serial(conn, table, index, cols, ranks):
    '''자동 번호 테이블: 자연 키로 기존 행 번호를 찾고 없으면 새 번호를 매긴 뒤 번호 기준 upsert'''
    serial, natural = SERIALS[table]
    cols = [c for c in cols if c != serial]
    stage(conn, table, index, cols, serial)
    conn.execute('ALTER TABLE stg ADD COLUMN new_id BIGINT')
    # 자연 키가 같은 기존 행의 번호 사용. 자연 키에 NULL이 있으면 = 비교가 참이 되지 않아 새 번호를 받음
    # 원본에 자연 키 칼럼이 없으면(옛 스키마) 같은 행을 찾을 수 없어 모두 새 번호
    has_key = all(c in cols for c in natural)
    if has_key:
        match = ' AND '.join(f'stg.{ident(c)} = cur.{ident(c)}' for c in natural)
        conn.execute(f'UPDATE stg SET new_id = cur.{ident(serial)} FROM {ident(table)} cur WHERE {match}')
    seq = f"pg_get_serial_sequence('public.{table}', '{serial}')"
    if index == 1:
        # 첫 원본은 대상이 빈 상태라 번호가 겹치지 않으므로 원래 번호 유지
        conn.execute('UPDATE stg SET new_id = old_id WHERE new_id IS NULL')
    else:
        # 이후 원본의 새 행은 시퀀스 다음 번호를 옛 번호 순서대로 받음
        conn.execute(f'''
            UPDATE stg SET new_id = n.id FROM (
                SELECT old_id, nextval({seq}) AS id
                FROM (SELECT old_id FROM stg WHERE new_id IS NULL ORDER BY old_id) o
            ) n WHERE stg.old_id = n.old_id
        ''')
    update_cols = [c for c in cols if c not in natural]
    conflict = conflict_clause(table, [serial], update_cols, ranks)
    row = conn.execute(f'''
        WITH up AS (
            INSERT INTO {ident(table)} AS cur ({ident(serial)}, {idents(cols)}) OVERRIDING SYSTEM VALUE
            SELECT new_id, {idents(cols)} FROM stg
            {conflict}
            RETURNING cur.{ident(serial)} AS id, (xmax = 0) AS inserted
        ), won AS (
            INSERT INTO merge_winner (tbl, new_id, src) SELECT {sql_str(table)}, id, {index} FROM up
            ON CONFLICT (tbl, new_id) DO UPDATE SET src = EXCLUDED.src
        )
        SELECT count(*) FILTER (WHERE inserted), count(*) FILTER (WHERE NOT inserted) FROM up
    ''').fetchone()
    conn.execute(f'INSERT INTO merge_map SELECT {sql_str(table)}, {index}, old_id, new_id FROM stg')
    # 원래 번호로 넣은 행이 있으므로 다음 원본이 받을 번호가 겹치지 않도록 시퀀스를 최댓값으로 맞춤
    conn.execute(f'SELECT setval({seq}, max({ident(serial)})) FROM {ident(table)} '
                 f'HAVING max({ident(serial)}) IS NOT NULL')
    if has_key:
        null_where = ' OR '.join(f'{ident(c)} IS NULL' for c in natural)
        null_keys = conn.execute(f'SELECT count(*) FROM stg WHERE {null_where}').fetchone()[0]
    else:
        null_keys = conn.execute('SELECT count(*) FROM stg').fetchone()[0]
    return row, null_keys


def sql_str(value):
    return "'" + value.replace("'", "''") + "'"


def skipped_lesson_words(conn, sources):
    '''이긴 원본의 레슨 단어 중 다른 레슨과 겹쳐 적재되지 않은 행 목록'''
    skipped = []
    for index in range(1, len(sources) + 1):
        cols = columns(conn, source_schema(index), 'learn_lesson_words')
        if not {'lesson_id', 'term', 'category'} <= set(cols):
            continue
        skipped += conn.execute(f'''
            SELECT {index}, l.chapter_no, l.seq, s.word_no, s.term, s.category
            FROM {source_schema(index)}.learn_lesson_words s
            JOIN merge_map m ON m.tbl = 'learn_lessons' AND m.src = {index} AND m.old_id = s.lesson_id
            JOIN merge_winner w ON w.tbl = 'learn_lessons' AND w.new_id = m.new_id AND w.src = {index}
            JOIN learn_lessons l ON l.lesson_id = m.new_id
            WHERE NOT EXISTS (SELECT 1 FROM learn_lesson_words t
                              WHERE t.lesson_id = m.new_id AND t.word_no = s.word_no
                                AND t.term = s.term AND t.category = s.category)
            ORDER BY 2, 3, 4
        ''').fetchall()
    return skipped


def merge_all(conn, sources, tables, check_only):
    '''테이블별로 원본 순서대로 적재하고 결과 표 행 목록 반환'''
    report = []
    null_key_rows = {}
    for table in tables:
        target_cols = columns(conn, 'public', table)
        pk = primary_key(conn, table)
        serials = serial_columns(conn, table)
        if serials and table not in SERIALS:
            raise RuntimeError(f'{table}: 자동 번호 칼럼 {serials}의 자연 키가 SERIALS에 없음')
        ranks = rank_exprs(table, target_cols)
        counts = []
        inserted = updated = 0
        started = time.time()
        for index in range(1, len(sources) + 1):
            src_cols = columns(conn, source_schema(index), table)
            if not src_cols:
                counts.append('-')
                continue
            cols = [c for c in target_cols if c in src_cols]
            missing = [c for c in target_cols if c not in src_cols]
            counts.append(conn.execute(
                f'SELECT count(*) FROM {source_schema(index)}.{ident(table)}').fetchone()[0])
            if check_only:
                if missing:
                    log(f'  {table}: 원본 {index}에 없는 칼럼 {missing} (대상 기본값 사용)')
                continue
            if table in SERIALS:
                (ins, upd), nulls = merge_serial(conn, table, index, cols, ranks)
                if nulls:
                    null_key_rows[table] = null_key_rows.get(table, 0) + nulls
            else:
                ins, upd = merge_plain(conn, table, index, cols, pk, ranks)
            inserted += ins
            updated += upd
        merged = None if check_only else conn.execute(f'SELECT count(*) FROM {ident(table)}').fetchone()[0]
        report.append((table, counts, merged, inserted, updated, time.time() - started))
        if not check_only:
            log(f'{table}: 원본 {counts} → 병합 {merged} (덮어씀 {updated})')
    return report, null_key_rows


def print_report(report, sources, check_only):
    head = ' | '.join(f'원본{i}' for i in range(1, len(sources) + 1))
    print(f'\n| 테이블 | {head} |' + ('' if check_only else ' 병합 | 덮어씀 |'))
    print('|---|' + '---:|' * len(sources) + ('' if check_only else '---:|---:|'))
    for table, counts, merged, _inserted, updated, _sec in report:
        cells = ' | '.join(str(c) for c in counts)
        tail = '' if check_only else f' {merged} | {updated} |'
        print(f'| {table} | {cells} |{tail}')


def main():
    parser = argparse.ArgumentParser(description='팀원별 DB 여러 개를 새 DB 하나로 병합')
    parser.add_argument('sources', nargs='+', help='원본 DB 이름 (앞에 둔 DB가 동률일 때 우선)')
    parser.add_argument('--target', required=True, help='대상 DB 이름 (alembic upgrade head를 마친 빈 DB)')
    parser.add_argument('--fdw-host', default='127.0.0.1', help='DB 서버 안에서 원본 DB에 접속할 주소')
    parser.add_argument('--fdw-port', type=int, default=5432, help='DB 서버 안에서 원본 DB에 접속할 포트')
    parser.add_argument('--check', action='store_true', help='적재 없이 원본 행 수와 없는 칼럼만 출력')
    args = parser.parse_args()

    if args.target in args.sources or len(set(args.sources)) != len(args.sources):
        parser.error('대상 DB는 원본과 달라야 하고 원본 DB 이름은 중복될 수 없음')

    conn = psycopg.connect(
        host=db_host(ENV.get('POSTGRES_HOST')), port=ENV.get('POSTGRES_PORT') or 5432,
        dbname=args.target, user=ENV['POSTGRES_USER'], password=ENV['POSTGRES_PASSWORD'],
        connect_timeout=10,
    )
    try:
        tables = merge_tables(conn)
        if not args.check:
            check_target(conn, tables)
        log(f'원본 {args.sources} → 대상 {args.target}, 병합 대상 테이블 {len(tables)}개')
        created_fdw = attach_sources(conn, args.sources, tables, args)
        report, null_key_rows = merge_all(conn, args.sources, tables, args.check)
        skipped = [] if args.check else skipped_lesson_words(conn, args.sources)
        if args.check:
            conn.rollback()  # 원본 연결 포함 모든 변경 취소
        else:
            reset_sequences(conn, tables)
            detach_sources(conn, len(args.sources), created_fdw)
            conn.commit()
            conn.autocommit = True
            conn.execute('ANALYZE')  # 대량 적재 후 조회 계획용 통계 갱신
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print_report(report, args.sources, args.check)
    for table, count in null_key_rows.items():
        print(f'- {table}: 자연 키 칼럼이 없거나 값이 비어 같은 행을 판단하지 못하고 새 행으로 넣은 행 {count}건 (중복 가능)')
    if skipped:
        print(f'\n다른 레슨과 겹쳐 적재하지 않은 레슨 단어 {len(skipped)}건 (원본, 챕터, 순서, 단어 번호, 용어, 분류)')
        for row in skipped:
            print(f'- {row}')


if __name__ == '__main__':
    main()
