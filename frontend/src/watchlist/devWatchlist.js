// 관심 종목 개발 모드 저장소 (관심 종목·종목 검색 API 구현 전)
// - 관심 종목 관리(SCR-06)와 프로필 화면 관심 종목(SCR-08-E07)이 같은 목록을 보도록 localStorage 한 곳에 보관
// - useDevWatchlist: 목록이 바뀌면 이 훅을 쓰는 모든 화면이 다시 그려짐 (useSyncExternalStore)
// - 서버가 할 검사(30종목, 중복, 없는 종목)를 같은 오류 코드로 흉내 냄
import { useSyncExternalStore } from 'react'
import { SAMPLE_STOCKS } from './sampleStocks.js'

const KEY = 'stocknyange.devWatchlist'
export const WATCHLIST_LIMIT = 30
const SEARCH_LIMIT = 10

// 처음 상태: 프로필 화면 예시 4종목. 에이피알은 "데이터 부족" 표시 확인용 예시
const INITIAL = [
  { code: '005930', added_on: '2026-12-08', data_status: 'ok' },
  { code: '047050', added_on: '2026-12-08', data_status: 'ok' },
  { code: '051900', added_on: '2026-12-08', data_status: 'ok' },
  { code: '278470', added_on: '2026-12-08', data_status: 'insufficient' },
]

const listeners = new Set()
let cache = null

function stockOf(code) {
  return SAMPLE_STOCKS.find((s) => s.code === code)
}

function read() {
  if (cache) return cache
  let rows = INITIAL
  try {
    const saved = JSON.parse(localStorage.getItem(KEY))
    if (Array.isArray(saved)) rows = saved
  } catch {
    // 저장소를 쓸 수 없거나 값이 깨졌으면 처음 상태
  }
  // 목록 항목 = 종목 정보 + 등록일·데이터 상태 (GET /api/me/watchlist 항목 모양)
  cache = rows.filter((r) => stockOf(r.code)).map((r) => ({ ...stockOf(r.code), ...r }))
  return cache
}

function write(items) {
  cache = items
  try {
    localStorage.setItem(KEY, JSON.stringify(items.map(({ code, added_on, data_status }) => ({ code, added_on, data_status }))))
  } catch {
    // 저장하지 못해도 이 창에서는 유지
  }
  listeners.forEach((fn) => fn())
}

function subscribe(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function useDevWatchlist() {
  return useSyncExternalStore(subscribe, read)
}

export function devWatchlist() {
  return { items: read(), limit: WATCHLIST_LIMIT }
}

function appError(code, message) {
  const e = new Error(message)
  e.code = code
  return e
}

function todayKst() {
  // 한국 시간 기준 오늘 (UTC + 9시간)
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10)
}

export function devAdd(code) {
  const items = read()
  const stock = stockOf(code)
  if (!stock) throw appError('STOCK_NOT_FOUND', '일치하는 종목이 없어요. 종목명이나 6자리 코드를 확인해 주세요')
  if (items.some((s) => s.code === code)) throw appError('ALREADY_IN_WATCHLIST', '이미 등록한 종목이에요')
  if (items.length >= WATCHLIST_LIMIT) throw appError('WATCHLIST_FULL', '최대 30종목까지 등록할 수 있어요')
  const item = { ...stock, added_on: todayKst(), data_status: 'ok' }
  write([...items, item])
  return item
}

export function devRemove(code) {
  write(read().filter((s) => s.code !== code))
}

// GET /api/stocks/search 응답 모양: 종목명 부분 일치 또는 코드 앞자리 일치, 최대 10개
// 종목명은 영문 대소문자 구분 없이 부분 일치 (서버 검색 API와 같은 규칙)
export function devSearch(q) {
  const lower = q.toLowerCase()
  const items = SAMPLE_STOCKS.filter((s) => s.name.toLowerCase().includes(lower) || s.code.startsWith(q))
    .slice(0, SEARCH_LIMIT)
    .map(({ code, name, market }) => ({ code, name, market }))
  return { items }
}
