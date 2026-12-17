// 수료 화면(SCR-05)·보상 종목 선택(POP-04) 개발용 예시 데이터
// - 보상 API(F-39, PR #204) 병합 전 화면 배치 확인용. 응답 형식은 GET /api/rewards/options와 같음
// - 종목은 서버 DB mart_sector_leaders(2026-12-02, KRICS 중분류)의 KOSPI 업종별 시가총액 1위 24개 전체
// - 병합 후 API가 응답하면 이 데이터는 쓰이지 않음

const RULE_DATE = '2026-12-02'

function option(stock_code, stock_name, sector) {
  return { stock_code, stock_name, market: 'KOSPI', sector, selection_rule: `KOSPI ${sector} 시가총액 1위 (${RULE_DATE})` }
}

export const SAMPLE_REWARD_OPTIONS = {
  grant_amount: 1_000_000,
  // 업종명순 (API 정렬과 같음, 추천 순서 없음)
  options: [
    option('018260', '삼성에스디에스', 'IT 서비스'),
    option('072130', '유엔젤', 'IT 소프트웨어'),
    option('009150', '삼성전기', 'IT 하드웨어'),
    option('032830', '삼성생명', '금융'),
    option('012750', '에스원', '기업 서비스'),
    option('051910', 'LG화학', '기초 화학'),
    option('003490', '대한항공', '모빌리티 서비스'),
    option('011200', 'HMM', '무역 및 물류 서비스'),
    option('035420', 'NAVER', '미디어'),
    option('005930', '삼성전자', '반도체 및 디스플레이'),
    option('373220', 'LG에너지솔루션', '배터리 및 전기 장비'),
    option('402340', 'SK스퀘어', '복합 기업'),
    option('088980', '맥쿼리인프라', '부동산'),
    option('005490', 'POSCO홀딩스', '소재'),
    option('034730', 'SK', '에너지'),
    option('015760', '한국전력', '유틸리티'),
    option('005380', '현대차', '자동차 및 부품'),
    option('012450', '한화에어로스페이스', '자본재'),
    option('066570', 'LG전자', '자유소비재'),
    option('207940', '삼성바이오로직스', '제약 및 바이오'),
    option('259960', '크래프톤', '콘텐츠'),
    option('017670', 'SK텔레콤', '통신 서비스'),
    option('033780', 'KT&G', '필수소비재'),
    option('008930', '한미사이언스', '헬스케어 제품 및 서비스'),
  ],
}

// SCR-05-E01 수료 배지의 수료일·총 학습일 (개발 서버에 프로필 API가 없을 때 예시). 받은 배지 수는 프로필 예시 데이터 사용
export const SAMPLE_GRADUATION = { completedOn: '2026-12-08', studyDays: 27 }
