'''레슨 자동 묶음: 용어 사전 출현 빈도 순으로 챕터별 5단어씩 레슨 생성 (F-34, docs/tech_spec.md 6-6 단어 선정)

- 챕터와 용어 분류: 1장 주식·시장, 2장 금융·경제, 3장 기업·공시 (word_questions.py와 같은 대응)
- 대상: 출제 대상(glossary.quiz_target = TRUE) 용어만. 외부 사전에서 가져와 툴팁·챗봇에만 쓰는 용어는 제외
- 순서: glossary.frequency 큰 순(없으면 맨 뒤), 같으면 용어 가나다순. 5개씩 묶고 마지막 레슨은 5개보다 적을 수 있음
- 레슨 제목: 단어 5개를 '·'로 연결 (예: 코스피·주식·지수·코스닥·상장)
- 작성자(drafted_by)는 template:frequency, 검수 완료(reviewed = TRUE)로 적재 (바로 출제)
- 이미 레슨이 있는 챕터는 건드리지 않음 (회원 진도·단어 기록이 레슨 번호를 참조하므로 다시 묶지 않음)
- 실행: 저장소 루트에서
  - 미리 보기(DB에 쓰지 않음): `.venv/Scripts/python pipeline/process/lessons.py --env .env.local`
  - 적재: `.venv/Scripts/python pipeline/process/lessons.py --env .env.local --apply`
  - `--env`는 접속 정보 파일. 서버 DB(.env)에 적재하기 전에 로컬 DB(.env.local)에서 먼저 시험 (CLAUDE.md 9절)
'''
import argparse
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

from load_raw import db_host, log  # noqa: E402

CATEGORY_BY_CHAPTER = {1: '주식·시장', 2: '금융·경제', 3: '기업·공시'}
WORDS_PER_LESSON = 5
DRAFTED_BY = 'template:frequency'


def group(terms: list[str]) -> list[list[str]]:
    '''빈도 순으로 정렬된 용어를 5개씩 묶음'''
    return [terms[i:i + WORDS_PER_LESSON] for i in range(0, len(terms), WORDS_PER_LESSON)]


def plan(conn) -> dict[int, list[list[str]]]:
    '''레슨이 없는 챕터별 레슨 묶음'''
    out = {}
    for chapter_no, category in CATEGORY_BY_CHAPTER.items():
        if conn.execute('SELECT 1 FROM learn_lessons WHERE chapter_no = %s LIMIT 1', (chapter_no,)).fetchone():
            log(f'{chapter_no}장: 레슨이 이미 있어 건너뜀')
            continue
        terms = [t for (t,) in conn.execute('''SELECT term FROM glossary WHERE category = %s AND quiz_target
                                                ORDER BY frequency DESC NULLS LAST, term''', (category,))]
        out[chapter_no] = group(terms)
    return out


def load(conn, lessons: dict[int, list[list[str]]]) -> None:
    for chapter_no, groups in lessons.items():
        category = CATEGORY_BY_CHAPTER[chapter_no]
        for seq, terms in enumerate(groups, 1):
            lesson_id = conn.execute('''INSERT INTO learn_lessons (chapter_no, seq, title, drafted_by, reviewed,
                                                                   reviewed_by, reviewed_at)
                                        VALUES (%s, %s, %s, %s, TRUE, %s, now()) RETURNING lesson_id''',
                                     (chapter_no, seq, '·'.join(terms), DRAFTED_BY, DRAFTED_BY)).fetchone()[0]
            for word_no, term in enumerate(terms, 1):
                conn.execute('INSERT INTO learn_lesson_words (lesson_id, word_no, term, category) VALUES (%s, %s, %s, %s)',
                             (lesson_id, word_no, term, category))


def main():
    parser = argparse.ArgumentParser(description='용어 빈도 순 레슨 자동 묶음')
    parser.add_argument('--env', required=True, help='DB 접속 정보 파일 (예: .env.local)')
    parser.add_argument('--apply', action='store_true', help='DB에 적재 (없으면 미리 보기만)')
    args = parser.parse_args()
    env = dotenv_values(ROOT / args.env)
    host = db_host(env.get('POSTGRES_HOST'))
    log(f'접속 대상: {host}/{env["POSTGRES_DB"]}')
    with psycopg.connect(host=host, port=env.get('POSTGRES_PORT') or 5432, dbname=env['POSTGRES_DB'],
                         user=env['POSTGRES_USER'], password=env['POSTGRES_PASSWORD'], connect_timeout=10) as conn:
        lessons = plan(conn)
        for chapter_no, groups in lessons.items():
            words = sum(len(g) for g in groups)
            log(f'{chapter_no}장: 단어 {words}개 → 레슨 {len(groups)}개 (첫 레슨 {"·".join(groups[0]) if groups else "-"})')
        if not args.apply:
            log('미리 보기만 함. 적재하려면 --apply')
            return
        load(conn, lessons)  # with 블록이 끝나면 한 번에 커밋 (중간 오류 시 전체 취소)
        log(f'적재 완료: 레슨 {sum(len(g) for g in lessons.values())}개')


if __name__ == '__main__':
    main()
