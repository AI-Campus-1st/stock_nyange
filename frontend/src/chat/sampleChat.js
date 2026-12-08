// 챗봇 개발 모드 예시 답변
// - 챗봇 API가 없거나(404·405), LLM 키가 없는 로컬 백엔드에서 503 LLM_UNAVAILABLE이 올 때 사용
// - 응답 형식은 POST /api/chat(ChatOut)과 같음. term_notes는 #219 PR 명세(챗봇 단어 사전 보조정보 표시 명세서) 형식
// - 영어 이름·분류 값은 화면 확인용 예시. 실제 값은 API 응답을 사용

const SAMPLE_KEY = 'stocknyange.chatSample'
const DAILY_LIMIT = 20

// 계정 화면 개발 패널의 [챗봇 예시 답변 사용] 설정. 기본값은 사용
export function getChatSample() {
  try {
    return localStorage.getItem(SAMPLE_KEY) !== 'off'
  } catch {
    return true
  }
}

export function setChatSample(on) {
  try {
    localStorage.setItem(SAMPLE_KEY, on ? 'on' : 'off')
  } catch {
    // 저장소를 쓸 수 없는 환경이면 기본값 유지
  }
}

const LESSON_SOURCE = { n: 1, source_type: 'lesson', label: '학습 자료', publisher: '스톡냥이 학습 자료', published_at: '2026-12-08' }

const SAMPLES = [
  {
    match: '환율',
    answer: '환율은 다른 나라 돈과 바꿀 때의 교환 비율이다냥.',
    answer_type: 'answer',
    sources: [{ ...LESSON_SOURCE, title: '용어 사전: 환율', url: '/glossary/환율' }],
    term_notes: [{ term: '환율', english: 'Exchange Rate', category: '금융·경제', subcategory: '환율·국제수지' }],
  },
  {
    match: '거래정지',
    answer:
      '거래정지는 거래소가 한 종목의 매매를 잠시 멈추는 조치다냥.\n공시 제도에서는 중요한 내용을 공시해야 할 때 투자자가 확인할 시간을 주려고 매매를 멈추는 경우를 말한다냥.',
    answer_type: 'answer',
    sources: [{ ...LESSON_SOURCE, title: '용어 사전: 거래정지', url: '/glossary/거래정지' }],
    term_notes: [
      { term: '거래정지', english: 'Trading Halt', category: '주식·시장', subcategory: '매매·거래제도' },
      { term: '거래정지', english: 'Trading Halt', category: '기업·공시', subcategory: '공시 제도' },
    ],
  },
  {
    match: '코스피',
    answer: '코스피는 유가증권시장에 상장된 기업 전체의 주가 흐름을 하나로 나타낸 지수다냥.',
    answer_type: 'answer',
    sources: [{ ...LESSON_SOURCE, title: '용어 사전: 코스피', url: '/glossary/코스피' }],
    term_notes: [{ term: '코스피', english: 'KOSPI', category: '주식·시장', subcategory: null }],
  },
  {
    match: '오늘 배운',
    answer:
      '오늘은 주식, 지수, 코스피, 코스닥, 상장 5개 단어를 배웠다냥. 지수는 여러 종목의 가격 흐름을 하나의 숫자로 묶어 보여 준다냥.\n코스피와 코스닥은 각각 유가증권시장과 코스닥시장의 대표 지수다냥.',
    answer_type: 'answer',
    sources: [{ ...LESSON_SOURCE, title: '1장 주식과 시장 지수', url: '/lesson/1?mode=review' }],
    term_notes: [],
  },
  {
    match: '사도 돼',
    answer: '사거나 팔지에 대한 판단은 알려 줄 수 없다냥. 관련 용어나 공시가 궁금하면 같이 알아보자냥.',
    answer_type: 'advice',
    sources: [],
    term_notes: [],
  },
]

const FALLBACK = {
  answer:
    '[일반 설명] 스톡냥이 자료에서 근거를 찾지 못해 일반적인 내용으로 설명한다냥.\n개발 모드 예시 답변이다냥. 실제 답변은 챗봇 API가 연결되면 표시된다냥.',
  answer_type: 'general',
  sources: [],
  term_notes: [],
}

let remaining = DAILY_LIMIT

// 질문에 들어 있는 낱말로 예시 답변 고르기. 남은 질문 횟수도 실제처럼 1씩 줄임
export function sampleAnswer(question) {
  remaining = Math.max(remaining - 1, 0)
  const found = SAMPLES.find((s) => question.includes(s.match)) ?? FALLBACK
  const { answer, answer_type, sources, term_notes } = found
  return { answer, answer_type, sources, term_notes, remaining_today: remaining }
}
