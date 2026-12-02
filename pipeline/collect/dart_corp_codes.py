'''DART 고유번호 목록 갱신

- DART `corpCode.xml`(전체 회사 고유번호, ZIP 응답)을 받아 `data/raw/dart/corp_codes.csv`를 덮어씀
- 재무제표·공시 수집의 대상 회사 목록이므로, 신규 상장사를 반영하기 위해 주 1회 갱신 (`run_all.py --schedule weekly`)
- 실행: 저장소 루트에서 `.venv/Scripts/python pipeline/collect/dart_corp_codes.py`
- 키는 `.env`의 DART_API_KEY 사용 (없으면 DART_API_KEY_1)
'''
from dart_api_test import API_KEY, RAW_DIR, load_corp_codes

OUT_PATH = RAW_DIR / 'corp_codes.csv'


def run():
    '''고유번호 전체 목록을 받아 CSV로 저장'''
    if not API_KEY:
        raise SystemExit('.env에 DART_API_KEY(또는 DART_API_KEY_1)가 없음')
    corps = load_corp_codes()
    listed = (corps['stock_code'] != '').sum()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    corps.to_csv(OUT_PATH, index=False, encoding='utf-8-sig')
    print(f'저장: {OUT_PATH} (전체 {len(corps):,}개, 종목코드 있는 회사 {listed:,}개)', flush=True)


if __name__ == '__main__':
    run()
