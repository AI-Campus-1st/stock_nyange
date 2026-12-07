// SCR-00-E08 헤더 보유 코인
// - 계정 버튼 왼쪽에 학습 코인 + 충전 코인 합계 표시, 비로그인이거나 잔액을 못 불러오면 미표시
// - 코인이 늘면 숫자가 올라간 뒤 칩을 잠깐 크게 강조 (useCountUp)
// - 학습·충전 코인 내역은 냥이 꾸미기 화면(SCR-12-E01)에서 표시
import useCountUp from '../hooks/useCountUp.js'
import { useAuth } from '../auth.jsx'
import { useWallet } from '../wallet.jsx'

export default function CoinChip() {
  const { isLoggedIn } = useAuth()
  const { wallet } = useWallet()
  const { shown, pop } = useCountUp(wallet?.total_coins ?? null)

  if (!isLoggedIn || shown == null) return null

  return (
    <span className={pop ? 'coin-chip is-pop' : 'coin-chip'} title="보유 코인 (학습 코인 + 충전 코인)">
      <span className="coin" aria-hidden="true" />
      <span className="visually-hidden">보유 코인 </span>
      {shown.toLocaleString()}
    </span>
  )
}
