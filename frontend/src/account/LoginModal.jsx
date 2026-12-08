// POP-01 로그인·가입
// - [로그인] [가입] 탭 전환. 가입 탭에서만 비밀번호 확인 표시
// - 가입은 닉네임·비밀번호 규칙을 화면에서 먼저 검사, 로그인은 빈칸만 검사 (규칙 위반도 "맞지 않아요"로 안내)
// - 서버 오류 문구(로그인 실패, 닉네임 중복, 시도 횟수 초과, 정지 계정 등)는 서버가 보낸 message를 그대로 표시
// - 성공하면 onDone(결과) 호출. 결과의 must_change_password가 true면 임시 비밀번호 로그인 (POP-08로 이어짐)
import { useState } from 'react'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'
import PasswordInput from './PasswordInput.jsx'
import { MSG, NICKNAME_MAX, checkNewPassword, isValidNickname } from './rules.js'

const TABS = [
  { id: 'login', label: '로그인' },
  { id: 'signup', label: '가입' },
]

export default function LoginModal({ initialTab = 'login', onClose, onDone }) {
  const [tab, setTab] = useState(initialTab)
  const [nickname, setNickname] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const isSignup = tab === 'signup'

  function switchTab(next) {
    setTab(next)
    setError(null)
    setConfirm('')
  }

  // 화면에서 먼저 하는 검사. 문제가 없으면 null
  function validate() {
    if (isSignup) {
      if (!isValidNickname(nickname)) return MSG.nicknameRule
      return checkNewPassword(password, confirm)
    }
    if (!nickname || !password) return '닉네임과 비밀번호를 입력해 주세요'
    return null
  }

  async function submit(e) {
    // form의 기본 동작(페이지 새로고침)을 막고 직접 처리
    e.preventDefault()
    const problem = validate()
    if (problem) {
      setError(problem)
      return
    }
    setBusy(true)
    setError(null)
    try {
      const call = isSignup ? () => api.signup(nickname, password) : () => api.login(nickname, password)
      const res = await withDevFallback(call, { nickname, must_change_password: false })
      onDone({ nickname: res.nickname ?? nickname, mustChangePassword: Boolean(res.must_change_password), password })
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <Modal title={isSignup ? '가입' : '로그인'} onClose={onClose}>
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} onClick={() => switchTab(t.id)}>
            {t.label}
          </button>
        ))}
      </div>

      <form className="form" onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="pop01-nickname">닉네임</label>
          <input
            id="pop01-nickname"
            value={nickname}
            onChange={(e) => setNickname(e.target.value.trim())}
            maxLength={NICKNAME_MAX}
            autoComplete="username"
          />
          {isSignup && <p className="hint small muted">한글·영문·숫자 2~20자. 가입 후 바꿀 수 없어요</p>}
        </div>
        <PasswordInput
          label="비밀번호"
          value={password}
          onChange={setPassword}
          autoComplete={isSignup ? 'new-password' : 'current-password'}
        />
        {isSignup && (
          <PasswordInput label="비밀번호 확인" value={confirm} onChange={setConfirm} autoComplete="new-password" />
        )}

        <p className="small muted">
          이메일·실명은 받지 않아요. 비밀번호를 잊으면 운영자에게 요청해 임시 비밀번호를 받을 수 있어요 (본인 확인 필요)
        </p>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="primary block-button" disabled={busy}>
          {isSignup ? '가입하기' : '로그인'}
        </button>
      </form>
    </Modal>
  )
}
