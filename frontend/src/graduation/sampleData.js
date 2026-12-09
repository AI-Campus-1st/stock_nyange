// 수료 화면(SCR-05)·보상 종목 선택(POP-04) 개발용 예시 데이터
// - 보상 API(F-39, PR #204) 병합 전 화면 배치 확인용. 응답 형식은 GET /api/rewards/options와 같음
// - 종목은 data/processed/sector_leaders.csv(2026-12-02)의 KOSPI 업종별 시가총액 1위 중 일부
// - 병합 후 API가 응답하면 이 데이터는 쓰이지 않음

const RULE_DATE = '2026-12-02'

function option(stock_code, stock_name, sector) {
  return { stock_code, stock_name, market: 'KOSPI', sector, selection_rule: `KOSPI ${sector} 시가총액 1위 (${RULE_DATE})` }
}

export const SAMPLE_REWARD_OPTIONS = {
  grant_amount: 1_000_000,
  // 업종명순 (API 정렬과 같음, 추천 순서 없음)
  options: [
    option('035420', 'NAVER', 'IT 서비스'),
    option('000720', '현대건설', '건설'),
    option('005490', 'POSCO홀딩스', '금속'),
    option('032830', '삼성생명', '보험'),
    option('028260', '삼성물산', '유통'),
    option('024110', '기업은행', '은행'),
    option('005930', '삼성전자', '전기·전자'),
    option('207940', '삼성바이오로직스', '제약'),
    option('017670', 'SK텔레콤', '통신'),
  ],
}

// SCR-05-E01 수료 배지의 수료일·총 학습일 (학습 API 연동 전 예시). 받은 배지 수는 프로필 예시 데이터 사용
export const SAMPLE_GRADUATION = { completedOn: '2026-12-08', studyDays: 27 }
