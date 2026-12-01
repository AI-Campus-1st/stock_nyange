// 앱 틀: 상단 바(코인 잔액·충전) + 냥이 꾸미기 / 코인 기록 탭
// - 학습 화면은 아직 미구현이라 이 브랜치에서는 스토어 관련 화면만 연결
import { useCallback, useEffect, useState } from 'react'
import { api, getDevUser, setDevUser } from './api.js'
import CoinChargeModal from './store/CoinChargeModal.jsx'
import CoinHistory from './store/CoinHistory.jsx'
import StorePage from './store/StorePage.jsx'

export default function App() {
  const [page, setPage] = useState('store')
  const [wallet, setWallet] = useState(null)
  const [charging, setCharging] = useState(false)
  const [toast, setToast] = useState(null)
  const [devUser, setDevUserState] = useState(getDevUser())
  const [refreshKey, setRefreshKey] = useState(0)

  const loadWallet = useCallback(() => {
    api.wallet().then(setWallet).catch((e) => setToast(e.message))
  }, [])

  useEffect(() => {
    loadWallet()
  }, [loadWallet, refreshKey])

  function changeUser(e) {
    e.preventDefault()
    const name = new FormData(e.currentTarget).get('devUser').trim()
    if (!name) return
    setDevUser(name)
    setDevUserState(name)
    setRefreshKey((k) => k + 1)
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <img src="/mascot/mascot_full.webp" alt="" width="36" height="50" />
          <strong>스톡냥이</strong>
        </div>
        <nav className="nav">
          <button type="button" aria-current={page === 'store'} onClick={() => setPage('store')}>
            냥이 꾸미기
          </button>
          <button type="button" aria-current={page === 'history'} onClick={() => setPage('history')}>
            코인 기록
          </button>
        </nav>
        <div className="wallet" title="학습 코인 + 충전 코인">
          <span className="coin" aria-hidden="true" />
          <strong>{wallet ? wallet.total_coins.toLocaleString() : '-'}</strong>
          <span className="muted small">
            (학습 {wallet?.free_coins ?? '-'} · 충전 {wallet?.paid_coins ?? '-'})
          </span>
          <button type="button" className="primary" onClick={() => setCharging(true)}>
            충전
          </button>
        </div>
      </header>

      <form className="devbar" onSubmit={changeUser}>
        <span className="muted small">개발 모드 사용자 (세션 로그인 구현 전 임시)</span>
        <input name="devUser" defaultValue={devUser} key={devUser} maxLength={20} aria-label="개발 모드 닉네임" />
        <button type="submit">바꾸기</button>
      </form>

      {toast && (
        <p className="notice error" role="alert">
          {toast}
        </p>
      )}

      <main key={`${devUser}-${refreshKey}`}>
        {page === 'store' ? (
          <StorePage wallet={wallet} onWalletChange={setWallet} onNeedCoins={() => setCharging(true)} />
        ) : (
          <CoinHistory refreshKey={refreshKey} />
        )}
      </main>

      <footer className="footer muted small">
        주식 공부를 돕는 서비스이며 매수·매도나 종목을 권하지 않아요. 코인은 꾸미기 아이템 전용이에요.
      </footer>

      {charging && (
        <CoinChargeModal
          onClose={() => setCharging(false)}
          onCharged={(w, coins) => {
            setWallet(w)
            setCharging(false)
            setToast(null)
            setRefreshKey((k) => k + 1)
            window.setTimeout(() => alert(`${coins.toLocaleString()} 코인을 충전했어요 (모의 결제)`), 0)
          }}
        />
      )}
    </div>
  )
}
