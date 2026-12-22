// 종목 검색 개발 모드 예시 (종목 검색 API 구현 전)
// - 서버 DB stock_sectors 2026-12-02 기준 시가총액 상위 KOSPI 40·KOSDAQ 20종목 + 프로필 화면 예시 종목 (읽기 전용 조회 스크립트로 생성)
// - 필드: code(6자리 코드), name(종목명), market(시장), sector(KRICS 중분류명)

export const SAMPLE_STOCKS_BASE_DATE = '2026-12-02'

export const SAMPLE_STOCKS = [
  {
    "code": "005930",
    "name": "삼성전자",
    "market": "KOSPI",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "000660",
    "name": "SK하이닉스",
    "market": "KOSPI",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "402340",
    "name": "SK스퀘어",
    "market": "KOSPI",
    "sector": "복합 기업"
  },
  {
    "code": "373220",
    "name": "LG에너지솔루션",
    "market": "KOSPI",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "009150",
    "name": "삼성전기",
    "market": "KOSPI",
    "sector": "IT 하드웨어"
  },
  {
    "code": "207940",
    "name": "삼성바이오로직스",
    "market": "KOSPI",
    "sector": "제약 및 바이오"
  },
  {
    "code": "032830",
    "name": "삼성생명",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "005380",
    "name": "현대차",
    "market": "KOSPI",
    "sector": "자동차 및 부품"
  },
  {
    "code": "105560",
    "name": "KB금융",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "068270",
    "name": "셀트리온",
    "market": "KOSPI",
    "sector": "제약 및 바이오"
  },
  {
    "code": "028260",
    "name": "삼성물산",
    "market": "KOSPI",
    "sector": "복합 기업"
  },
  {
    "code": "055550",
    "name": "신한지주",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "034730",
    "name": "SK",
    "market": "KOSPI",
    "sector": "에너지"
  },
  {
    "code": "000270",
    "name": "기아",
    "market": "KOSPI",
    "sector": "자동차 및 부품"
  },
  {
    "code": "006400",
    "name": "삼성SDI",
    "market": "KOSPI",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "012450",
    "name": "한화에어로스페이스",
    "market": "KOSPI",
    "sector": "자본재"
  },
  {
    "code": "086790",
    "name": "하나금융지주",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "034020",
    "name": "두산에너빌리티",
    "market": "KOSPI",
    "sector": "자본재"
  },
  {
    "code": "012330",
    "name": "현대모비스",
    "market": "KOSPI",
    "sector": "자동차 및 부품"
  },
  {
    "code": "329180",
    "name": "HD현대중공업",
    "market": "KOSPI",
    "sector": "자본재"
  },
  {
    "code": "035420",
    "name": "NAVER",
    "market": "KOSPI",
    "sector": "미디어"
  },
  {
    "code": "000810",
    "name": "삼성화재",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "066570",
    "name": "LG전자",
    "market": "KOSPI",
    "sector": "자유소비재"
  },
  {
    "code": "316140",
    "name": "우리금융지주",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "010120",
    "name": "LS ELECTRIC",
    "market": "KOSPI",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "138040",
    "name": "메리츠금융지주",
    "market": "KOSPI",
    "sector": "금융"
  },
  {
    "code": "011200",
    "name": "HMM",
    "market": "KOSPI",
    "sector": "무역 및 물류 서비스"
  },
  {
    "code": "005490",
    "name": "POSCO홀딩스",
    "market": "KOSPI",
    "sector": "소재"
  },
  {
    "code": "298040",
    "name": "효성중공업",
    "market": "KOSPI",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "180640",
    "name": "한진칼",
    "market": "KOSPI",
    "sector": "자유소비재"
  },
  {
    "code": "267260",
    "name": "HD현대일렉트릭",
    "market": "KOSPI",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "033780",
    "name": "KT&G",
    "market": "KOSPI",
    "sector": "필수소비재"
  },
  {
    "code": "010130",
    "name": "고려아연",
    "market": "KOSPI",
    "sector": "소재"
  },
  {
    "code": "009540",
    "name": "HD한국조선해양",
    "market": "KOSPI",
    "sector": "자본재"
  },
  {
    "code": "015760",
    "name": "한국전력",
    "market": "KOSPI",
    "sector": "유틸리티"
  },
  {
    "code": "042700",
    "name": "한미반도체",
    "market": "KOSPI",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "018260",
    "name": "삼성에스디에스",
    "market": "KOSPI",
    "sector": "IT 서비스"
  },
  {
    "code": "003670",
    "name": "포스코퓨처엠",
    "market": "KOSPI",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "096770",
    "name": "SK이노베이션",
    "market": "KOSPI",
    "sector": "에너지"
  },
  {
    "code": "051910",
    "name": "LG화학",
    "market": "KOSPI",
    "sector": "기초 화학"
  },
  {
    "code": "196170",
    "name": "알테오젠",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "277810",
    "name": "레인보우로보틱스",
    "market": "KOSDAQ",
    "sector": "자본재"
  },
  {
    "code": "247540",
    "name": "에코프로비엠",
    "market": "KOSDAQ",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "086520",
    "name": "에코프로",
    "market": "KOSDAQ",
    "sector": "배터리 및 전기 장비"
  },
  {
    "code": "036930",
    "name": "주성엔지니어링",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "222800",
    "name": "심텍",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "000250",
    "name": "삼천당제약",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "108490",
    "name": "로보티즈",
    "market": "KOSDAQ",
    "sector": "자본재"
  },
  {
    "code": "058470",
    "name": "리노공업",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "039030",
    "name": "이오테크닉스",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "028300",
    "name": "HLB",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "240810",
    "name": "원익IPS",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "403870",
    "name": "HPSP",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "031980",
    "name": "피에스케이홀딩스",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "095340",
    "name": "ISC",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "214450",
    "name": "파마리서치",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "310210",
    "name": "보로노이",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "319660",
    "name": "피에스케이",
    "market": "KOSDAQ",
    "sector": "반도체 및 디스플레이"
  },
  {
    "code": "298380",
    "name": "에이비엘바이오",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "226950",
    "name": "올릭스",
    "market": "KOSDAQ",
    "sector": "제약 및 바이오"
  },
  {
    "code": "047050",
    "name": "포스코인터내셔널",
    "market": "KOSPI",
    "sector": "무역 및 물류 서비스"
  },
  {
    "code": "051900",
    "name": "LG생활건강",
    "market": "KOSPI",
    "sector": "필수소비재"
  },
  {
    "code": "278470",
    "name": "에이피알",
    "market": "KOSPI",
    "sector": "필수소비재"
  }
]
