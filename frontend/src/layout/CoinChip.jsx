// SCR-00-E08 헤더 보유 코인
// - 계정 버튼 왼쪽에 학습 코인 + 충전 코인 합계 표시, 비로그인이거나 잔액을 못 불러오면 미표시
// - 코인이 늘면 숫자가 올라간 뒤 칩을 잠깐 크게 강조 (useCountUp)
// - 탭 화면(variant="tabs"): 누르면 냥이 꾸미기(SCR-12)로 이동하는 링크
// - 흐름 화면(variant="flow", 레슨·도전 풀이): 이탈 방지를 위해 숫자만 표시하고 누를 수 없음
// - 학습·충전 코인 내역은 냥이 꾸미기 화면(SCR-12-E01)에서 표시
import { Link } from 'react-router-dom'
import useCountUp from '../hooks/useCountUp.js'
import { useAuth } from '../auth.jsx'
import { useWallet } from '../wallet.jsx'

export default function CoinChip({ variant = 'tabs' }) {
  const { isLoggedIn } = useAuth()
  const { wallet } = useWallet()
  const { shown, pop } = useCountUp(wallet?.total_coins ?? null)

  if (!isLoggedIn || shown == null) return null

  const className = pop ? 'coin-chip is-pop' : 'coin-chip'
  const content = (
    <>
      <span className="coin" aria-hidden="true" />
      <span className="visually-hidden">보유 코인 </span>
      {shown.toLocaleString()}
    </>
  )

  if (variant === 'flow') {
    return (
      <span className={className} title="보유 코인 (학습 코인 + 충전 코인)">
        {content}
      </span>
    )
  }

  return (
    <Link to="/store" className={`${className} coin-chip-link`} title="냥이 꾸미기에서 코인 쓰기">
      {content}
      <span className="visually-hidden">, 냥이 꾸미기로 이동</span>
    </Link>
  )
}
