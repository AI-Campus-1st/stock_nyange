// SCR-08-E06 모의 계좌의 지급일 이후 지급 종목 종가 추이 선 차트
// - prices: [{ date: 'YYYY-MM-DD', close }] (첫 점은 지급일 종가). 지급일 종가를 점선 기준선으로 표시
// - 축·격자·툴팁 모양은 대장주 비교 차트(peers/PeersPage.jsx)와 같은 방식
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { won } from './RewardPickModal.jsx'

function PriceTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tooltip">
      <p className="small">{label}</p>
      <p className="small">
        <strong>{won(payload[0].value)}</strong>
      </p>
    </div>
  )
}

export default function AccountChart({ prices, stock }) {
  if (prices.length < 2) return <p className="small muted">지급일 이후 종가가 쌓이면 가격 추이를 보여 드려요</p>
  return (
    <div className="chart-box" role="img" aria-label={`지급일 이후 ${stock} 종가 추이 선 차트. 점선은 지급일 종가`}>
      <ResponsiveContainer width="100%" height={160}>
        <LineChart data={prices} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--hairline-soft)" vertical={false} />
          <XAxis
            dataKey="date"
            tickFormatter={(d) => d.slice(5).replace('-', '.')}
            tick={{ fontSize: 12 }}
            minTickGap={24}
            tickLine={false}
            axisLine={{ stroke: 'var(--hairline)' }}
          />
          <YAxis
            domain={['auto', 'auto']}
            tickFormatter={(v) => v.toLocaleString('ko-KR')}
            tick={{ fontSize: 12 }}
            width={64}
            tickLine={false}
            axisLine={false}
          />
          <ReferenceLine y={prices[0].close} stroke="var(--ink)" strokeOpacity={0.4} strokeDasharray="4 4" />
          <Tooltip content={<PriceTooltip />} />
          <Line
            dataKey="close"
            stroke="var(--ink)"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, stroke: 'var(--canvas)', strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
