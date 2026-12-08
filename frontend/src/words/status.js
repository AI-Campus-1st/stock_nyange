// 단어장 단어 상태 (user_words.status)
// - untested: 단어 카드는 봤지만 아직 테스트에 안 나옴
// - retry: 틀렸거나 건너뛰어 다음 테스트에 다시 나옴
// - correct: 맞힘
export const STATUS_LABEL = { untested: '테스트 전', retry: '다시 나올 예정', correct: '맞힘' }

// 상태 필터 탭 순서 (screen_spec SCR-03-E02)
export const STATUS_FILTERS = [
  { id: 'all', label: '전체' },
  { id: 'untested', label: '테스트 전' },
  { id: 'retry', label: '다시 나올 예정' },
  { id: 'correct', label: '맞힘' },
]

export const CHAPTERS = [
  { no: 1, title: '주식' },
  { no: 2, title: '금융' },
  { no: 3, title: '공시' },
]
