// 로그인 상태 공유 (React Context)
// - 세션 로그인(F-03, 계정 API C 담당) 구현 전까지 개발 모드 사용자(X-Dev-User)를 로그인 사용자로 취급
// - 계정 화면의 개발 모드 전환으로 비로그인(체험 모드) 화면을 미리 확인
// - 체험 기록(trialRecord): 체험 모드에서 푼 레슨 기록. 레슨(F-34) 연동 전에는 개발 모드의 예시 기록만 사용
import { createContext, useContext, useMemo, useState } from 'react'
import { getDevUser, setDevUser } from './api.js'
import { SAMPLE_TRIAL_RECORD } from './learn/sampleData.js'

const AuthContext = createContext(null)
const GUEST_KEY = 'stocknyange.devGuest'
const TRIAL_KEY = 'stocknyange.devTrial'

// sessionStorage: 탭(창)을 닫으면 사라지는 저장소. 체험 모드 기록이 창을 닫으면 사라지는 규칙과 같음
function readFlag(key) {
  try {
    return sessionStorage.getItem(key) === '1'
  } catch {
    return false
  }
}

function writeFlag(key, value) {
  try {
    if (value) sessionStorage.setItem(key, '1')
    else sessionStorage.removeItem(key)
  } catch {
    // 저장소를 쓸 수 없는 환경이면 새로고침 시 기본값으로 복귀
  }
}

export function AuthProvider({ children }) {
  const [devUser, setDevUserState] = useState(getDevUser())
  const [guest, setGuest] = useState(readFlag(GUEST_KEY))
  const [hasTrial, setHasTrial] = useState(readFlag(TRIAL_KEY))

  const value = useMemo(() => {
    function changeDevUser(name) {
      setDevUser(name)
      setDevUserState(name)
    }
    function setGuestMode(next) {
      writeFlag(GUEST_KEY, next)
      setGuest(next)
    }
    function setTrial(next) {
      writeFlag(TRIAL_KEY, next)
      setHasTrial(next)
    }

    return {
      user: guest ? null : { nickname: devUser },
      isLoggedIn: !guest,
      trialRecord: guest && hasTrial ? SAMPLE_TRIAL_RECORD : null,
      changeDevUser,
      setGuestMode,
      setTrial,
      // 로그인·가입 성공 후 호출. 세션 로그인 구현 전에는 입력한 닉네임을 개발 모드 사용자로 지정
      logIn(nickname) {
        changeDevUser(nickname)
        setGuestMode(false)
      },
      // 로그아웃·탈퇴 후 체험 모드로 전환. 체험 기록도 함께 비움
      logOut() {
        setTrial(false)
        setGuestMode(true)
      },
    }
  }, [devUser, guest, hasTrial])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
