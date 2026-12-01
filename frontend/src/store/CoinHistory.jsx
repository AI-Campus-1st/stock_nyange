// 코인 기록: 적립(+)과 사용(-) 원장 조회
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { REASON_LABEL } from './catalog.js'

export default function CoinHistory({ refreshKey }) {
  const [rows, setRows] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    api.history().then(setRows).catch((e) => setError(e.message))
  }, [refreshKey])

  if (error) return <p className="notice error">{error}</p>
  if (rows.length === 0) return <p className="muted">아직 코인 기록이 없어요. 레슨을 마치면 코인이 쌓여요</p>
  return (
    <table className="history">
      <thead>
        <tr>
          <th>일시</th>
          <th>내용</th>
          <th>구분</th>
          <th className="num">코인</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, idx) => (
          <tr key={`${r.created_at}-${idx}`}>
            <td>{new Date(r.created_at).toLocaleString('ko-KR')}</td>
            <td>{REASON_LABEL[r.reason] || r.reason}</td>
            <td>{r.coin_type === 'paid' ? '충전 코인' : '학습 코인'}</td>
            <td className={`num ${r.amount < 0 ? 'minus' : 'plus'}`}>
              {r.amount > 0 ? '+' : ''}
              {r.amount.toLocaleString()}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
