// 비밀번호 입력: 가린 입력 + [보기]/[숨기기] 전환 (POP-01·POP-08·POP-11 공통)
// - type을 'password'와 'text' 사이에서 바꿔 글자를 가리거나 보여 줌
import { useId, useState } from 'react'
import { PASSWORD_MAX } from './rules.js'

export default function PasswordInput({ label, value, onChange, autoComplete = 'current-password' }) {
  const [visible, setVisible] = useState(false)
  // useId: 화면 안에서 겹치지 않는 id를 만들어 label과 input을 연결
  const id = useId()

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="password-row">
        <input
          id={id}
          type={visible ? 'text' : 'password'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          maxLength={PASSWORD_MAX}
          autoComplete={autoComplete}
        />
        <button type="button" className="link" onClick={() => setVisible((v) => !v)} aria-pressed={visible}>
          {visible ? '숨기기' : '보기'}
        </button>
      </div>
    </div>
  )
}
