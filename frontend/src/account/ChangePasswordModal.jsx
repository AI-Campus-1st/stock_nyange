// POP-11 비밀번호 변경
// - 현재 비밀번호, 새 비밀번호·확인 입력. 현재 비밀번호와 같은 새 비밀번호는 화면에서 먼저 거절
// - 현재 비밀번호 틀림·시도 횟수 초과 문구는 서버가 보낸 message를 그대로 표시
// - 성공하면 onDone 호출 (닫기와 토스트는 계정 화면에서 처리)
import { useState } from 'react'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'
import PasswordInput from './PasswordInput.jsx'
import { MSG, checkNewPassword } from './rules.js'

export default function ChangePasswordModal({ onClose, onDone }) {
  const [current, setCurrent] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    if (!current) {
      setError('현재 비밀번호를 입력해 주세요')
      return
    }
    const problem = checkNewPassword(password, confirm, current, MSG.sameAsCurrent)
    if (problem) {
      setError(problem)
      return
    }
    setBusy(true)
    setError(null)
    try {
      await withDevFallback(() => api.changePassword(current, password), {})
      onDone()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <Modal title="비밀번호 변경" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <PasswordInput label="현재 비밀번호" value={current} onChange={setCurrent} />
        <PasswordInput label="새 비밀번호" value={password} onChange={setPassword} autoComplete="new-password" />
        <PasswordInput label="새 비밀번호 확인" value={confirm} onChange={setConfirm} autoComplete="new-password" />
        <p className="hint small muted">8~64자</p>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className="modal-actions">
          <button type="button" onClick={onClose} disabled={busy}>
            취소
          </button>
          <button type="submit" className="primary" disabled={busy}>
            변경
          </button>
        </div>
      </form>
    </Modal>
  )
}
