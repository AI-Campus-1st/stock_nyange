// POP-03 회원탈퇴 확인
// - "탈퇴 내용을 확인했어요"를 체크해야 [탈퇴] 활성
// - 떠나는 이유(복수 선택)와 의견(500자 이하)은 선택 사항. 서버는 회원 정보와 연결하지 않고 익명 저장
// - 성공하면 onDone 호출 (로그아웃, 학습 탭 이동, 토스트는 계정 화면에서 처리)
import { useState } from 'react'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'

// [서버에 보내는 사유 코드, 화면 문구]. 코드는 관리자 웹 집계(admin_core/analytics.py)와 같음
const REASONS = [
  ['too_hard', '내용이 어려워요'],
  ['too_easy', '내용이 너무 쉬워요'],
  ['no_time', '시간이 없어요'],
  ['not_useful', '투자에 도움이 안 돼요'],
  ['bugs', '오류·불편이 많아요'],
  ['other_service', '다른 서비스를 써요'],
  ['privacy', '개인정보가 걱정돼요'],
  ['other', '기타'],
]
const COMMENT_MAX = 500

export default function WithdrawModal({ onClose, onDone }) {
  const [agreed, setAgreed] = useState(false)
  // Set: 같은 값을 한 번만 담는 묶음. 체크한 이유를 넣고 빼기 쉬움
  const [reasons, setReasons] = useState(new Set())
  const [comment, setComment] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  function toggleReason(reason) {
    // state는 직접 고치지 않고 새 Set을 만들어 교체 (React가 바뀐 것을 알아차리도록)
    setReasons((prev) => {
      const next = new Set(prev)
      if (next.has(reason)) next.delete(reason)
      else next.add(reason)
      return next
    })
  }

  async function withdraw() {
    setBusy(true)
    setError(null)
    try {
      // 화면 순서대로 보내기 위해 REASONS 기준으로 골라냄
      const picked = REASONS.map(([code]) => code).filter((code) => reasons.has(code))
      await withDevFallback(() => api.withdraw(picked, comment.trim() || null), {})
      onDone()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  return (
    <Modal title="회원탈퇴" onClose={onClose}>
      <p className="notice warn">
        탈퇴하면 계정과 학습 기록, 단어장, 도전 기록, 보상·모의 계좌, 관심 종목, 코인·꾸미기 아이템이 모두 삭제되며
        되돌릴 수 없어요
      </p>

      <fieldset className="survey">
        <legend className="small">떠나는 이유를 알려 주시면 서비스 개선에 쓸게요 (선택, 익명)</legend>
        <div className="check-list">
          {REASONS.map(([code, label]) => (
            <label key={code} className="toggle">
              <input type="checkbox" checked={reasons.has(code)} onChange={() => toggleReason(code)} />
              {label}
            </label>
          ))}
        </div>
        <textarea
          aria-label="의견"
          placeholder="의견 (선택)"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          maxLength={COMMENT_MAX}
          rows={3}
        />
        <p className="small muted counter">
          {comment.length}/{COMMENT_MAX}
        </p>
      </fieldset>

      <label className="toggle">
        <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
        탈퇴 내용을 확인했어요
      </label>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      <div className="modal-actions">
        <button type="button" onClick={onClose} disabled={busy}>
          취소
        </button>
        <button type="button" className="danger" onClick={withdraw} disabled={!agreed || busy}>
          탈퇴
        </button>
      </div>
    </Modal>
  )
}
