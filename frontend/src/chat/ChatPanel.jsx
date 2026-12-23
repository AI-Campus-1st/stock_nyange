// CMP-01 챗봇 창 (screen_spec 15절)
// - E02 머리글(마스코트, "냥이에게 질문하기", [닫기])과 안내, E03 검색 범위 안내
//   크기 조절: 머리글을 위아래로 끌면 높이, 왼쪽 가장자리를 끌면 폭, 왼쪽 위 모서리를 끌면 둘 다. 머리글은 항상 보임
// - E04 추천 질문: 대화가 비어 있을 때만
// - E06 대화 영역: 질문 → 답변(ChatAnswer). 처음 열 때 GET /api/chat/history로 이전 대화 복원
// - E08 입력창(500자, 아래에 공백 포함 글자 수 N/500), E09 오늘 남은 질문 N회 (답변 응답의 remaining_today. 첫 답변 전에는 알 수 없어 표시하지 않음)
// - 오류: LLM 실패·기타 오류는 해당 질문에만 안내 + [다시 시도], 하루 한도(429 RATE_LIMITED)는 입력창 비활성
// - 근거 없음 답변이 마지막 답변이면 [일반 정보 찾아보기] 버튼 → 같은 질문을 웹 검색으로 다시 요청 (#257)
// - 창을 닫아도 대화를 유지하도록 ChatbotButton이 이 컴포넌트를 지우지 않고 숨김(hidden)
import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { IconClose } from '../components/icons.jsx'
import usePanelResize from '../hooks/usePanelResize.js'
import ChatAnswer from './ChatAnswer.jsx'
import { getChatSample, sampleAnswer } from './sampleChat.js'

const MAX_CHARS = 500
const MIN_OPEN_HEIGHT = 240 // 이보다 낮게 줄인 채 닫았으면 다시 열 때 기본 높이로 표시 (px)
const KEY_STEP = 40 // 화살표 키 1번에 바뀌는 크기 (px)
const SUGGESTIONS = ['오늘 배운 내용 요약해 줘', '전환사채가 뭐야?', '관리종목은 어떻게 지정돼?']

// 개발 서버에서 예시 답변으로 대체할 오류인지
// - API가 없거나 백엔드가 꺼진 경우(notImplemented)
// - LLM 키가 없는 로컬 백엔드의 503 LLM_UNAVAILABLE (계정 화면 개발 패널에서 끌 수 있음)
function shouldUseSample(error) {
  if (error.notImplemented) return true
  return import.meta.env.DEV && error.code === 'LLM_UNAVAILABLE' && getChatSample()
}

let nextId = 1

export default function ChatPanel({ open, onClose }) {
  // 메시지 하나: { id, question, web(웹 검색 요청 여부), status: 'pending' | 'done' | 'failed', turn(답변), error }
  const [messages, setMessages] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [remaining, setRemaining] = useState(null)
  const [text, setText] = useState('')
  const panelRef = useRef(null)
  const inputRef = useRef(null)
  const endRef = useRef(null)
  const { size, setSize, dragProps, stepBy } = usePanelResize(panelRef)

  // 처음 열 때 한 번만 이전 대화 복원. 실패하면 빈 대화로 시작
  useEffect(() => {
    if (!open || loaded) return
    let alive = true
    api
      .chatHistory()
      .then((turns) => {
        if (!alive) return
        // 웹 검색 답변(answer_type 'web')은 웹 검색 요청에만 저장되므로, 질문 앞 "일반 정보 찾아보기:" 표시도 함께 복원
        setMessages(
          turns.map((t) => ({ id: nextId++, question: t.question, web: t.answer_type === 'web', status: 'done', turn: t })),
        )
      })
      .catch(() => {})
      .finally(() => alive && setLoaded(true))
    return () => {
      alive = false
    }
  }, [open, loaded])

  // 열릴 때 입력창에 포커스. 머리글만 남긴 채 닫았으면 높이를 기본으로 되돌림
  useEffect(() => {
    if (!open) return
    setSize((s) => (s.h !== null && s.h < MIN_OPEN_HEIGHT ? { ...s, h: null } : s))
    inputRef.current?.focus()
  }, [open, setSize])

  // 새 메시지가 생기면 맨 아래로 스크롤
  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ block: 'end' })
  }, [messages, open])

  const update = (id, patch) => setMessages((list) => list.map((m) => (m.id === id ? { ...m, ...patch } : m)))

  async function ask(question, retryId, web = false) {
    const id = retryId ?? nextId++
    if (retryId) update(id, { status: 'pending', error: null })
    else setMessages((list) => [...list, { id, question, web, status: 'pending' }])
    try {
      let turn
      try {
        turn = await api.chatAsk(question, web)
      } catch (e) {
        if (!shouldUseSample(e)) throw e
        turn = sampleAnswer(question)
      }
      update(id, { status: 'done', turn })
      setRemaining(turn.remaining_today)
    } catch (e) {
      if (e.code === 'RATE_LIMITED') {
        // 한도 초과: 질문을 대화에서 빼고 입력창 비활성
        setMessages((list) => list.filter((m) => m.id !== id))
        setRemaining(0)
        return
      }
      const error = e.code === 'LLM_UNAVAILABLE' ? '답변을 만들지 못했어요' : e.message
      update(id, { status: 'failed', error })
    }
  }

  function submit(e) {
    e.preventDefault()
    const question = text.trim()
    if (!question) return
    setText('')
    ask(question)
  }

  const busy = messages.some((m) => m.status === 'pending')
  const exhausted = remaining === 0
  // 서버는 마지막 답변이 같은 질문의 근거 없음일 때만 웹 검색을 받으므로 마지막 메시지에만 버튼
  const lastId = messages.at(-1)?.id

  // 끌어서 바꾼 크기를 CSS 변수로 전달. 바꾸지 않았으면 CSS 기본값 사용
  const sizeVars = {
    ...(size.w !== null && { '--chat-w': `${size.w}px` }),
    ...(size.h !== null && { '--chat-h': `${size.h}px` }),
  }
  function resizeByKey(e, dirs) {
    const step = dirs[e.key]
    if (!step) return
    e.preventDefault() // 화살표 키로 화면이 스크롤되지 않게 함
    stepBy(...step)
  }

  return (
    <section
      ref={panelRef}
      className={`chat-panel${size.h !== null ? ' is-resized' : ''}`}
      style={sizeVars}
      role="dialog"
      aria-label="냥이에게 질문하기"
      hidden={!open}
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
    >
      <header className="chat-head" {...dragProps(false, true)}>
        <span
          className="chat-grip"
          role="separator"
          aria-orientation="horizontal"
          aria-label="챗봇 창 높이 조절"
          aria-valuenow={Math.round(size.h ?? window.innerHeight)}
          tabIndex={0}
          onKeyDown={(e) => resizeByKey(e, { ArrowUp: [0, KEY_STEP], ArrowDown: [0, -KEY_STEP] })}
        />
        <img src="/icons/mascot_face.webp" alt="" width="32" height="32" draggable={false} />
        <strong>냥이에게 질문하기</strong>
        <button type="button" className="icon-button" onClick={onClose} aria-label="챗봇 닫기">
          <IconClose />
        </button>
      </header>
      <span
        className="chat-resize-x"
        role="separator"
        aria-orientation="vertical"
        aria-label="챗봇 창 폭 조절"
        aria-valuenow={Math.round(size.w ?? 480)}
        tabIndex={0}
        onKeyDown={(e) => resizeByKey(e, { ArrowLeft: [KEY_STEP, 0], ArrowRight: [-KEY_STEP, 0] })}
        {...dragProps(true, false)}
      />
      <span className="chat-resize-xy" aria-hidden="true" {...dragProps(true, true)} />
      <p className="chat-guide small muted">
        매매 권유 없이 학습 자료와 공식 문서를 근거로 답해요
        <br />
        학습 자료·공시·보도자료에서 찾아요
      </p>

      <div className="chat-body" aria-live="polite">
        {loaded && messages.length === 0 && (
          <div className="chips chat-suggestions">
            {SUGGESTIONS.map((q) => (
              <button key={q} type="button" disabled={exhausted} onClick={() => ask(q)}>
                {q}
              </button>
            ))}
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className="chat-turn">
            <p className="chat-bubble chat-bubble-question">{m.web ? `일반 정보 찾아보기: ${m.question}` : m.question}</p>
            {m.status === 'pending' && (
              <p className="muted small">{m.web ? '냥이가 웹에서 찾고 있어요' : '냥이가 자료를 찾고 있어요'}</p>
            )}
            {m.status === 'done' && (
              <ChatAnswer
                turn={m.turn}
                onNavigate={onClose}
                onWebSearch={m.id === lastId && !busy && !exhausted ? () => ask(m.question, undefined, true) : null}
              />
            )}
            {m.status === 'failed' && (
              <div className="notice warn small chat-failed" role="alert">
                <span>{m.error}</span>
                <button type="button" className="small-button" onClick={() => ask(m.question, m.id, m.web)}>
                  다시 시도
                </button>
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form className="chat-input" onSubmit={submit}>
        {exhausted && <p className="small muted">오늘 질문 횟수를 모두 사용했어요</p>}
        {!exhausted && remaining !== null && <p className="small muted">오늘 남은 질문 {remaining}회</p>}
        <div className="chat-input-row">
          <input
            ref={inputRef}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={MAX_CHARS}
            placeholder="개인 정보는 입력하지 마세요"
            aria-label="질문 입력"
            disabled={exhausted}
          />
          <button type="submit" className="primary" disabled={exhausted || busy || !text.trim()}>
            보내기
          </button>
        </div>
        {/* 공백 포함 글자 수. 입력창 maxLength로 500자를 넘길 수 없고, 서버는 앞뒤 공백을 지운 뒤 500자 이하인지 확인 */}
        <p className={`small chat-count ${text.length >= MAX_CHARS ? 'is-full' : 'muted'}`} aria-live="polite">
          {text.length}/{MAX_CHARS}
        </p>
      </form>
    </section>
  )
}
