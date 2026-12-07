// 보유 코인 공유 (React Context)
// - 헤더 보유 코인(SCR-00-E08)과 냥이 꾸미기(SCR-12)가 같은 값을 쓰도록 앱 전체에서 한 곳에 보관
// - 로그인 사용자만 /api/me/wallet 조회, 비로그인이면 null
// - previewGain: 레슨 API(F-34) 연동 전 개발용 결과 미리보기에서 화면 값만 올림 (서버 저장 없음, 다시 조회하면 원래 값)
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from './api.js'
import { useAuth } from './auth.jsx'

const WalletContext = createContext(null)

export function WalletProvider({ children }) {
  const { user, isLoggedIn } = useAuth()
  const [wallet, setWallet] = useState(null)

  const reload = useCallback(() => {
    if (!isLoggedIn) {
      setWallet(null)
      return
    }
    api
      .wallet()
      .then(setWallet)
      .catch(() => setWallet(null))
  }, [isLoggedIn])

  // 로그인 상태나 개발 모드 사용자가 바뀌면 다시 조회
  useEffect(() => {
    reload()
  }, [reload, user?.nickname])

  const previewGain = useCallback((coins) => {
    setWallet((w) => w && { ...w, free_coins: w.free_coins + coins, total_coins: w.total_coins + coins })
  }, [])

  const value = useMemo(() => ({ wallet, setWallet, reload, previewGain }), [wallet, reload, previewGain])

  return <WalletContext.Provider value={value}>{children}</WalletContext.Provider>
}

export function useWallet() {
  return useContext(WalletContext)
}
