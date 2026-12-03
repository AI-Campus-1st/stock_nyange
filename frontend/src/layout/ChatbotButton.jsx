// SCR-00-E07 플로팅 챗봇 버튼과 CMP-01 패널 자리
// - 버튼으로 패널 열기·닫기만 구현. 대화 화면은 F-25(챗봇 API 연동)에서 채움
// - 비로그인 시 버튼 잠금 (챗봇은 로그인 사용자만)
import { useState } from 'react'
import { useAuth } from '../auth.jsx'
import { IconChat, IconClose, IconLock } from '../components/icons.jsx'

export default function ChatbotButton() {
  const { isLoggedIn } = useAuth()
  const [open, setOpen] = useState(false)

  return (
    <>
      {open && (
        <section className="chat-panel" role="dialog" aria-label="냥이 챗봇">
          <header className="chat-head">
            <strong>냥이에게 물어보기</strong>
            <button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label="챗봇 닫기">
              <IconClose />
            </button>
          </header>
          <div className="chat-body">
            {isLoggedIn ? (
              <p className="muted small">대화 화면을 준비 중이에요</p>
            ) : (
              <p className="muted small">로그인하면 냥이에게 질문할 수 있어요</p>
            )}
          </div>
        </section>
      )}
      <button
        type="button"
        className="chat-fab"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={open ? '챗봇 닫기' : '챗봇 열기'}
      >
        {open ? <IconClose /> : <IconChat />}
        {!isLoggedIn && (
          <span className="chat-fab-lock">
            <IconLock />
          </span>
        )}
      </button>
    </>
  )
}
