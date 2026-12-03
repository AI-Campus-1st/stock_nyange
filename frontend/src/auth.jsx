// 로그인 상태 공유 (React Context)
// - 세션 로그인(F-03, 계정 API C 담당) 구현 전까지 개발 모드 사용자(X-Dev-User)를 로그인 사용자로 취급
// - 계정 화면의 개발 모드 전환으로 비로그인(체험 모드) 화면을 미리 확인
import { createContext, useContext, useMemo, useState } from 'react'
import { getDevUser, setDevUser } from './api.js'

const AuthContext = createContext(null)
const GUEST_KEY = 'stocknyange.devGuest'

function readGuest() {
  try {
    return sessionStorage.getItem(GUEST_KEY) === '1'
  } catch {
    return false
  }
}

function writeGuest(value) {
  try {
    if (value) sessionStorage.setItem(GUEST_KEY, '1')
    else sessionStorage.removeItem(GUEST_KEY)
  } catch {
    // 저장소를 쓸 수 없는 환경이면 새로고침 시 로그인 상태로 복귀
  }
}

export function AuthProvider({ children }) {
  const [devUser, setDevUserState] = useState(getDevUser())
  const [guest, setGuest] = useState(readGuest())

  const value = useMemo(
    () => ({
      user: guest ? null : { nickname: devUser },
      isLoggedIn: !guest,
      changeDevUser(name) {
        setDevUser(name)
        setDevUserState(name)
      },
      setGuestMode(next) {
        writeGuest(next)
        setGuest(next)
      },
    }),
    [devUser, guest],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
