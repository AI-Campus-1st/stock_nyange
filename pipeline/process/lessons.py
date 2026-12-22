'''레슨 자동 묶음: 단어 난이도 6단계와 출현 빈도 순으로 5단어씩 레슨 생성 (F-34, docs/quiz/term_difficulty.md 4-2)

- 챕터와 용어 분류: 1장 주식·시장, 2장 금융·경제, 3장 기업·공시 (word_questions.py와 같은 대응)
- 대상: 출제 대상(glossary.quiz_target = TRUE) 용어만. 외부 사전에서 가져와 툴팁·챗봇에만 쓰는 용어는 제외
- 단어 순서: 6단계(하·하수 → 하·중수 → 중·하수 → 중·중수 → 상·하수 → 상·중수), 같은 단계는 glossary.frequency 큰 순
  (없으면 맨 뒤), 같으면 용어 가나다순. 챕터 안에서 5개씩 묶고 마지막 레슨은 5개보다 적을 수 있음
- 레슨 순서: 1·2장 레슨을 첫 단어의 순서로 섞어 seq를 이어서 매기고, 3장은 1부터 따로 매김 (backend app/learn.py LESSON_ORDER)
- 레슨 제목: 단어 5개를 '·'로 연결 (예: 코스피·지수·코스닥·조정·유가증권시장)
- 작성자(drafted_by)는 template:difficulty, 검수 완료(reviewed = TRUE)로 적재 (바로 출제)
- 이미 레슨이 있으면 적재하지 않음. --rebuild를 붙이면 모두 지우고 다시 만듦
  - 모든 레슨을 완료한 회원은 새 레슨도 모두 완료한 상태로 이관하고, 새로 들어온 단어는 테스트 전 단어로 추가
  - 일부만 완료한 회원이 있으면 이관 규칙이 없으므로 오류로 멈춤
- 실행: 저장소 루트에서
  - 미리 보기(DB에 쓰지 않음): `.venv/Scripts/python pipeline/process/lessons.py --env .env.local --rebuild`
  - 적재: `.venv/Scripts/python pipeline/process/lessons.py --env .env.local --rebuild --apply`
  - `--env`는 접속 정보 파일. 서버 DB(.env)에 적재하기 전에 로컬 DB(.env.local)에서 먼저 시험 (CLAUDE.md 9절)
'''
import argparse
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

from load_raw import db_host, log  # noqa: E402

CATEGORY_BY_CHAPTER = {1: '주식·시장', 2: '금융·경제', 3: '기업·공시'}
CHAPTER_GROUPS = ((1, 2), (3,))  # 묶음 안의 챕터는 레슨을 섞고, 묶음은 순서대로 배움
WORDS_PER_LESSON = 5
DRAFTED_BY = 'template:difficulty'


def word_order(word: dict) -> tuple:
    '''단어 정렬 기준: 6단계(용어 난이도 우선, 같으면 하수 → 중수), 빈도 큰 순, 가나다순'''
    if word['difficulty'] is None or word['max_level'] is None:
        raise ValueError(f'{word["term"]}: 용어 난이도 또는 최고 수준이 없음')
    # 최고 수준이 고수인 단어는 단어 문항이 중수까지이므로 중수와 같은 단계
    return ('하중상'.index(word['difficulty']), word['max_level'] != '하수',
            word['frequency'] is None, -(word['frequency'] or 0), word['term'])


def plan(words: list[dict]) -> list[dict]:
    '''단어 목록 → 배우는 순서의 레슨 목록 [{'chapter_no', 'seq', 'words'}]'''
    out = []
    for chapters in CHAPTER_GROUPS:
        lessons = []
        for chapter_no in chapters:
            ordered = sorted((w for w in words if w['category'] == CATEGORY_BY_CHAPTER[chapter_no]), key=word_order)
            lessons += [{'chapter_no': chapter_no, 'words': ordered[i:i + WORDS_PER_LESSON]}
                        for i in range(0, len(ordered), WORDS_PER_LESSON)]
        lessons.sort(key=lambda x: word_order(x['words'][0]))
        out += [{**x, 'seq': seq} for seq, x in enumerate(lessons, 1)]
    return out


def completed_progress(conn) -> dict[int, list[dict]]:
    '''회원별 진행 기록 (회차, 기존 레슨 순서). 일부만 완료한 회원이 있으면 오류 (반복 레슨은 진행 중이어도 됨)'''
    total = conn.execute('SELECT count(*) AS n FROM learn_lessons').fetchone()['n']
    by_user = {}
    for r in conn.execute('''SELECT p.* FROM user_lesson_progress p JOIN learn_lessons l USING (lesson_id)
                             ORDER BY p.user_id, p.round_no, l.chapter_no, l.seq'''):
        by_user.setdefault(r['user_id'], []).append(r)
    partial = 0
    for rows in by_user.values():
        first = [r for r in rows if r['round_no'] == 1]
        partial += len(first) != total or any(r['completed_at'] is None for r in first)
    if partial:
        raise ValueError(f'레슨을 일부만 완료한 회원 {partial}명이 있어 다시 만들 수 없음')
    return by_user


def load(conn, lessons: list[dict]) -> list[int]:
    '''레슨과 레슨 단어 적재 → 레슨 번호 목록 (lessons와 같은 순서)'''
    ids = []
    for x in lessons:
        lesson_id = conn.execute('''INSERT INTO learn_lessons (chapter_no, seq, title, drafted_by, reviewed,
                                                               reviewed_by, reviewed_at)
                                    VALUES (%s, %s, %s, %s, TRUE, %s, now()) RETURNING lesson_id''',
                                 (x['chapter_no'], x['seq'], '·'.join(w['term'] for w in x['words']),
                                  DRAFTED_BY, DRAFTED_BY)).fetchone()['lesson_id']
        for word_no, w in enumerate(x['words'], 1):
            conn.execute('INSERT INTO learn_lesson_words (lesson_id, word_no, term, category) VALUES (%s, %s, %s, %s)',
                         (lesson_id, word_no, w['term'], w['category']))
        ids.append(lesson_id)
    return ids


def restore_progress(conn, by_user: dict[int, list[dict]], lesson_ids: list[int]) -> None:
    '''전체 완료 회원의 진행 기록을 새 레슨에 순서대로 옮기고, 새로 들어온 단어를 단어장에 추가

    - 레슨이 늘어난 만큼은 마지막 기록의 날짜로 문제 없는 추가 학습 완료 기록 생성
    - 반복 레슨 기록은 첫 회차와 같은 새 레슨에 회차 그대로 옮김
    '''
    insert = '''INSERT INTO user_lesson_progress (user_id, lesson_id, round_no, session_kind, learned_on, question_ids,
                                                  completed_at) VALUES (%s, %s, %s, %s, %s, %s, %s)'''
    for user_id, all_rows in by_user.items():
        rows = [r for r in all_rows if r['round_no'] == 1]
        new_id = dict(zip((r['lesson_id'] for r in rows), lesson_ids))
        for r in all_rows:
            if r['round_no'] > 1 and r['lesson_id'] in new_id:
                conn.execute(insert, (user_id, new_id[r['lesson_id']], r['round_no'], r['session_kind'],
                                      r['learned_on'], r['question_ids'], r['completed_at']))
        for i, lesson_id in enumerate(lesson_ids):
            r = rows[i] if i < len(rows) else {**rows[-1], 'session_kind': 'extra', 'question_ids': []}
            conn.execute(insert, (user_id, lesson_id, 1, r['session_kind'], r['learned_on'], r['question_ids'],
                                  r['completed_at']))
            conn.execute('''INSERT INTO user_words (user_id, term, category, learned_on)
                            SELECT %s, term, category, %s FROM learn_lesson_words WHERE lesson_id = %s
                            ON CONFLICT DO NOTHING''', (user_id, r['learned_on'], lesson_id))


def main():
    parser = argparse.ArgumentParser(description='단어 난이도 6단계 순 레슨 자동 묶음')
    parser.add_argument('--env', required=True, help='DB 접속 정보 파일 (예: .env.local)')
    parser.add_argument('--rebuild', action='store_true', help='기존 레슨을 모두 지우고 다시 만듦')
    parser.add_argument('--apply', action='store_true', help='DB에 적재 (없으면 미리 보기만)')
    args = parser.parse_args()
    env = dotenv_values(ROOT / args.env)
    host = db_host(env.get('POSTGRES_HOST'))
    log(f'접속 대상: {host}/{env["POSTGRES_DB"]}')
    with psycopg.connect(host=host, port=env.get('POSTGRES_PORT') or 5432, dbname=env['POSTGRES_DB'],
                         user=env['POSTGRES_USER'], password=env['POSTGRES_PASSWORD'], connect_timeout=10,
                         row_factory=dict_row) as conn:
        if args.apply:  # 다시 만드는 동안 새 진행 기록이 들어오지 않게 함 (조회는 가능)
            conn.execute('LOCK TABLE learn_lessons, user_lesson_progress IN SHARE ROW EXCLUSIVE MODE')
        old = conn.execute('SELECT count(*) AS n FROM learn_lessons').fetchone()['n']
        if old and not args.rebuild:
            log(f'레슨 {old}개가 이미 있어 적재하지 않음. 다시 만들려면 --rebuild')
            return
        lessons = plan(conn.execute('''SELECT term, category, difficulty, max_level, frequency FROM glossary
                                       WHERE quiz_target''').fetchall())
        by_user = completed_progress(conn)
        for chapter_no in CATEGORY_BY_CHAPTER:
            groups = [x['words'] for x in lessons if x['chapter_no'] == chapter_no]
            log(f'{chapter_no}장: 단어 {sum(map(len, groups))}개 → 레슨 {len(groups)}개 '
                f'(첫 레슨 {"·".join(w["term"] for w in groups[0]) if groups else "-"})')
        log(f'기존 레슨 {old}개 삭제, 전체 완료 회원 {len(by_user)}명 이관')
        if not args.apply:
            log('미리 보기만 함. 적재하려면 --apply')
            return
        conn.execute('DELETE FROM learn_lessons')  # 레슨 단어와 진행 기록도 함께 삭제됨 (ON DELETE CASCADE)
        restore_progress(conn, by_user, load(conn, lessons))  # with 블록이 끝나면 한 번에 커밋 (중간 오류 시 전체 취소)
        log(f'적재 완료: 레슨 {len(lessons)}개')


if __name__ == '__main__':
    main()
