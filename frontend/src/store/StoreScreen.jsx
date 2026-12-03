// SCR-12 냥이 꾸미기 화면 틀: 코인 잔액·충전 + 스토어·옷장 + POP-07 코인 충전
// - 기존 App.jsx 상단 바에 있던 지갑·충전 기능을 프로필 탭 → [냥이 꾸미기] 경로로 이동
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import CoinChargeModal from './CoinChargeModal.jsx'
import StorePage from './StorePage.jsx'

function StoreBody() {
  const { user } = useAuth()
  const [wallet, setWallet] = useState(null)
  const [charging, setCharging] = useState(false)
  const [error, setError] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  const loadWallet = useCallback(() => {
    api.wallet().then(setWallet).catch((e) => setError(e.message))
  }, [])

  // 개발 모드 사용자가 바뀌면 지갑을 다시 불러옴
  useEffect(() => {
    loadWallet()
  }, [loadWallet, user?.nickname, refreshKey])

  return (
    <>
      <div className="wallet" title="학습 코인 + 충전 코인">
        <span className="coin" aria-hidden="true" />
        <strong>{wallet ? wallet.total_coins.toLocaleString() : '-'}</strong>
        <span className="muted small">
          (학습 {wallet?.free_coins ?? '-'} · 충전 {wallet?.paid_coins ?? '-'})
        </span>
        <button type="button" className="promo" onClick={() => setCharging(true)}>
          충전
        </button>
      </div>

      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      <StorePage
        key={`${user?.nickname}-${refreshKey}`}
        wallet={wallet}
        onWalletChange={setWallet}
        onNeedCoins={() => setCharging(true)}
      />

      {charging && (
        <CoinChargeModal
          onClose={() => setCharging(false)}
          onCharged={(w, coins) => {
            setWallet(w)
            setCharging(false)
            setError(null)
            setRefreshKey((k) => k + 1)
            window.setTimeout(() => alert(`${coins.toLocaleString()} 코인을 충전했어요 (모의 결제)`), 0)
          }}
        />
      )}
    </>
  )
}

export default function StoreScreen() {
  return (
    <section className="page">
      <div className="page-head">
        <Link to="/profile" className="back-link">
          프로필
        </Link>
        <h1 className="page-title">냥이 꾸미기</h1>
      </div>
      <RequireLogin title="냥이 꾸미기">
        <StoreBody />
      </RequireLogin>
    </section>
  )
}
