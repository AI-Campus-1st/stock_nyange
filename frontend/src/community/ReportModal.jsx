// POP-06 커뮤니티 글·댓글 신고 (F-48)
// - 사유 하나 선택 → [신고하기] → POST /api/community/reports
// - 신고는 바로 숨기지 않고 기록만 함. 다음 DB 스캔에서 먼저 다시 판별
// - 완료 토스트 "신고했어요. 확인 후 처리돼요". 이미 신고했으면(409 ALREADY_REPORTED) 서버 안내를 토스트로 보여 주고 신고한 상태로 표시
import { useState } from 'react'
import { api } from '../api.js'
import Modal from '../components/Modal.jsx'
import { useToast } from '../toast.jsx'

const REASONS = [
  { code: 'advice', label: '투자 권유·종목 추천' },
  { code: 'spam', label: '홍보·스팸' },
  { code: 'abuse', label: '욕설·비방' },
  { code: 'privacy', label: '개인정보 노출' },
  { code: 'other', label: '기타' },
]

// target: { post_id } 또는 { comment_id }. onReported: 신고한 상태로 표시
export default function ReportModal({ target, onClose, onReported }) {
  const { showToast } = useToast()
  const [reason, setReason] = useState(null)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    setSending(true)
    setError(null)
    try {
      await api.reportCommunity(target, reason)
      showToast('신고했어요. 확인 후 처리돼요')
      onReported()
    } catch (err) {
      if (err.code === 'ALREADY_REPORTED') {
        showToast(err.message)
        onReported()
      } else {
        setError(err.message)
        setSending(false)
      }
    }
  }

  return (
    <Modal title={target.post_id ? '글 신고' : '댓글 신고'} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <fieldset className="check-list">
          <legend className="small">이유를 하나 골라 주세요</legend>
          {REASONS.map((r) => (
            <label key={r.code} className="toggle">
              <input type="radio" name="communityReportReason" checked={reason === r.code} onChange={() => setReason(r.code)} />
              {r.label}
            </label>
          ))}
        </fieldset>
        <p className="small muted">신고한 사람은 작성자에게 보이지 않아요</p>
        {error && (
          <p className="notice warn small" role="alert">
            {error}
          </p>
        )}
        <div className="modal-actions">
          <button type="button" onClick={onClose}>
            취소
          </button>
          <button type="submit" className="primary" disabled={!reason || sending}>
            신고하기
          </button>
        </div>
      </form>
    </Modal>
  )
}
