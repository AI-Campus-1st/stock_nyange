'''용어 난이도 외부 신호 수집과 초안·검수 표 생성 (docs/quiz/term_difficulty.md 3절)

- 대상: `shared/glossary_terms.csv`의 출제 대상(T) 행의 고유 용어 (2026-12-17 기준 481행, 고유 474개). 출제 대상 F(재정경제부·한국은행 사전 신규 용어)는 제외
- 외부 신호: 네이버 데이터랩 통합 검색어 트렌드 API (`NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`)
  - 최근 완료된 12개월 월 단위 상대 검색 비율. 모든 요청에 기준 용어 1개(`유상증자`)를 함께 넣어 기준 대비 비율로 환산
  - 대형 용어가 섞여 기준 용어 평균이 1.0 미만으로 눌린 배치는 소형 용어를 분리 재조회하고, 0.1 미만인 대형 용어는 보조 기준(`시가총액`)으로 환산
  - 영문 약어 합산 시 타분야 검색량과 5배 이상 충돌하는 8개 용어는 한글 단독 비율 사용
  - 동음이의 의심 용어(26개)는 검색 점수와 초안 단계를 비우고 검수 우선으로 표시
- 산출물 (모두 `data/` 아래 저장, git 미포함)
  - `data/raw/term_difficulty/naver_trend.jsonl`: 용어별 네이버 검색 비율 원천값
  - `data/processed/term_difficulty/homonyms.json`: 동음이의 의심 목록과 한글 단독 적용 목록
  - `data/processed/term_difficulty/term_difficulty_draft.csv`: 고유 용어별 신호와 초안 단계
  - `data/processed/term_difficulty/term_difficulty_review.csv`: 사람 검수용 표 (검수 우선 상단, 이후 검색 점수 내림차순). 다시 생성해도 기존 '최종 단계' 입력값은 유지
- 실행
  - 원천 수집: `.venv/Scripts/python pipeline/collect/term_difficulty_collect.py collect`
  - 초안·검수 표 생성: `.venv/Scripts/python pipeline/collect/term_difficulty_collect.py build`
'''
import argparse
import csv
import json
import re
import time
from datetime import date
from pathlib import Path

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
ENV = dotenv_values(ROOT / '.env')
GLOSSARY_PATH = ROOT / 'shared' / 'glossary_terms.csv'
RAW_DIR = ROOT / 'data' / 'raw' / 'term_difficulty'
OUT_DIR = ROOT / 'data' / 'processed' / 'term_difficulty'
NAVER_RAW_PATH = RAW_DIR / 'naver_trend.jsonl'
HOMONYMS_PATH = OUT_DIR / 'homonyms.json'
DRAFT_PATH = OUT_DIR / 'term_difficulty_draft.csv'
REVIEW_PATH = OUT_DIR / 'term_difficulty_review.csv'

NAVER_URL = 'https://naverapihub.apigw.ntruss.com/search-trend/v1/search'

ANCHOR_TERM = '유상증자'
BRIDGE_TERM = '시가총액'
BATCH_SIZE = 4  # 한 요청에 기준 용어 1개 + 대상 용어 4개 (API 최대 5묶음)
LOW_ANCHOR_THRESHOLD = 1.0  # 배치 내 기준 용어 평균이 이 미만이면 소형 용어 재조회
BRIDGE_THRESHOLD = 0.1  # 기준 용어 평균이 이 미만이면 대형 용어를 보조 기준으로 환산

# 영문 약어 중 대문자 패턴 외에 추가로 묶을 약어 (일반 영문 번역어는 제외)
EXTRA_ABBR_TOKENS = {'Fed', 'REITs', 'CoCo'}

# 일반어·타분야 약어와 충돌해 한글 단독 비교값을 함께 수집할 용어
AMBIGUOUS_ABBR_TERMS = {
    '변동성완화장치',
    '전환사채',
    '신주인수권부사채',
    '교환사채',
    '주식예탁증서',
    '기업설명회',
    '양적긴축',
    '조건부자본증권',
    '전자공시시스템',
    '필라델피아 반도체지수',
    '대체거래소',
    '양도성예금증서',
    '재무적 투자자',
    '국제투자대조표',
}

# 영문 약어 합산 시 5배 이상 부풀려져 한글 단독 비율을 사용하는 용어 (확정)
DEFAULT_KO_ONLY_TERMS = [
    '조건부자본증권',  # CoCo (134.5배)
    '기업설명회',      # IR (78.0배)
    '주식예탁증서',    # DR (9.9배)
    '변동성완화장치',  # VI (8.9배)
    '양적긴축',        # QT (6.1배)
    '양도성예금증서',  # CD (5.9배, 음반 CD)
    '재무적 투자자',   # FI (33.2배)
    '국제투자대조표',  # IIP (22.6배)
]

# 동음이의 의심 용어 목록과 사유 (확정 26개, 검색 점수·초안 단계 제외 후 검수 우선)
DEFAULT_HOMONYMS = {
    '지수': '연예인 이름·수학 지수',
    '사이드카': '오토바이 사이드카·칵테일',
    '청약': '아파트 주택청약',
    '감자': '식재료 감자',
    '선물': '주고받는 선물(膳物)',
    '포트폴리오': '취업·디자인 포트폴리오',
    '버블': '팬 소통 앱·비눗방울',
    '시가': '담배 시가·시집·도시 거리',
    '캔들': '향초·양초',
    '공시': '공무원 시험(공시생)',
    '경기': '경기도·스포츠 경기',
    '상장': '상장(賞狀)',
    '조정': '일반 조정·스포츠 조정',
    '신주': '위패·지명·새 술',
    '체결': '일반 계약·볼트 체결',
    '옵션': '자동차·상품 선택 옵션',
    '랠리': '스포츠(테니스·자동차) 랠리',
    '피벗': '엑셀 피벗·농구 피벗',
    '양봉': '꿀벌 양봉(養蜂)',
    '고가': '비싼 가격·고가도로·고택',
    '저가': '싼 가격',
    '리스': '크리스마스 리스(장식)',
    'GP': '그랑프리·매출총이익',
    '엑시트': '영화 제목',
    '모멘텀': '물리·운동 일반 용어',
    '레버리지': '지렛대 효과 일반 용어',
}


def load_unique_terms():
    '''`shared/glossary_terms.csv`의 출제 대상(T) 행에서 고유 용어 목록과 메타정보 로드'''
    terms = {}
    with open(GLOSSARY_PATH, encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            if row['출제 대상'].strip() != 'T':
                continue
            term = row['용어'].strip()
            if term not in terms:
                terms[term] = {
                    'term': term,
                    'chapters': [row['챕터'].strip()],
                    'categories': [row['분류'].strip()],
                    'subcategories': [row['하위 분류'].strip()],
                    'en_abbr': row['영문/약어'].strip(),
                    'easy_desc': row['쉬운 풀이'].strip(),
                    'frequency': int(row['자료 빈도'] or 0),
                    'max_level': row['최고 수준'].strip(),
                }
            else:
                info = terms[term]
                for key, col in (('chapters', '챕터'), ('categories', '분류'), ('subcategories', '하위 분류')):
                    val = row[col].strip()
                    if val not in info[key]:
                        info[key].append(val)
    return list(terms.values())


def extract_abbreviations(term, en_abbr):
    '''영문/약어 열에서 네이버 검색 묶음에 넣을 실제 약어만 추출'''
    if not en_abbr:
        return []
    found = []
    for raw in en_abbr.split(','):
        tok = raw.strip()
        if not tok or tok.lower() == term.lower():
            continue
        is_upper_acronym = bool(re.fullmatch(r'[A-Z0-9&/.\- ]{2,12}', tok)) and any(c.isupper() for c in tok)
        if is_upper_acronym or tok in EXTRA_ABBR_TOKENS:
            if not re.search(r'[a-z]', tok) or tok in EXTRA_ABBR_TOKENS:
                if tok not in found:
                    found.append(tok)
    return found


def build_keywords(term, en_abbr, include_abbr=True):
    '''네이버 데이터랩 keywordGroups의 keywords 목록 생성'''
    kws = [term]
    if include_abbr:
        for abbr in extract_abbreviations(term, en_abbr):
            if abbr not in kws:
                kws.append(abbr)
    return kws


def get_last_12_full_months(today=None):
    '''오늘 기준 직전 완료된 12개월의 (시작일, 종료일) 문자열 반환'''
    today = today or date.today()
    end_year = today.year if today.month > 1 else today.year - 1
    end_month = today.month - 1 if today.month > 1 else 12
    first_of_this_month = date(today.year, today.month, 1)
    end_date = date.fromordinal(first_of_this_month.toordinal() - 1)
    start_year = end_year - 1 if end_month < 12 else end_year
    start_month = end_month + 1 if end_month < 12 else 1
    start_date = date(start_year, start_month, 1)
    return start_date.isoformat(), end_date.isoformat()


def post_naver(session, headers, start_date, end_date, keyword_groups):
    '''네이버 데이터랩 API 호출 (재시도 포함)'''
    body = {
        'startDate': start_date,
        'endDate': end_date,
        'timeUnit': 'month',
        'keywordGroups': keyword_groups,
    }
    for attempt in range(4):
        try:
            res = session.post(NAVER_URL, headers=headers, json=body, timeout=20)
            if res.status_code == 200:
                return res.json()
            # 네이버는 일시적 서버 오류를 400 + errorCode 500으로도 반환
            transient_400 = res.status_code == 400 and '"errorCode":500' in res.text
            if res.status_code in (429, 500, 502, 503, 504) or transient_400:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f'네이버 API 오류 {res.status_code}: {res.text[:300]}')
        except requests.RequestException as exc:
            if attempt == 3:
                raise RuntimeError(f'네이버 API 연결 실패: {exc}') from exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError('네이버 API 재시도 초과')


def calc_series_avg(data_points, expected_months=12):
    '''월별 ratio 목록의 12개월 평균 계산 (누락 월은 0으로 간주)'''
    if not data_points:
        return 0.0
    return sum(float(p['ratio']) for p in data_points) / expected_months


def collect_naver(terms, force=False):
    '''모든 고유 용어의 네이버 데이터랩 12개월 상대 검색 비율 수집'''
    if NAVER_RAW_PATH.exists() and not force:
        existing = [json.loads(line) for line in open(NAVER_RAW_PATH, encoding='utf-8') if line.strip()]
        if len(existing) == len(terms):
            print(f'네이버 원천 파일 이미 완료 ({len(existing)}개). --force로 재수집 가능', flush=True)
            return

    key_id = ENV.get('NAVER_CLIENT_ID', '')
    key = ENV.get('NAVER_CLIENT_SECRET', '')
    if not key_id or not key:
        raise SystemExit('.env에 NAVER_CLIENT_ID 또는 NAVER_CLIENT_SECRET이 없음')

    headers = {
        'X-NCP-APIGW-API-KEY-ID': key_id,
        'X-NCP-APIGW-API-KEY': key,
        'Content-Type': 'application/json',
    }
    start_date, end_date = get_last_12_full_months()
    session = requests.Session()
    term_map = {t['term']: t for t in terms}

    # 1) 기준 용어와 보조 기준 용어의 비율 먼저 측정
    init_res = post_naver(
        session,
        headers,
        start_date,
        end_date,
        [
            {'groupName': ANCHOR_TERM, 'keywords': [ANCHOR_TERM]},
            {'groupName': BRIDGE_TERM, 'keywords': [BRIDGE_TERM]},
        ],
    )
    init_avgs = {r['title']: calc_series_avg(r.get('data', [])) for r in init_res.get('results', [])}
    bridge_to_anchor = init_avgs[BRIDGE_TERM] / init_avgs[ANCHOR_TERM]
    print(f'기준 측정 ({start_date} ~ {end_date}): {BRIDGE_TERM}/{ANCHOR_TERM} = {bridge_to_anchor:.4f}', flush=True)

    results = {
        ANCHOR_TERM: {
            'term': ANCHOR_TERM,
            'keywords': [ANCHOR_TERM],
            'start_date': start_date,
            'end_date': end_date,
            'anchor_term': ANCHOR_TERM,
            'ratio_to_anchor': 1.0,
            'raw_avg': init_avgs[ANCHOR_TERM],
            'anchor_avg': init_avgs[ANCHOR_TERM],
            'via_bridge': False,
            'months': [r.get('data', []) for r in init_res.get('results', []) if r['title'] == ANCHOR_TERM][0],
        }
    }

    target_terms = [t for t in terms if t['term'] != ANCHOR_TERM]
    requery_small = []
    requery_giant = []
    api_calls = 1

    # 2) 1차 배치 조회 (기준 용어 1 + 대상 용어 4)
    for i in range(0, len(target_terms), BATCH_SIZE):
        batch = target_terms[i:i + BATCH_SIZE]
        groups = [{'groupName': ANCHOR_TERM, 'keywords': [ANCHOR_TERM]}]
        for item in batch:
            groups.append({'groupName': item['term'], 'keywords': build_keywords(item['term'], item['en_abbr'])})
        res = post_naver(session, headers, start_date, end_date, groups)
        api_calls += 1
        by_title = {r['title']: r.get('data', []) for r in res.get('results', [])}
        anchor_avg = calc_series_avg(by_title.get(ANCHOR_TERM, []))

        for item in batch:
            tname = item['term']
            data_pts = by_title.get(tname, [])
            avg = calc_series_avg(data_pts)
            ratio = (avg / anchor_avg) if anchor_avg > 0 else 0.0
            results[tname] = {
                'term': tname,
                'keywords': build_keywords(tname, item['en_abbr']),
                'start_date': start_date,
                'end_date': end_date,
                'anchor_term': ANCHOR_TERM,
                'ratio_to_anchor': round(ratio, 6),
                'raw_avg': round(avg, 6),
                'anchor_avg': round(anchor_avg, 6),
                'via_bridge': False,
                'months': data_pts,
            }
            if anchor_avg < LOW_ANCHOR_THRESHOLD and avg < LOW_ANCHOR_THRESHOLD:
                requery_small.append(item)
            elif anchor_avg < BRIDGE_THRESHOLD and avg >= LOW_ANCHOR_THRESHOLD:
                requery_giant.append(item)
        if api_calls % 20 == 0:
            print(f'  1차 배치 진행: {min(i + BATCH_SIZE, len(target_terms))}/{len(target_terms)} (호출 {api_calls}회)', flush=True)
        time.sleep(0.1)

    # 3) 대형 용어에 눌려 정밀도가 떨어진 소형 용어 재조회
    if requery_small:
        print(f'소형 용어 분리 재조회: {len(requery_small)}개', flush=True)
        for i in range(0, len(requery_small), BATCH_SIZE):
            batch = requery_small[i:i + BATCH_SIZE]
            groups = [{'groupName': ANCHOR_TERM, 'keywords': [ANCHOR_TERM]}]
            for item in batch:
                groups.append({'groupName': item['term'], 'keywords': build_keywords(item['term'], item['en_abbr'])})
            res = post_naver(session, headers, start_date, end_date, groups)
            api_calls += 1
            by_title = {r['title']: r.get('data', []) for r in res.get('results', [])}
            anchor_avg = calc_series_avg(by_title.get(ANCHOR_TERM, []))
            for item in batch:
                tname = item['term']
                data_pts = by_title.get(tname, [])
                avg = calc_series_avg(data_pts)
                ratio = (avg / anchor_avg) if anchor_avg > 0 else 0.0
                results[tname].update({
                    'ratio_to_anchor': round(ratio, 6),
                    'raw_avg': round(avg, 6),
                    'anchor_avg': round(anchor_avg, 6),
                    'months': data_pts,
                    'requeried_clean': True,
                })
            time.sleep(0.1)

    # 4) 기준 용어를 0.1 미만으로 누른 초대형 용어는 보조 기준(`시가총액`)으로 환산
    if requery_giant:
        print(f'초대형 용어 보조 기준({BRIDGE_TERM}) 환산: {len(requery_giant)}개', flush=True)
        for item in requery_giant:
            tname = item['term']
            if tname == BRIDGE_TERM:
                results[tname]['ratio_to_anchor'] = round(bridge_to_anchor, 6)
                continue
            groups = [
                {'groupName': BRIDGE_TERM, 'keywords': [BRIDGE_TERM]},
                {'groupName': tname, 'keywords': build_keywords(tname, item['en_abbr'])},
            ]
            res = post_naver(session, headers, start_date, end_date, groups)
            api_calls += 1
            by_title = {r['title']: r.get('data', []) for r in res.get('results', [])}
            b_avg = calc_series_avg(by_title.get(BRIDGE_TERM, []))
            t_avg = calc_series_avg(by_title.get(tname, []))
            if b_avg > 0:
                ratio = (t_avg / b_avg) * bridge_to_anchor
                results[tname].update({
                    'ratio_to_anchor': round(ratio, 6),
                    'raw_avg': round(t_avg, 6),
                    'anchor_avg': round(b_avg, 6),
                    'via_bridge': True,
                    'bridge_term': BRIDGE_TERM,
                    'months': by_title.get(tname, []),
                })
            time.sleep(0.1)

    # 5) 충돌 의심 약어 보유 용어는 한글 단독 비율도 함께 저장
    ko_only_targets = [term_map[t] for t in AMBIGUOUS_ABBR_TERMS if t in term_map]
    if ko_only_targets:
        print(f'충돌 의심 약어 용어 한글 단독 비교 조회: {len(ko_only_targets)}개', flush=True)
        for i in range(0, len(ko_only_targets), BATCH_SIZE):
            batch = ko_only_targets[i:i + BATCH_SIZE]
            groups = [{'groupName': ANCHOR_TERM, 'keywords': [ANCHOR_TERM]}]
            for item in batch:
                groups.append({'groupName': item['term'], 'keywords': [item['term']]})
            res = post_naver(session, headers, start_date, end_date, groups)
            api_calls += 1
            by_title = {r['title']: r.get('data', []) for r in res.get('results', [])}
            anchor_avg = calc_series_avg(by_title.get(ANCHOR_TERM, []))
            for item in batch:
                tname = item['term']
                avg = calc_series_avg(by_title.get(tname, []))
                ratio = (avg / anchor_avg) if anchor_avg > 0 else 0.0
                results[tname]['ratio_ko_only'] = round(ratio, 6)
            time.sleep(0.1)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    tmp = NAVER_RAW_PATH.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        for item in terms:
            f.write(json.dumps(results[item['term']], ensure_ascii=False) + '\n')
    tmp.replace(NAVER_RAW_PATH)
    print(f'네이버 수집 완료: {len(results)}개 용어, 총 {api_calls}회 호출 -> {NAVER_RAW_PATH}', flush=True)


def compute_percentiles(values_by_term):
    '''용어별 수치의 백분위 순위(0~100, 동률 평균 순위 방식) 계산'''
    n = len(values_by_term)
    if n == 0:
        return {}
    sorted_vals = sorted(values_by_term.values())
    pct = {}
    for term, val in values_by_term.items():
        less = 0
        equal = 0
        for v in sorted_vals:
            if v < val:
                less += 1
            elif v == val:
                equal += 1
            else:
                break
        pct[term] = round(((less + 0.5 * equal) / n) * 100.0, 2)
    return pct


def score_to_level(search_score):
    '''검색 백분위 점수(0~100)를 3등분 기준(상위 1/3 하, 중간 중, 하위 상)으로 변환'''
    if search_score is None:
        return ''
    if search_score >= 66.67:
        return '하'
    if search_score >= 33.33:
        return '중'
    return '상'


def load_or_init_homonyms(path):
    '''동음이의·한글 단독 설정 JSON 로드 (없으면 확정 기본값으로 생성)'''
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            'homonyms': DEFAULT_HOMONYMS,
            'use_ko_only': DEFAULT_KO_ONLY_TERMS,
        }
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        tmp.replace(path)
        return {'homonyms': dict(DEFAULT_HOMONYMS), 'use_ko_only': set(DEFAULT_KO_ONLY_TERMS)}
    data = json.loads(path.read_text(encoding='utf-8'))
    return {
        'homonyms': data.get('homonyms', {}),
        'use_ko_only': set(data.get('use_ko_only', [])),
    }


def load_final_levels(path):
    '''기존 검수 표의 '최종 단계' 입력값 로드 (표를 다시 생성해도 검수 결과 유지)'''
    if not path.exists():
        return {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        return {r['용어']: r['최종 단계'].strip() for r in csv.DictReader(f) if r.get('최종 단계', '').strip()}


def build_tables(terms, homonyms_path):
    '''네이버 검색 원천값으로 초안 표와 검수 표 생성'''
    if not NAVER_RAW_PATH.exists():
        raise SystemExit('네이버 원천 파일이 없음. 먼저 collect 실행 필요')

    naver_map = {
        r['term']: r for r in (json.loads(line) for line in open(NAVER_RAW_PATH, encoding='utf-8') if line.strip())
    }
    hom_cfg = load_or_init_homonyms(homonyms_path)
    final_levels = load_final_levels(REVIEW_PATH)
    homonyms = hom_cfg['homonyms']
    use_ko_only = hom_cfg['use_ko_only']

    # 동음이의 의심 용어는 검색 점수 계산에서 제외 (비동음이의 용어끼리 백분위 산출)
    valid_ratios = {}
    effective_ratios = {}
    for item in terms:
        t = item['term']
        nrec = naver_map[t]
        if t in use_ko_only and 'ratio_ko_only' in nrec:
            ratio = float(nrec['ratio_ko_only'])
        else:
            ratio = float(nrec['ratio_to_anchor'])
        effective_ratios[t] = ratio
        if t not in homonyms:
            valid_ratios[t] = ratio

    pct_map = compute_percentiles(valid_ratios)

    draft_rows = []
    review_rows = []
    for item in terms:
        t = item['term']
        nrec = naver_map[t]
        is_homonym = t in homonyms
        hom_reason = homonyms.get(t, '')
        ratio = effective_ratios[t]
        search_score = None if is_homonym else pct_map[t]
        draft_level = '' if is_homonym else score_to_level(search_score)

        used_ko_only = t in use_ko_only and 'ratio_ko_only' in nrec
        used_kws = [t] if used_ko_only else nrec.get('keywords', [t])
        priority_reason = (f'동음이의 의심({hom_reason})' if hom_reason else '동음이의 의심') if is_homonym else ''

        draft_rows.append({
            '용어': t,
            '챕터': ', '.join(item['chapters']),
            '분류': ', '.join(item['categories']),
            '영문/약어': item['en_abbr'],
            '조회 키워드': ', '.join(used_kws),
            '한글단독 적용': 'Y' if used_ko_only else 'N',
            '자료 빈도': item['frequency'],
            '네이버 기준비율': f'{ratio:.6f}',
            '검색 점수(백분위)': '' if search_score is None else f'{search_score:.2f}',
            '동음이의 의심': 'Y' if is_homonym else 'N',
            '동음이의 사유': hom_reason,
            '초안 단계': draft_level,
            '검수 우선': 'Y' if is_homonym else 'N',
            '검수 우선 사유': priority_reason,
        })

        review_rows.append({
            '용어': t,
            '챕터': ', '.join(item['chapters']),
            '분류': ', '.join(item['categories']),
            '쉬운 풀이': item['easy_desc'],
            '조회 키워드': ', '.join(used_kws),
            '네이버 기준비율': '' if is_homonym else f'{ratio:.4f}',
            '검색 점수': '' if search_score is None else f'{search_score:.1f}',
            '초안 단계': draft_level,
            '검수 우선 표시': '우선' if is_homonym else '',
            '검수 우선 사유': priority_reason,
            '최종 단계': final_levels.get(t, ''),
            '_sort_priority': 0 if is_homonym else 1,
            '_sort_score': -1.0 if search_score is None else -search_score,
        })

    # 검수 표는 검수 우선(동음이의) 항목을 상단에, 나머지는 검색 점수 내림차순으로 정렬
    review_rows.sort(key=lambda r: (r['_sort_priority'], r['_sort_score'], r['용어']))
    for r in review_rows:
        del r['_sort_priority']
        del r['_sort_score']

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, rows in ((DRAFT_PATH, draft_rows), (REVIEW_PATH, review_rows)):
        tmp = path.with_suffix('.tmp')
        with open(tmp, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        tmp.replace(path)

    counts = {lv: sum(1 for r in draft_rows if r['초안 단계'] == lv) for lv in ('하', '중', '상', '')}
    c_low, c_mid, c_high, c_none = counts['하'], counts['중'], counts['상'], counts['']
    print(
        f'표 생성 완료: 총 {len(draft_rows)}개 | '
        f'하 {c_low} / 중 {c_mid} / 상 {c_high} / 미배정(검수 우선) {c_none}',
        flush=True,
    )
    print(f'  설정 파일: {homonyms_path}', flush=True)
    print(f'  초안 표: {DRAFT_PATH}', flush=True)
    print(f'  검수 표: {REVIEW_PATH}', flush=True)


def main():
    parser = argparse.ArgumentParser(description='용어 난이도 네이버 신호 수집과 초안·검수 표 생성')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p_col = sub.add_parser('collect', help='네이버 데이터랩 원천 신호 수집')
    p_col.add_argument('--force', action='store_true', help='기존 원천 파일 무시하고 재수집')

    p_bld = sub.add_parser('build', help='초안 표와 검수 표 생성')
    p_bld.add_argument('--homonyms', type=Path, default=HOMONYMS_PATH, help='동음이의·한글단독 설정 JSON 경로')

    args = parser.parse_args()
    terms = load_unique_terms()
    if args.cmd == 'collect':
        collect_naver(terms, force=args.force)
    elif args.cmd == 'build':
        build_tables(terms, args.homonyms)


if __name__ == '__main__':
    main()
