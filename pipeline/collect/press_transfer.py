'''보도자료 수집 결과를 PC 사이에서 주고받기 (raw_press_releases 행 ↔ JSONL 파일)

- 용도: 한 PC가 접속 제한 등으로 못 받은 게시물을 다른 PC에서 받아 합칠 때
- PowerShell 파이프는 한글을 깨뜨릴 수 있어 파일 입출력은 이 스크립트로만 함 (UTF-8)
- 명령 (저장소 루트, .env에 POSTGRES_* 필요)
  - 첨부가 없는 게시물 키 목록: python pipeline/collect/press_transfer.py missing krx --out krx_missing_keys.txt
  - 행 내보내기: python pipeline/collect/press_transfer.py export krx --keys krx_missing_keys.txt --out krx_rows.jsonl
  - 행 불러오기: python pipeline/collect/press_transfer.py import krx_rows.jsonl
    (첨부가 있는 행만 덮어씀. 받는 쪽에 이미 첨부가 있는 행은 그대로 둠)
- 첨부 원본 파일(data/raw/press/<source>/...)은 경로가 같으므로 압축해 옮긴 뒤 저장소 루트에서 풀면 attachments의 path와 맞음
'''
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parent))

from load_raw import connect, log  # noqa: E402
from press_collect import read_keys  # noqa: E402

COLUMNS = ['source', 'source_key', 'title', 'published_at', 'publisher', 'body', 'url', 'attachments']


def missing_keys(conn, source: str) -> list[str]:
    rows = conn.execute(
        '''SELECT source_key FROM raw_press_releases
           WHERE source = %s AND jsonb_array_length(COALESCE(attachments, '[]'::jsonb)) = 0
           ORDER BY source_key''', (source,)).fetchall()
    return [r[0] for r in rows]


def export_rows(conn, source: str, keys: set[str] | None) -> list[dict]:
    rows = conn.execute(f'SELECT {", ".join(COLUMNS)} FROM raw_press_releases WHERE source = %s ORDER BY source_key',
                        (source,)).fetchall()
    out = []
    for row in rows:
        item = dict(zip(COLUMNS, row))
        if keys is not None and item['source_key'] not in keys:
            continue
        item['published_at'] = item['published_at'].isoformat()
        out.append(item)
    return out


def import_rows(conn, items: list[dict]) -> tuple[int, int]:
    '''첨부가 있는 행만 저장. 받는 쪽에 첨부가 이미 있으면 건너뜀. (저장 수, 건너뜀 수)'''
    saved = skipped = 0
    for item in items:
        if not item.get('attachments'):
            skipped += 1
            continue
        result = conn.execute(
            '''INSERT INTO raw_press_releases (source, source_key, title, published_at, publisher, body, url, attachments, collected_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
               ON CONFLICT (source, source_key) DO UPDATE SET title = EXCLUDED.title, published_at = EXCLUDED.published_at,
                   publisher = EXCLUDED.publisher, body = EXCLUDED.body, url = EXCLUDED.url,
                   attachments = EXCLUDED.attachments, collected_at = now()
               WHERE jsonb_array_length(COALESCE(raw_press_releases.attachments, '[]'::jsonb)) = 0''',
            (item['source'], item['source_key'], item['title'], date.fromisoformat(item['published_at']), item['publisher'],
             item['body'], item['url'], Jsonb(item['attachments'])))
        if result.rowcount:
            saved += 1
        else:
            skipped += 1
    conn.commit()
    return saved, skipped


def main():
    parser = argparse.ArgumentParser(description='보도자료 수집 결과 주고받기')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('missing', help='첨부가 없는 게시물 키를 파일로')
    p.add_argument('source')
    p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('export', help='행을 JSONL 파일로')
    p.add_argument('source')
    p.add_argument('--keys', type=Path, help='이 파일의 게시물 키만 내보냄')
    p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('import', help='JSONL 파일의 행을 불러옴')
    p.add_argument('file', type=Path)
    args = parser.parse_args()
    with connect() as conn:
        if args.command == 'missing':
            keys = missing_keys(conn, args.source)
            args.out.write_text('\n'.join(keys) + '\n', encoding='utf-8')
            log(f'{args.source}: 첨부가 없는 게시물 {len(keys)}건 → {args.out}')
        elif args.command == 'export':
            items = export_rows(conn, args.source, read_keys(args.keys) if args.keys else None)
            with open(args.out, 'w', encoding='utf-8') as f:
                for item in items:
                    f.write(json.dumps(item, ensure_ascii=False) + '\n')
            with_files = sum(1 for i in items if i['attachments'])
            log(f'{args.source}: {len(items)}건 내보냄 (첨부 있음 {with_files}건) → {args.out}')
        else:
            items = [json.loads(line) for line in args.file.read_text(encoding='utf-8').splitlines() if line.strip()]
            saved, skipped = import_rows(conn, items)
            log(f'{args.file}: {saved}건 저장, {skipped}건 건너뜀 (첨부 없음 또는 이미 첨부 있음)')


if __name__ == '__main__':
    main()
