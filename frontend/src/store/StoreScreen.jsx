// SCR-12 냥이 꾸미기 화면 틀: 코인 잔액·충전 + 스토어·옷장 + POP-07 코인 충전
// - 기존 App.jsx 상단 바에 있던 지갑·충전 기능을 프로필 화면 → [냥이 꾸미기] 경로로 이동
// - 잔액은 앱 공통 보유 코인(useWallet)을 사용해 구매·충전 결과가 헤더 코인(SCR-00-E08)에도 바로 반영
// - 잔액 합계는 헤더 코인처럼 늘어날 때 숫자가 올라간 뒤 잠깐 크게 강조 (useCountUp)
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import useCountUp from '../hooks/useCountUp.js'
import RequireLogin from '../pages/RequireLogin.jsx'
import { useToast } from '../toast.jsx'
import { useWallet } from '../wallet.jsx'
import CoinChargeModal from './CoinChargeModal.jsx'
import StorePage from './StorePage.jsx'

function StoreBody() {
  const { user } = useAuth()
  const { wallet, setWallet, reload } = useWallet()
  const { shown, pop } = useCountUp(wallet?.total_coins ?? null)
  const { showToast } = useToast()
  const [charging, setCharging] = useState(false)
  const [error, setError] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  // 화면에 들어올 때 서버 잔액으로 다시 맞춤 (개발용 미리보기로 올린 화면 값 정리)
  useEffect(() => {
    reload()
  }, [reload])

  return (
    <>
      <div className="wallet" title="학습 코인 + 충전 코인">
        <span className="coin" aria-hidden="true" />
        <strong className={pop ? 'is-pop' : undefined}>{shown?.toLocaleString() ?? '-'}</strong>
        <span className="muted small">
          학습 {wallet?.free_coins ?? '-'}, 충전 {wallet?.paid_coins ?? '-'}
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
            showToast(`${coins.toLocaleString()} 코인을 충전했어요 (모의 결제)`)
          }}
        />
      )}
    </>
  )
}

export default function StoreScreen() {
  return (
    <section className="page page-wide">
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
