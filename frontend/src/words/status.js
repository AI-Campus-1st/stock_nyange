// 단어장 단어 상태 (user_words.status, new는 user_words에 없는 단어)
// - new: 아직 레슨에서 배우지 않은 단어
// - untested: 시작한 레슨의 단어지만 아직 답하지 않음 (틀린 문항·복습 문항에 밀려 카드와 테스트가 다음 레슨으로 넘어간 단어 포함)
// - retry: 틀렸거나 건너뛰어 다음 테스트에 다시 나옴
// - correct: 맞힘 (5일, 15일, 30일 뒤 같은 단어의 다른 문항으로 복습)
export const STATUS_LABEL = { new: '배우기 전', untested: '테스트 전', retry: '다시 나올 예정', correct: '맞힘' }

// 상태 필터 탭 순서 (screen_spec SCR-03-E02)
export const STATUS_FILTERS = [
  { id: 'all', label: '전체' },
  { id: 'untested', label: '테스트 전' },
  { id: 'retry', label: '다시 나올 예정' },
  { id: 'correct', label: '맞힘' },
  { id: 'new', label: '배우기 전' },
]

export const CHAPTERS = [
  { no: 1, title: '주식' },
  { no: 2, title: '금융' },
  { no: 3, title: '공시' },
]
