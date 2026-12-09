// CMP-02 용어 풀이 툴팁 (screen_spec 5절, F-27)
// - 용어에 점선 밑줄. 탭(누르기)·마우스 올림·키보드 포커스 시 1~2문장 풀이 표시
// - 닫기: 다른 곳을 누르거나(포커스 잃음) 마우스가 벗어나거나 Esc
// - 누르기는 열기만 함: 누르면 포커스가 먼저 와서 열리므로, 누르기로 열고 닫기를 바꾸면 바로 다시 닫힘
// - 풀이는 부르는 쪽에서 넘김
// - aria-describedby: 화면 낭독기가 용어를 읽은 뒤 풀이도 함께 읽도록 연결
// - 위치: 풀이 상자가 감싸는 카드(단어 카드·패널·모달·가로 스크롤 표, 없으면 화면) 넓이 안에 들어오도록 너비를 줄이고 좌우 위치를 옮김
//   - 넘치면 모달에 가로 스크롤이 생기고, 스크롤하려고 마우스를 옮기면 툴팁이 닫혀 끝까지 읽을 수 없음
import { useId, useLayoutEffect, useRef, useState } from 'react'

// - nested: 문항 보기처럼 버튼 안에 들어가는 경우. 버튼 안에 버튼을 넣을 수 없어 글자(span)로 그리고
//   마우스 올림·누르기로 엶. 누르면 감싼 버튼(보기 고르기)도 함께 눌림
const BOUNDS = '.word-card, .panel, .modal, .table-scroll, .chat-bubble' // 가까운 순서로 찾는 감싸는 영역 (.table-scroll: 가로 스크롤 표)
const MAX_WIDTH = 260 // 풀이 상자 최대 너비(px)
const GAP = 8 // 감싸는 영역 가장자리와의 여백(px)

export default function TermTip({ term, children, nested = false }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const wrapRef = useRef(null)
  const bodyRef = useRef(null)

  // useLayoutEffect: 풀이 상자가 그려진 직후, 화면에 보이기 전에 크기를 재고 위치를 고침 (깜빡임 없음)
  useLayoutEffect(() => {
    if (!open) return
    const wrap = wrapRef.current
    const body = bodyRef.current
    const area = wrap.closest(BOUNDS)?.getBoundingClientRect() ?? { left: 0, right: document.documentElement.clientWidth }
    const left = area.left + GAP
    const right = area.right - GAP
    // 너비: 감싸는 영역 안쪽 너비를 넘지 않게 (그 안에서 줄 바꿈)
    body.style.maxWidth = `${Math.min(MAX_WIDTH, right - left)}px`
    // 좌우 위치: 용어 왼쪽 끝에서 시작하되, 오른쪽으로 넘치면 왼쪽으로 당기고, 왼쪽으로 넘치면 오른쪽으로 밂
    const anchor = wrap.getBoundingClientRect().left
    const width = body.getBoundingClientRect().width
    let offset = 0
    if (anchor + width > right) offset = right - width - anchor
    if (anchor + offset < left) offset = left - anchor
    body.style.left = `${offset}px`
  }, [open])

  return (
    <span ref={wrapRef} className="term-tip" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      {nested ? (
        <span className="term-tip-term" aria-describedby={open ? id : undefined} onClick={() => setOpen(true)}>
          {term}
        </span>
      ) : (
        <button
          type="button"
          className="term-tip-term"
          aria-describedby={open ? id : undefined}
          aria-expanded={open}
          onClick={() => setOpen(true)}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}
        >
          {term}
        </button>
      )}
      {open && (
        <span ref={bodyRef} role="tooltip" id={id} className="term-tip-body">
          {children}
        </span>
      )}
    </span>
  )
}
