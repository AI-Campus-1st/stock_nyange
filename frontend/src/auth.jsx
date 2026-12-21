// 로그인 상태 공유 (React Context)
// - 앱을 열 때와 AUTH_EVENT(로그인 풀림, 새 비밀번호 설정 필요)가 올 때 계정 정보(GET /api/me/account)로 확인
// - 첫 확인이 끝나기 전에는 화면을 그리지 않음 (체험 모드 화면이 잠깐 보였다 바뀌지 않도록)
// - 계정 정보를 불러오지 못하면(백엔드 꺼짐 등) 비로그인(체험 모드)으로 표시
// - mustChangePassword: 임시 비밀번호로 로그인해 새 비밀번호(POP-08)를 정해야 하는 상태
// - sectorRequired: 관심 업종을 아직 고르지 않은 회원 (가입 직후 등). 고를 때까지 POP-12를 닫을 수 없게 표시
// - user.joinedOn: 가입일 ('YYYY-MM-DD', 한국 시간 기준). 로그인·가입 직후에는 계정 정보를 다시 받아 채움
// - 체험 기록(trialRecord): 체험 모드에서 마친 레슨 기록 (GET /api/learn/trial, 서버 세션에 보관)
//   - 로그인하면 서버가 기록을 새 로그인 세션으로 옮기므로 로그인 직후 POP-02에서도 같은 기록 사용
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { AUTH_EVENT, api } from './api.js'

const AuthContext = createContext(null)
const GUEST = { nickname: null, joinedOn: null, mustChangePassword: false, sectorRequired: false }

// 서버 체험 기록 → POP-02·결과 화면에서 쓰는 모양
function toTrialRecord(t) {
  return t && { lesson: `${t.chapter_no}장 레슨 ${t.seq} · ${t.title}`, correct: t.correct, total: t.total, words: t.words }
}

export function AuthProvider({ children }) {
  // account: null이면 아직 확인 전
  const [account, setAccount] = useState(null)
  const [trial, setTrialState] = useState(null)

  const reloadTrial = useCallback(() => {
    api
      .trial()
      .then((t) => setTrialState(toTrialRecord(t)))
      .catch(() => setTrialState(null))
  }, [])

  // 계정과 체험 기록을 함께 받은 뒤 반영 (레슨 화면이 처음 그릴 때 체험 여부를 알도록)
  const refresh = useCallback(() => {
    Promise.all([
      api.account().catch(() => ({ logged_in: false })),
      api.trial().catch(() => null),
    ]).then(([a, t]) => {
      setTrialState(toTrialRecord(t))
      setAccount(
        a.logged_in
          ? {
              nickname: a.nickname,
              joinedOn: a.joined_on,
              mustChangePassword: a.must_change_password,
              sectorRequired: Boolean(a.sector_required),
            }
          : GUEST,
      )
    })
  }, [])

  useEffect(() => {
    refresh()
    window.addEventListener(AUTH_EVENT, refresh)
    return () => window.removeEventListener(AUTH_EVENT, refresh)
  }, [refresh])

  const nickname = account?.nickname ?? null
  const joinedOn = account?.joinedOn ?? null
  const mustChangePassword = Boolean(account?.mustChangePassword)
  const sectorRequired = Boolean(account?.sectorRequired)

  const value = useMemo(() => {
    return {
      user: nickname ? { nickname, joinedOn } : null,
      isLoggedIn: Boolean(nickname),
      mustChangePassword,
      sectorRequired,
      trialRecord: trial,
      // 체험 레슨을 마친 뒤 다시 조회
      reloadTrial,
      // POP-02를 마친 뒤 (저장 여부와 관계없이) 화면에서 비움
      clearTrial() {
        setTrialState(null)
      },
      // 로그인·가입 성공 후 호출 (세션 쿠키는 서버 응답으로 이미 저장됨)
      // - 로그인 응답에는 가입일·업종 선택 여부가 없어 계정 정보를 한 번 더 받아 채움 (실패하면 비워 둠)
      logIn(name, mustChange = false) {
        setAccount({ nickname: name, joinedOn: null, mustChangePassword: mustChange, sectorRequired: false })
        api
          .account()
          .then((a) => {
            if (a.logged_in)
              setAccount((prev) =>
                prev?.nickname === a.nickname
                  ? { ...prev, joinedOn: a.joined_on, sectorRequired: Boolean(a.sector_required) }
                  : prev,
              )
          })
          .catch(() => {})
      },
      // 새 비밀번호(POP-08) 저장 후 호출
      passwordChanged() {
        setAccount((a) => (a ? { ...a, mustChangePassword: false } : a))
      },
      // 관심 업종(POP-12)을 고른 뒤 호출
      sectorChosen() {
        setAccount((a) => (a ? { ...a, sectorRequired: false } : a))
      },
      // 로그아웃·탈퇴 후 체험 모드로 전환. 체험 기록도 함께 비움
      logOut() {
        setTrialState(null)
        setAccount(GUEST)
      },
    }
  }, [nickname, joinedOn, mustChangePassword, sectorRequired, trial, reloadTrial])

  if (account === null) return null
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
