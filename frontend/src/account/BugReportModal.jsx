// POP-09 버그 제보
// - 분류 선택 + 내용(1~2000자). 내용이 비어 있으면 [보내기] 비활성
// - 직전에 보던 화면 ID와 앱 버전은 화면에 보이지 않게 자동 첨부
// - 하루 10건 초과 문구(429)는 서버가 보낸 message를 그대로 표시
// - 성공하면 onDone 호출 (닫기와 토스트는 계정 화면에서 처리)
import { useState } from 'react'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'
import { version as APP_VERSION } from '../../package.json'

// 분류: 서버에는 코드(code)를 보내고 화면에는 문구(label)를 표시 (bug_reports.category)
const CATEGORIES = [
  { code: 'error', label: '오류가 나요' },
  { code: 'display', label: '화면이 이상해요' },
  { code: 'content', label: '문제·단어 내용이 틀려요' },
  { code: 'other', label: '기타' },
]
const CONTENT_MAX = 2000

export default function BugReportModal({ screenId, onClose, onDone }) {
  const [category, setCategory] = useState(CATEGORIES[0].code)
  const [content, setContent] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  // 공백만 입력한 경우도 빈 내용으로 취급
  const empty = content.trim() === ''

  async function send() {
    setBusy(true)
    setError(null)
    try {
      await withDevFallback(() => api.bugReport(category, content.trim(), screenId, APP_VERSION), {})
      onDone()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  return (
    <Modal title="버그 제보" onClose={onClose}>
      <fieldset className="survey">
        <legend className="small">분류</legend>
        <div className="chips">
          {CATEGORIES.map((c) => (
            <button key={c.code} type="button" aria-pressed={category === c.code} onClick={() => setCategory(c.code)}>
              {c.label}
            </button>
          ))}
        </div>
      </fieldset>
      <textarea
        aria-label="제보 내용"
        placeholder="어떤 화면에서 무엇을 하다가 생겼는지 적어 주세요. 개인정보는 적지 말아 주세요"
        value={content}
        onChange={(e) => setContent(e.target.value)}
        maxLength={CONTENT_MAX}
        rows={6}
      />
      <p className="small muted counter">
        {content.length}/{CONTENT_MAX}
      </p>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      <div className="modal-actions">
        <button type="button" onClick={onClose} disabled={busy}>
          취소
        </button>
        <button type="button" className="primary" onClick={send} disabled={empty || busy}>
          보내기
        </button>
      </div>
    </Modal>
  )
}
