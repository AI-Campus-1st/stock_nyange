// 로그인 상태 공유 (React Context)
// - 앱을 열 때와 AUTH_EVENT(로그인 풀림, 새 비밀번호 설정 필요)가 올 때 계정 정보(GET /api/me/account)로 확인
// - 첫 확인이 끝나기 전에는 화면을 그리지 않음 (체험 모드 화면이 잠깐 보였다 바뀌지 않도록)
// - 계정 정보를 불러오지 못하면(백엔드 꺼짐 등) 비로그인(체험 모드)으로 표시
// - mustChangePassword: 임시 비밀번호로 로그인해 새 비밀번호(POP-08)를 정해야 하는 상태
// - 체험 기록(trialRecord): 체험 모드에서 푼 레슨 기록. 레슨(F-34) 연동 전에는 개발 모드의 예시 기록만 사용
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { AUTH_EVENT, api } from './api.js'
import { SAMPLE_TRIAL_RECORD } from './learn/sampleData.js'

const AuthContext = createContext(null)
const TRIAL_KEY = 'stocknyange.devTrial'
const GUEST = { nickname: null, mustChangePassword: false }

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
  // account: null이면 아직 확인 전
  const [account, setAccount] = useState(null)
  const [hasTrial, setHasTrial] = useState(readFlag(TRIAL_KEY))

  const refresh = useCallback(() => {
    api
      .account()
      .then((a) => setAccount(a.logged_in ? { nickname: a.nickname, mustChangePassword: a.must_change_password } : GUEST))
      .catch(() => setAccount(GUEST))
  }, [])

  useEffect(() => {
    refresh()
    window.addEventListener(AUTH_EVENT, refresh)
    return () => window.removeEventListener(AUTH_EVENT, refresh)
  }, [refresh])

  const nickname = account?.nickname ?? null
  const mustChangePassword = Boolean(account?.mustChangePassword)

  const value = useMemo(() => {
    function setTrial(next) {
      writeFlag(TRIAL_KEY, next)
      setHasTrial(next)
    }

    return {
      user: nickname ? { nickname } : null,
      isLoggedIn: Boolean(nickname),
      mustChangePassword,
      trialRecord: !nickname && hasTrial ? SAMPLE_TRIAL_RECORD : null,
      setTrial,
      // 로그인·가입 성공 후 호출 (세션 쿠키는 서버 응답으로 이미 저장됨)
      logIn(name, mustChange = false) {
        setAccount({ nickname: name, mustChangePassword: mustChange })
      },
      // 새 비밀번호(POP-08) 저장 후 호출
      passwordChanged() {
        setAccount((a) => (a ? { ...a, mustChangePassword: false } : a))
      },
      // 로그아웃·탈퇴 후 체험 모드로 전환. 체험 기록도 함께 비움
      logOut() {
        setTrial(false)
        setAccount(GUEST)
      },
    }
  }, [nickname, mustChangePassword, hasTrial])

  if (account === null) return null
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
