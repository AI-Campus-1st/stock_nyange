// CMP-02 용어 풀이 툴팁 (screen_spec 5절, F-27)
// - 용어에 점선 밑줄. 탭(누르기)·마우스 올림·키보드 포커스 시 1~2문장 풀이 표시
// - 닫기: 다른 곳을 누르거나(포커스 잃음) 마우스가 벗어나거나 Esc
// - 누르기는 열기만 함: 누르면 포커스가 먼저 와서 열리므로, 누르기로 열고 닫기를 바꾸면 바로 다시 닫힘
// - 풀이는 부르는 쪽에서 넘김 (용어 사전 API GET /api/glossary 연동 전)
// - aria-describedby: 화면 낭독기가 용어를 읽은 뒤 풀이도 함께 읽도록 연결
import { useId, useState } from 'react'

export default function TermTip({ term, children }) {
  const [open, setOpen] = useState(false)
  const id = useId()

  return (
    <span className="term-tip" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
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
      {open && (
        <span role="tooltip" id={id} className="term-tip-body">
          {children}
        </span>
      )}
    </span>
  )
}
