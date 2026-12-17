// 접고 펼치는 장 목록(도전 탭, 학습 탭 레슨 목록)에서 펼친 장 번호 목록을 이 브라우저(localStorage)에 기억
// - storageKey마다 따로 저장. 저장값이 없거나 깨졌으면 모두 접힘
import { useState } from 'react'

function readOpenChapters(storageKey) {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey))
    return Array.isArray(saved) ? saved.filter(Number.isInteger) : []
  } catch {
    return []
  }
}

export function useOpenChapters(storageKey) {
  // 함수를 넘겨 첫 렌더 때 한 번만 읽음
  const [openChapters, setOpenChapters] = useState(() => readOpenChapters(storageKey))
  const toggleChapter = (no) => {
    setOpenChapters((prev) => {
      const next = prev.includes(no) ? prev.filter((n) => n !== no) : [...prev, no]
      try {
        localStorage.setItem(storageKey, JSON.stringify(next))
      } catch {
        // 저장할 수 없는 환경(사생활 보호 모드 등)이면 이번 화면에서만 유지
      }
      return next
    })
  }
  return { openChapters, toggleChapter }
}
