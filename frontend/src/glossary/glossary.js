// 용어 사전 (CMP-02 용어 풀이 툴팁 데이터, F-27)
// - GET /api/glossary를 처음 필요할 때 1번만 불러와 모든 화면이 함께 씀 (모듈 변수 promise에 보관)
// - API가 없거나(개발 서버) 사전이 비어 있으면(개발 모드) 예시 사전(sampleGlossary.js)으로 대체. 예시는 약 90KB라 필요할 때만 내려받음 (import() 동적 불러오기)
// - findTerms: 문장 안에서 사전 용어 위치를 찾음 (긴 용어 먼저, 같은 용어는 처음 1번만)
import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'

const MIN_LENGTH = 2 // 한 글자 용어는 다른 단어 속 글자와 겹치기 쉬워 문장 안 찾기에서 제외

let promise = null

export function loadGlossary() {
  if (!promise) {
    promise = api
      .glossary()
      // 개발 모드에서 사전이 빈 DB(로컬 SQLite 백엔드)면 예시 사전 사용
      .then(async (d) => (import.meta.env.DEV && !d.items.length ? (await import('./sampleGlossary.js')).SAMPLE_GLOSSARY : d.items))
      .catch(async (e) => {
        if (e.notImplemented) return (await import('./sampleGlossary.js')).SAMPLE_GLOSSARY
        promise = null // 실패하면 다음에 다시 시도할 수 있게 비움
        throw e
      })
  }
  return promise
}

// API 대신 받은 사전으로 채움 (관리자 웹 문항 미리보기: 관리자 웹이 DB에서 읽어 넘김)
// - 먼저 호출해야 함: 이미 화면에 그려진 useGlossary는 다시 불러오지 않음
export function setGlossary(items) {
  promise = Promise.resolve(items)
}

// 정규식 특수문자(괄호, 점 등)를 글자 그대로 찾도록 앞에 \ 를 붙임
const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

function buildIndex(items) {
  // 용어 → 사전 행. 같은 용어가 여러 분류에 있으면 첫 행 사용
  const byTerm = new Map()
  items.forEach((it) => {
    if (!byTerm.has(it.term)) byTerm.set(it.term, it)
  })
  // 긴 용어를 앞에 두어 "시가총액"이 "시가"보다 먼저 찾아지게 함
  const terms = [...byTerm.keys()].filter((t) => t.length >= MIN_LENGTH).sort((a, b) => b.length - a.length)
  const pattern = terms.length ? new RegExp(terms.map(escape).join('|'), 'g') : null
  return { byTerm, pattern }
}

// 색인은 사전 목록마다 1번만 만듦 (문항 보기·챗봇 문단처럼 여러 곳이 동시에 써도 정규식을 다시 만들지 않음)
let cached = { items: null, index: null }

function indexOf(items) {
  if (cached.items !== items) cached = { items, index: buildIndex(items) }
  return cached.index
}

// 사전 색인. 불러오기 전이나 실패하면 null (툴팁 없이 글자만 표시)
export function useGlossary() {
  const [items, setItems] = useState(null)
  useEffect(() => {
    let alive = true
    loadGlossary()
      .then((list) => alive && setItems(list))
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [])
  // useMemo: items가 바뀔 때만 색인을 찾음
  return useMemo(() => (items ? indexOf(items) : null), [items])
}

// 문장을 [글자, 용어, 글자, ...] 조각으로 나눔
// - exclude: 용어로 보지 않을 단어. 문자열 1개 또는 배열 (카드의 단어 자신, 풀이 중 문항의 정답 단어 등)
export function findTerms(text, index, exclude) {
  if (!index?.pattern || !text) return [{ text }]
  const skip = new Set([exclude ?? []].flat())
  const parts = []
  const seen = new Set()
  let last = 0
  for (const m of text.matchAll(index.pattern)) {
    const term = m[0]
    if (skip.has(term) || seen.has(term)) continue
    seen.add(term)
    if (m.index > last) parts.push({ text: text.slice(last, m.index) })
    parts.push({ text: term, entry: index.byTerm.get(term) })
    last = m.index + term.length
  }
  if (last < text.length) parts.push({ text: text.slice(last) })
  return parts
}
