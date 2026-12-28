// 비밀번호 입력: 가린 입력 + 눈 아이콘 버튼 (POP-01·POP-08·POP-11 공통)
// - type을 'password'와 'text' 사이에서 바꿔 글자를 가리거나 보여 줌. 눈: 가려진 상태, 빗금 친 눈: 보이는 상태
// - 브라우저가 넣는 눈 아이콘(Edge)은 styles.css의 ::-ms-reveal에서 숨김
import { useId, useState } from 'react'
import { IconEye, IconEyeOff } from '../components/icons.jsx'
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
        <button
          type="button"
          className="password-toggle"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? `${label} 숨기기` : `${label} 보기`}
        >
          {visible ? <IconEyeOff /> : <IconEye />}
        </button>
      </div>
    </div>
  )
}
