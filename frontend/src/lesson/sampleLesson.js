// 레슨(SCR-02) 개발용 예시 데이터. 레슨 API(F-34) 구현 전 화면 확인용
// - shared/word_questions/1_stock.jsonl과 shared/glossary_terms.csv에서 1장 단어 5개(주식, 지수, 코스피, 코스닥, 상장)를 골라 변환
// - 응답 형식은 docs/tech_spec.md 8-3의 레슨 시작·답안 제출 응답 예시와 같음
// - SAMPLE_ANSWERS는 서버 채점을 흉내 내는 개발용 정답표. 실제 레슨 시작 응답에는 정답·해설이 없음
// - 원본 파일이 바뀌어도 자동으로 따라가지 않음 (예시용 복사본)

export const SAMPLE_WORDS = [
  {
    "term": "주식",
    "english": "Stock",
    "explanation": "회사의 주인이 될 수 있는 권리를 잘게 나눈 증서",
    "example": {
      "sentence": "외국인이 올해 유가증권시장에서 224조원어치의 주식을 팔아치운 가운데 기관과 개인은 대규모 매수에 나섰다.",
      "underline": {
        "start": 26,
        "end": 28,
        "text": "주식"
      },
      "source_type": "news",
      "source_title": "삼전 하이닉스 191조 던진 외국인 기관은 반도체 쓸어 담았다",
      "publisher": "아주경제",
      "published_at": "2026-11-27",
      "source_url": "https://www.ajunews.com/view/20261127161202932"
    },
    "related": [
      "채권",
      "예금",
      "펀드"
    ]
  },
  {
    "term": "지수",
    "english": "Index",
    "explanation": "여러 종목의 가격 변화를 기준 시점 대비 하나의 숫자로 나타낸 지표. 시장 전체 흐름을 볼 때 사용",
    "example": {
      "sentence": "외국인 매수 우위가 지수를 끌어올리는 가운데 시가총액 상위 종목은 종목별로 등락이 엇갈리는 모습이다.",
      "underline": {
        "start": 11,
        "end": 13,
        "text": "지수"
      },
      "source_type": "news",
      "source_title": "[서울데이터랩]코스피, 장초반 4733.51로 상승 외국인 순매수에 시가총액 상위주 혼조",
      "publisher": "서울신문",
      "published_at": "2026-11-27",
      "source_url": "https://www.seoul.co.kr/news/newsView.php?id=20261127500024"
    },
    "related": [
      "순매수",
      "거래량",
      "종가"
    ]
  },
  {
    "term": "코스피",
    "english": "KOSPI",
    "explanation": "유가증권시장에 상장된 전체 종목의 주가 흐름을 나타내는 지수",
    "example": {
      "sentence": "코스피와 코스닥이 증권시장안정펀드(증안펀드) 증액 기대감과 외국인 순매수에 힘입어 일제히 반등했다.",
      "underline": {
        "start": 0,
        "end": 3,
        "text": "코스피"
      },
      "source_type": "news",
      "source_title": "코스피 4.3% 올라 4900선 회복 코스닥도 8.1% 급등",
      "publisher": "전자신문",
      "published_at": "2026-11-27",
      "source_url": "http://www.etnews.com/20261127000305"
    },
    "related": [
      "코스닥",
      "순매수",
      "증권시장안정펀드"
    ]
  },
  {
    "term": "코스닥",
    "english": "KOSDAQ",
    "explanation": "기술·성장 기업 중심의 주식시장, 또는 그 시장의 지수",
    "example": {
      "sentence": "코스닥이 27일 외국인과 기관의 동반 매수세에 힘입어 5% 넘게 급등하면서 매수 사이드카가 발동됐다.",
      "underline": {
        "start": 0,
        "end": 3,
        "text": "코스닥"
      },
      "source_type": "news",
      "source_title": "코스닥 5%대 급등에 매수 사이드카 발동 로봇 바이오 이차전지주 강세",
      "publisher": "경북도민일보",
      "published_at": "2026-11-27",
      "source_url": "www.hidomin.com/news/articleView.html?idxno=731291"
    },
    "related": [
      "유가증권시장",
      "장외시장",
      "나스닥"
    ]
  },
  {
    "term": "상장",
    "english": "Listing",
    "explanation": "회사 주식을 거래소에서 사고팔 수 있게 등록하는 것",
    "example": {
      "sentence": "상장 예비심사를 중단하거나, 심사의 문턱을 넘었음에도 수요예측 단계에서 상장 준비를 접는 기업이 증가했다.",
      "underline": {
        "start": 0,
        "end": 2,
        "text": "상장"
      },
      "source_type": "news",
      "source_title": "두달간 'IPO 철회' 10곳 상장 주춤하는 이유",
      "publisher": "아시아경제",
      "published_at": "2026-11-27",
      "source_url": "https://view.asiae.co.kr/article/2026112610312595236"
    },
    "related": [
      "유상증자",
      "청약",
      "거래정지"
    ]
  }
]

export const SAMPLE_QUESTIONS = [
  {
    "question_id": 9001,
    "term": "지수",
    "level": "하수",
    "qtype": "meaning",
    "prompt": "투자자별로는 외국인과 기관이 각각 1조597억원, 2520억원을 순매수하며 지수 상승을 견인했다.",
    "materials": {
      "sentence": "투자자별로는 외국인과 기관이 각각 1조597억원, 2520억원을 순매수하며 지수 상승을 견인했다.",
      "source_type": "news",
      "source_title": "코스피, 외국인 1조원 순매수에 4915선 회복 코스닥 8%대 폭등",
      "publisher": "EBN",
      "published_at": "2026-11-27",
      "source_url": "https://www.ebn.co.kr/news/articleView.html?idxno=1733265",
      "underline": {
        "start": 42,
        "end": 44,
        "text": "지수"
      }
    },
    "choices": [
      "외국인과 기관이 하루 동안 순매수한 금액을 합친 값",
      "여러 종목의 가격 변화를 하나의 숫자로 나타낸 지표",
      "하루 동안 시장에서 거래된 주식의 총수량",
      "한 종목이 그날 마지막으로 거래된 가격"
    ],
    "retry": true
  },
  {
    "question_id": 9002,
    "term": "주식",
    "level": "중수",
    "qtype": "result",
    "prompt": "다음 문장에서 주식을 산 A씨에게 생기는 변화는?",
    "materials": {
      "sentence": "개인 투자자 A씨가 B사 주식 100주를 샀다.",
      "source_type": "example",
      "source_title": null,
      "publisher": null,
      "published_at": null,
      "source_url": null
    },
    "choices": [
      "B사로부터 정해진 날에 원금과 이자를 돌려받게 됨",
      "B사가 빚을 갚지 못하면 대신 갚을 책임이 생김",
      "B사의 주주가 되어 회사가 배당을 하면 받을 수 있게 됨",
      "산 금액만큼은 예금자보호로 보장됨"
    ],
    "retry": false
  },
  {
    "question_id": 9003,
    "term": "코스피",
    "level": "하수",
    "qtype": "blank",
    "prompt": "유가증권시장 대형주가 일제히 오르면서 (   )가 4% 넘게 상승했다.",
    "materials": {
      "sentence": "유가증권시장 대형주가 일제히 오르면서 (   )가 4% 넘게 상승했다.",
      "source_type": "example",
      "source_title": null,
      "publisher": null,
      "published_at": null,
      "source_url": null
    },
    "choices": [
      "코스닥",
      "나스닥",
      "환율",
      "코스피"
    ],
    "retry": false
  },
  {
    "question_id": 9004,
    "term": "코스닥",
    "level": "하수",
    "qtype": "meaning",
    "prompt": "당사는 본 주요사항보고서 제출일 현재 한국거래소 코스닥시장 주권상장법인이며, 합병 후에도 코스닥시장 상장법인으로서의 지위를 유지합니다.",
    "materials": {
      "sentence": "당사는 본 주요사항보고서 제출일 현재 한국거래소 코스닥시장 주권상장법인이며, 합병 후에도 코스닥시장 상장법인으로서의 지위를 유지합니다.",
      "source_type": "disclosure",
      "source_title": "HLB바이오스텝 주요사항보고서(회사합병결정)",
      "publisher": "DART",
      "published_at": "2026-11-30",
      "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261130001271",
      "underline": {
        "start": 27,
        "end": 32,
        "text": "코스닥시장"
      }
    },
    "choices": [
      "한국거래소의 대표 시장으로 대형 기업이 많이 상장된 유가증권시장",
      "거래소에 상장되지 않은 주식을 사고파는 장외시장",
      "한국거래소가 운영하는 기술·성장 기업 중심의 주식시장",
      "미국의 기술주 중심 주식시장"
    ],
    "retry": false
  },
  {
    "question_id": 9005,
    "term": "상장",
    "level": "하수",
    "qtype": "blank",
    "prompt": "당사 주식은 증권시장에 (   )되어 있지 않아 주주 여러분께서 보유 주식을 처분하실 방법이 제한적입니다.",
    "materials": {
      "sentence": "당사 주식은 증권시장에 (   )되어 있지 않아 주주 여러분께서 보유 주식을 처분하실 방법이 제한적입니다.",
      "source_type": "disclosure",
      "source_title": "SK 주요사항보고서(주식교환ㆍ이전결정)",
      "publisher": "DART",
      "published_at": "2026-11-30",
      "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261130001597"
    },
    "choices": [
      "공시",
      "상장",
      "배당",
      "등기"
    ],
    "retry": false
  }
]

export const SAMPLE_ANSWERS = {
  "9001": {
    "answer": "2",
    "explanation": "지수는 여러 종목의 가격 변화를 기준 시점과 비교해 하나의 숫자로 나타낸 지표로, 시장 전체 흐름을 볼 때 사용. 외국인과 기관이 주식을 많이 사들여 시장 전체 주가가 올랐다는 뜻\n1번은 지수를 끌어올린 원인으로 쓰인 순매수 금액\n3번은 '거래량'에 대한 설명\n4번은 '종가'에 대한 설명. 지수는 한 종목이 아닌 여러 종목을 함께 반영"
  },
  "9002": {
    "answer": "3",
    "explanation": "주식을 사면 그 회사의 주주가 됨. 회사가 이익의 일부를 나눠 주는 배당을 결정하면, 주주는 보유 주식 수에 비례해 배당을 받음\n1번은 '채권'을 산 경우. 주식에는 정해진 날에 원금을 돌려받는 약속이 없음\n2번은 오개념. 주주의 책임은 산 주식 금액까지로 한정되며(유한책임), 회사 빚을 대신 갚지 않음\n4번은 오개념. 예금자보호는 은행 예금 등에 적용되며 주식에는 적용되지 않음"
  },
  "9003": {
    "answer": "4",
    "explanation": "유가증권시장 종목의 주가가 오르면 이 시장 전체의 흐름을 나타내는 코스피가 상승. 문장의 '유가증권시장'이 정답을 고르는 단서\n1번 코스닥은 코스닥시장 종목의 흐름을 나타내는 지수로, 유가증권시장 대형주의 움직임을 반영하지 않음\n2번 나스닥은 미국의 기술주 중심 주식시장\n3번 환율은 두 나라 돈의 교환 비율로, 주가의 흐름을 나타내는 지표가 아님"
  },
  "9004": {
    "answer": "3",
    "explanation": "코스닥시장은 한국거래소가 운영하는 주식시장 가운데 기술·성장 기업 중심의 시장. 문장은 회사가 합병한 뒤에도 코스닥시장 상장 회사로 남는다는 뜻\n1번은 '유가증권시장'에 대한 설명. 이 시장의 지수가 코스피\n2번은 '장외시장'에 대한 설명. 문장의 회사는 거래소에 상장된 법인\n4번은 '나스닥'에 대한 설명. 코스닥은 나스닥을 본떠 만든 국내 시장"
  },
  "9005": {
    "answer": "2",
    "explanation": "상장되지 않은 주식은 증권시장에서 거래되지 않으므로, 주주가 주식을 팔려면 살 사람을 직접 찾아야 해 처분이 어려움. 문장의 '처분하실 방법이 제한적'이라는 표현이 정답의 단서\n1번 공시는 회사가 정보를 알리는 것으로, 주식을 팔 수 있는지와 직접 관계없음\n3번 배당은 회사 이익을 주주에게 나눠 주는 것\n4번 등기는 재산이나 회사 정보를 공적 장부에 올리는 절차로, 주식 거래 가능 여부와 관계없음"
  }
}
