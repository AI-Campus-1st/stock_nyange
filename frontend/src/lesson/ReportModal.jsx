// CMP-03-E05 문항 이의 신고 ("문제가 이상해요")
// - 사유 하나 선택 + 선택 의견(200자 이하) → [신고하기] → POST /api/questions/{id}/report
// - 접수 후 토스트 "신고를 접수했어요". 이미 신고한 문항(409 ALREADY_REPORTED)은 "이미 신고한 문제예요"
// - 개발 서버에서는 접수한 것으로 처리
//   - 신고 API가 없을 때 (withDevFallback)
//   - 예시 문항(sampleData 등, DB에 없는 문항 ID)이라 404 QUESTION_NOT_FOUND가 올 때
import { useState } from 'react'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'
import { useToast } from '../toast.jsx'

const REASONS = [
  { code: 'wrong_answer', label: '정답이 틀렸어요' },
  { code: 'ambiguous_choices', label: '보기가 헷갈려요' },
  { code: 'data_mismatch', label: '자료가 맞지 않아요' },
  { code: 'other', label: '기타' },
]
const COMMENT_MAX = 200

export default function ReportModal({ questionId, onClose }) {
  const { showToast } = useToast()
  const [reason, setReason] = useState(null)
  const [comment, setComment] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)

  async function submit(e) {
    // form의 기본 동작(페이지 새로고침)을 막고 직접 전송
    e.preventDefault()
    setSending(true)
    setError(null)
    try {
      await withDevFallback(() => api.reportQuestion(questionId, reason, comment.trim() || null), {})
      showToast('신고를 접수했어요')
      onClose()
    } catch (err) {
      if (import.meta.env.DEV && err.code === 'QUESTION_NOT_FOUND') {
        showToast('신고를 접수했어요 (개발 모드: 예시 문항이라 저장하지 않음)')
        onClose()
      } else if (err.code === 'ALREADY_REPORTED') {
        showToast('이미 신고한 문제예요')
        onClose()
      } else {
        setError(err.message)
        setSending(false)
      }
    }
  }

  return (
    <Modal title="문제가 이상해요" onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <fieldset className="check-list">
          <legend className="small">이유를 하나 골라 주세요</legend>
          {REASONS.map((r) => (
            <label key={r.code} className="toggle">
              <input type="radio" name="reportReason" checked={reason === r.code} onChange={() => setReason(r.code)} />
              {r.label}
            </label>
          ))}
        </fieldset>
        <textarea
          aria-label="의견"
          placeholder="의견 (선택)"
          maxLength={COMMENT_MAX}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <p className="small muted">
          {comment.length} / {COMMENT_MAX}
        </p>
        {error && (
          <p className="notice warn small" role="alert">
            {error}
          </p>
        )}
        <div className="modal-actions">
          <button type="submit" className="primary" disabled={!reason || sending}>
            신고하기
          </button>
        </div>
      </form>
    </Modal>
  )
}
