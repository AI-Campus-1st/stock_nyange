// 공통 모달 틀: 어두운 배경 + 상자. 좁은 화면은 아래에서 올라오는 시트, 넓은 화면은 가운데 상자 (CSS .modal)
// - onClose가 있으면 [닫기] 버튼, 배경 누르기, Esc 키로 닫힘
// - onClose가 없으면 닫을 방법이 없음 (POP-08처럼 저장 전에는 다른 화면을 쓸 수 없는 모달)
// - 열릴 때 상자 안 첫 입력 요소로 초점 이동 (키보드·화면 낭독기 사용자 배려)
import { useEffect, useRef } from 'react'
import { IconClose } from './icons.jsx'

export default function Modal({ title, onClose, children, className = '' }) {
  const boxRef = useRef(null)

  useEffect(() => {
    const first = boxRef.current?.querySelector('input, textarea, select, button:not(.close)')
    first?.focus()
  }, [])

  useEffect(() => {
    if (!onClose) return undefined
    function onKey(e) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div
        ref={boxRef}
        className={`modal ${className}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <h2>{title}</h2>
        {children}
        {onClose && (
          <button type="button" className="close" onClick={onClose} aria-label="닫기">
            <IconClose />
          </button>
        )}
      </div>
    </div>
  )
}
