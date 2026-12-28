// 단어장 개발 모드 예시 (단어장 API 구현 전)
// - 단어·분류·영문·쉬운 풀이: shared/glossary_terms.csv 1장 단어 15개 (레슨 3개 분량, scratch 변환 스크립트로 생성)
// - 상태(correct 맞힘 / retry 다시 나올 예정 / untested 테스트 전), 배운 날, 맞힌·틀린 횟수, 테스트 기록은 예시 값
// - 예시 문장·관련 단어는 레슨 예시 단어 5개(lesson/sampleLesson.js)에만 있음

export const SAMPLE_WORDS = [
  {
    "term": "주식",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "Stock",
    "explanation": "회사의 주인이 될 수 있는 권리를 잘게 나눈 증서",
    "status": "correct",
    "learned_on": "2026-12-04",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 1,
    "correct_count": 1,
    "wrong_count": 1,
    "history": [
      {
        "solved_on": "2026-12-04",
        "result": "wrong"
      },
      {
        "solved_on": "2026-12-06",
        "result": "correct"
      }
    ]
  },
  {
    "term": "지수",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "Index",
    "explanation": "여러 종목의 가격 변화를 기준 시점 대비 하나의 숫자로 나타낸 지표. 시장 전체 흐름을 볼 때 사용",
    "status": "retry",
    "learned_on": "2026-12-04",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 1,
    "correct_count": 0,
    "wrong_count": 1,
    "history": [
      {
        "solved_on": "2026-12-04",
        "result": "wrong"
      }
    ]
  },
  {
    "term": "코스피",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "KOSPI",
    "explanation": "유가증권시장에 상장된 전체 종목의 주가 흐름을 나타내는 지수",
    "status": "correct",
    "learned_on": "2026-12-04",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 1,
    "correct_count": 1,
    "wrong_count": 0,
    "history": [
      {
        "solved_on": "2026-12-04",
        "result": "correct"
      }
    ]
  },
  {
    "term": "코스닥",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "KOSDAQ",
    "explanation": "기술·성장 기업 중심의 주식시장, 또는 그 시장의 지수",
    "status": "correct",
    "learned_on": "2026-12-04",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 1,
    "correct_count": 1,
    "wrong_count": 1,
    "history": [
      {
        "solved_on": "2026-12-04",
        "result": "wrong"
      },
      {
        "solved_on": "2026-12-06",
        "result": "correct"
      }
    ]
  },
  {
    "term": "상장",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "Listing",
    "explanation": "회사 주식을 거래소에서 사고팔 수 있게 등록하는 것",
    "status": "correct",
    "learned_on": "2026-12-04",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 1,
    "correct_count": 1,
    "wrong_count": 0,
    "history": [
      {
        "solved_on": "2026-12-04",
        "result": "correct"
      }
    ]
  },
  {
    "term": "시가",
    "category": "주식·시장",
    "subcategory": "매매·거래제도",
    "english": "Opening Price",
    "explanation": "그날 처음 거래된 가격",
    "status": "correct",
    "learned_on": "2026-12-06",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 2,
    "correct_count": 1,
    "wrong_count": 0,
    "history": [
      {
        "solved_on": "2026-12-06",
        "result": "correct"
      }
    ]
  },
  {
    "term": "체결",
    "category": "주식·시장",
    "subcategory": "매매·거래제도",
    "english": "Execution",
    "explanation": "사려는 주문과 팔려는 주문의 가격이 맞아 거래가 이뤄지는 것",
    "status": "retry",
    "learned_on": "2026-12-06",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 2,
    "correct_count": 0,
    "wrong_count": 1,
    "history": [
      {
        "solved_on": "2026-12-06",
        "result": "skipped"
      }
    ]
  },
  {
    "term": "매수",
    "category": "주식·시장",
    "subcategory": "매매·거래제도",
    "english": "Buy",
    "explanation": "주식을 사는 것",
    "status": "correct",
    "learned_on": "2026-12-06",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 2,
    "correct_count": 1,
    "wrong_count": 0,
    "history": [
      {
        "solved_on": "2026-12-06",
        "result": "correct"
      }
    ]
  },
  {
    "term": "종가",
    "category": "주식·시장",
    "subcategory": "매매·거래제도",
    "english": "Closing Price",
    "explanation": "그날 마지막으로 거래된 가격",
    "status": "untested",
    "learned_on": "2026-12-06",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 2,
    "correct_count": 0,
    "wrong_count": 0,
    "history": []
  },
  {
    "term": "조정",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "Correction",
    "explanation": "오르던 주가가 한동안 내리거나 쉬는 것",
    "status": "correct",
    "learned_on": "2026-12-06",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 2,
    "correct_count": 1,
    "wrong_count": 1,
    "history": [
      {
        "solved_on": "2026-12-06",
        "result": "wrong"
      },
      {
        "solved_on": "2026-12-08",
        "result": "correct"
      }
    ]
  },
  {
    "term": "매도",
    "category": "주식·시장",
    "subcategory": "매매·거래제도",
    "english": "Sell",
    "explanation": "주식을 파는 것",
    "status": "retry",
    "learned_on": "2026-12-08",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 3,
    "correct_count": 0,
    "wrong_count": 1,
    "history": [
      {
        "solved_on": "2026-12-08",
        "result": "skipped"
      }
    ]
  },
  {
    "term": "순매수",
    "category": "주식·시장",
    "subcategory": "수급·투자 주체",
    "english": "Net Buying",
    "explanation": "산 금액이 판 금액보다 많은 상태",
    "status": "correct",
    "learned_on": "2026-12-08",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 3,
    "correct_count": 1,
    "wrong_count": 0,
    "history": [
      {
        "solved_on": "2026-12-08",
        "result": "correct"
      }
    ]
  },
  {
    "term": "변동성",
    "category": "주식·시장",
    "subcategory": "투자지표",
    "english": "Volatility",
    "explanation": "주가가 평균적으로 얼마나 크게 오르내리는지 나타내는 값",
    "status": "untested",
    "learned_on": "2026-12-08",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 3,
    "correct_count": 0,
    "wrong_count": 0,
    "history": []
  },
  {
    "term": "유가증권시장",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "KOSPI Market",
    "explanation": "한국거래소의 대표 주식시장. 대형 기업이 많음",
    "status": "correct",
    "learned_on": "2026-12-08",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 3,
    "correct_count": 1,
    "wrong_count": 0,
    "history": [
      {
        "solved_on": "2026-12-08",
        "result": "correct"
      }
    ]
  },
  {
    "term": "시가총액",
    "category": "주식·시장",
    "subcategory": "지수·시장",
    "english": "Market Capitalization",
    "explanation": "주가 × 발행 주식 수. 시장에서 매겨진 회사 전체의 가격",
    "status": "untested",
    "learned_on": "2026-12-08",
    "chapter_no": 1,
    "chapter_title": "주식",
    "lesson_seq": 3,
    "correct_count": 0,
    "wrong_count": 0,
    "history": []
  }
]

// 배우기 전 단어 예시 (2·3장 카드 확인용)
const newWord = (term, category, english, explanation, chapter_no, chapter_title) => ({
  term, category, english, explanation, chapter_no, chapter_title, lesson_seq: 1,
})

export const SAMPLE_NEW_WORDS = [
  newWord('환율', '금융·경제', 'Exchange Rate', '다른 나라 돈과 바꿀 때의 교환 비율', 2, '금융'),
  newWord('펀드', '금융·경제', 'Fund', '여러 사람의 돈을 모아 전문가가 대신 투자하는 상품', 2, '금융'),
  newWord('주주총회', '기업·공시', 'General Meeting of Shareholders', '주주가 모여 이사 선임, 배당, 정관 변경 같은 중요 사항을 정하는 회의', 3, '공시'),
]
