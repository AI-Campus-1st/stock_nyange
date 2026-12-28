// 단어장 개발 모드 대체 (단어장 API 구현 전)
// - 서버가 할 필터·검색·정렬을 예시 단어(sampleWords.js)로 같은 규칙에 따라 계산
// - 계정 화면 개발 패널의 [단어장 빈 상태 보기]를 켜면 배운 단어가 없는 상태(모두 배우기 전)로 응답
import { SAMPLE_NEW_WORDS, SAMPLE_WORDS } from './sampleWords.js'

const EMPTY_KEY = 'stocknyange.wordsEmpty'

export function getWordsEmpty() {
  try {
    return localStorage.getItem(EMPTY_KEY) === 'on'
  } catch {
    return false
  }
}

export function setWordsEmpty(on) {
  try {
    localStorage.setItem(EMPTY_KEY, on ? 'on' : 'off')
  } catch {
    // 저장소를 쓸 수 없는 환경이면 기본값(예시 단어 있음) 유지
  }
}

const toNew = (w) => ({ ...w, status: 'new', learned_on: null, correct_count: 0, wrong_count: 0, history: [] })
// 배운 단어 먼저, 배우기 전 단어는 그 뒤
const learned = () => (getWordsEmpty() ? [] : SAMPLE_WORDS)
const notLearned = () => [...(getWordsEmpty() ? SAMPLE_WORDS : []), ...SAMPLE_NEW_WORDS].map(toNew)

// GET /api/me/words/summary 응답 모양
export function devSummary() {
  const list = learned()
  const count = (status) => list.filter((w) => w.status === status).length
  return { learned: list.length, correct: count('correct'), retry: count('retry'), untested: count('untested') }
}

// GET /api/me/words 응답 모양. params: { status, chapter, q, sort }
export function devList({ status, chapter, q, sort }) {
  let list = [...learned(), ...notLearned()]
  if (status && status !== 'all') list = list.filter((w) => w.status === status)
  if (chapter) list = list.filter((w) => w.chapter_no === Number(chapter))
  if (q) list = list.filter((w) => w.term.includes(q))
  // 배운 단어 먼저. 그 안에서 최근 배운 순(배운 날 내림차순, 같은 날이면 원래 순서) / 가나다순(localeCompare('ko'))
  const isNew = (w) => Number(w.status === 'new')
  const compare =
    sort === 'name'
      ? (a, b) => a.term.localeCompare(b.term, 'ko')
      : (a, b) => (b.learned_on ?? '').localeCompare(a.learned_on ?? '')
  const sorted = [...list].sort((a, b) => isNew(a) - isNew(b) || compare(a, b))
  return { items: sorted, total: sorted.length }
}
