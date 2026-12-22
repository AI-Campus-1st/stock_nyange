// 드래그로 패널 크기 조절 (오른쪽 아래가 고정된 패널용, CMP-01-E02)
// - size: { w, h } (px). null이면 CSS 기본 크기 사용
// - dragProps(x, y): 손잡이 요소에 붙이는 이벤트. x면 폭, y면 높이를 바꿈
// - 최소·최대 크기는 CSS(min/max-width·height)가 제한하므로 여기서는 음수만 막음
// - stepBy(dw, dh): 키보드(화살표)로 조금씩 조절
import { useRef, useState } from 'react'

export default function usePanelResize(panelRef) {
  const [size, setSize] = useState({ w: null, h: null })
  const start = useRef(null) // 드래그를 시작한 순간의 포인터 위치와 패널 크기. 드래그 중이 아니면 null

  function resizeTo(w, h) {
    setSize((s) => ({ w: w === null ? s.w : Math.max(0, w), h: h === null ? s.h : Math.max(0, h) }))
  }

  function dragProps(x, y) {
    const stop = () => {
      start.current = null
    }
    return {
      onPointerDown(e) {
        // 마우스 오른쪽 버튼과 손잡이 안의 버튼([닫기])은 드래그로 보지 않음
        if (e.button !== 0 || e.target.closest('button')) return
        const rect = panelRef.current.getBoundingClientRect()
        start.current = { px: e.clientX, py: e.clientY, w: rect.width, h: rect.height }
        // 포인터가 손잡이 밖으로 나가도 이동 이벤트를 계속 받음
        e.currentTarget.setPointerCapture(e.pointerId)
      },
      onPointerMove(e) {
        const s = start.current
        if (!s) return
        // 오른쪽 아래가 고정이므로 왼쪽·위로 움직인 만큼 커짐
        resizeTo(x ? s.w + s.px - e.clientX : null, y ? s.h + s.py - e.clientY : null)
      },
      onPointerUp: stop,
      onPointerCancel: stop,
    }
  }

  function stepBy(dw, dh) {
    const rect = panelRef.current.getBoundingClientRect()
    resizeTo(dw ? rect.width + dw : null, dh ? rect.height + dh : null)
  }

  return { size, setSize, dragProps, stepBy }
}
