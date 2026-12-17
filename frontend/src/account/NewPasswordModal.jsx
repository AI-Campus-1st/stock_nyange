// POP-08 새 비밀번호 설정
// - 임시 비밀번호로 로그인한 직후 열림. 닫기 버튼이 없어 저장 전에는 다른 화면을 쓸 수 없음
// - 임시 비밀번호를 현재 비밀번호로 삼아 PUT /api/me/password 호출
//   - 로그인 직후면 로그인에 쓴 임시 비밀번호(tempPassword)를 그대로 사용
//   - 새로고침 등으로 모르면(tempPassword 없음) 임시 비밀번호 입력란 표시
// - 임시 비밀번호와 같은 값은 화면에서 먼저 거절
import { useState } from 'react'
import { api } from '../api.js'
import Modal from '../components/Modal.jsx'
import PasswordInput from './PasswordInput.jsx'
import { MSG, checkNewPassword } from './rules.js'

export default function NewPasswordModal({ tempPassword, onDone }) {
  const [typedTemp, setTypedTemp] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    const current = tempPassword ?? typedTemp
    const problem = current ? checkNewPassword(password, confirm, current, MSG.sameAsTemp) : '임시 비밀번호를 입력해 주세요'
    if (problem) {
      setError(problem)
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api.changePassword(current, password)
      onDone()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <Modal title="새 비밀번호 설정">
      <p>임시 비밀번호로 로그인했어요. 앞으로 쓸 새 비밀번호를 정해 주세요</p>
      <form className="form" onSubmit={submit} noValidate>
        {!tempPassword && (
          <PasswordInput label="임시 비밀번호" value={typedTemp} onChange={setTypedTemp} autoComplete="current-password" />
        )}
        <PasswordInput label="새 비밀번호" value={password} onChange={setPassword} autoComplete="new-password" />
        <PasswordInput label="새 비밀번호 확인" value={confirm} onChange={setConfirm} autoComplete="new-password" />
        <p className="hint small muted">8~64자</p>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="primary block-button" disabled={busy}>
          저장
        </button>
      </form>
    </Modal>
  )
}
