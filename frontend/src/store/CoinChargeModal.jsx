// 코인 충전: 상품 선택 → 주문 생성 → 결제 승인 → 유료 코인 지급
// - 지금은 개발용 모의 결제만 연결 (실제 결제 대행사 연동은 후속 작업)
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { IconClose } from '../components/icons.jsx'

export default function CoinChargeModal({ onClose, onCharged }) {
  const [packages, setPackages] = useState([])
  const [order, setOrder] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.packages().then(setPackages).catch((e) => setError(e.message))
  }, [])

  async function choose(pkg) {
    setBusy(true)
    setError(null)
    try {
      setOrder(await api.createOrder(pkg.package_id))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function approveMock() {
    setBusy(true)
    setError(null)
    try {
      const paymentKey = `mock_${crypto.randomUUID()}`
      const res = await api.confirmOrder(order.order_id, paymentKey, order.amount_krw)
      onCharged(res.wallet, res.coins)
    } catch (e) {
      setError(e.message)
      // 실패한 주문은 서버에서 닫히므로 상품 고르기부터 다시 시작 (POP-07)
      if (e.code === 'PAYMENT_FAILED' || e.code === 'ORDER_CLOSED') setOrder(null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="코인 충전" onClick={(e) => e.stopPropagation()}>
        <h2>코인 충전</h2>
        <p className="muted small">충전한 코인은 냥이 꾸미기 아이템에만 쓸 수 있어요. 주식이나 현금으로 바꿀 수 없어요</p>
        {!order ? (
          <ul className="packages">
            {packages.map((p) => (
              <li key={p.package_id}>
                <button type="button" onClick={() => choose(p)} disabled={busy}>
                  <strong>{p.coins.toLocaleString()} 코인</strong>
                  <span>{p.price_krw.toLocaleString()}원</span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <div className="order">
            <p>
              {order.coins.toLocaleString()} 코인 ({order.amount_krw.toLocaleString()}원)
            </p>
            <p className="notice warn">개발용 모의 결제예요. 실제 돈은 결제되지 않아요</p>
            <button type="button" className="primary" onClick={approveMock} disabled={busy}>
              모의 결제 승인
            </button>
            <button type="button" className="link" onClick={() => setOrder(null)} disabled={busy}>
              다른 상품 고르기
            </button>
          </div>
        )}
        {error && <p className="notice error">{error}</p>}
        <button type="button" className="close" onClick={onClose} aria-label="닫기">
          <IconClose />
        </button>
      </div>
    </div>
  )
}
