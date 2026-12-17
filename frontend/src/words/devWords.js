// 단어장 개발 모드 대체 (단어장 API 구현 전)
// - 서버가 할 필터·검색·정렬을 예시 단어(sampleWords.js)로 같은 규칙에 따라 계산
// - 계정 화면 개발 패널의 [단어장 빈 상태 보기]를 켜면 배운 단어가 없는 상태로 응답
import { SAMPLE_WORDS } from './sampleWords.js'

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

const words = () => (getWordsEmpty() ? [] : SAMPLE_WORDS)

// GET /api/me/words/summary 응답 모양
export function devSummary() {
  const list = words()
  const count = (status) => list.filter((w) => w.status === status).length
  return { learned: list.length, correct: count('correct'), retry: count('retry'), untested: count('untested') }
}

// GET /api/me/words 응답 모양. params: { status, chapter, q, sort }
export function devList({ status, chapter, q, sort }) {
  let list = words()
  if (status && status !== 'all') list = list.filter((w) => w.status === status)
  if (chapter) list = list.filter((w) => w.chapter_no === Number(chapter))
  if (q) list = list.filter((w) => w.term.includes(q))
  // 최근 배운 순: 배운 날 내림차순, 같은 날이면 원래 순서 / 가나다순: localeCompare('ko')
  const sorted =
    sort === 'name'
      ? [...list].sort((a, b) => a.term.localeCompare(b.term, 'ko'))
      : [...list].sort((a, b) => b.learned_on.localeCompare(a.learned_on))
  return { items: sorted, total: sorted.length }
}
