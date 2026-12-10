// 실데이터·맞춤 문항의 차트 자료 (Recharts 선 차트). 차트 라이브러리가 커서 QuestionMaterials가 지연 로딩
// - chart.unit 'won': 1종목 종가(원), 'pct': 여러 종목의 첫날 0% 기준 누적 수익률
// - chart.mark_date: 표시한 날(급변일 문항)을 세로 점선으로
// - 축·격자·색은 대장주 비교 차트(peers/PeersPage.jsx)와 같은 방식
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600']

const fmt = (unit, v) => (v == null ? '-' : unit === 'won' ? `${v.toLocaleString('ko-KR')}원` : `${v}%`)

function ChartTooltip({ active, payload, label, unit, names }) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tooltip">
      <p className="small">{label}</p>
      {payload.map((p) => (
        <p key={p.dataKey} className="small">
          {names[p.dataKey]} <strong>{fmt(unit, p.value)}</strong>
        </p>
      ))}
    </div>
  )
}

export default function MaterialChart({ chart }) {
  const { unit, series, points, mark_date: mark } = chart
  const names = Object.fromEntries(series.map((s) => [s.code, s.name ?? s.code]))
  const what = unit === 'won' ? `${names[series[0].code]} 종가` : '첫날을 0%로 둔 종목별 누적 수익률'
  return (
    <figure className="peers-chart">
      {series.length > 1 && (
        <ul className="chart-legend" aria-label="범례">
          {series.map((s, i) => (
            <li key={s.code} className="small">
              <span className="legend-dot" style={{ background: COLORS[i] }} aria-hidden="true" />
              {names[s.code]}
            </li>
          ))}
        </ul>
      )}
      <div className="chart-box" role="img" aria-label={`${what} 선 차트${mark ? `. 점선은 ${mark}` : ''}`}>
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--hairline-soft)" vertical={false} />
            <XAxis
              dataKey="date"
              tickFormatter={(d) => d.slice(2).replaceAll('-', '.')}
              tick={{ fontSize: 12 }}
              minTickGap={32}
              tickLine={false}
              axisLine={{ stroke: 'var(--hairline)' }}
            />
            <YAxis
              domain={['auto', 'auto']}
              tickFormatter={(v) => (unit === 'won' ? v.toLocaleString('ko-KR') : `${v}%`)}
              tick={{ fontSize: 12 }}
              width={unit === 'won' ? 64 : 44}
              tickLine={false}
              axisLine={false}
            />
            {unit === 'pct' && <ReferenceLine y={0} stroke="var(--ink)" strokeOpacity={0.4} />}
            {mark && <ReferenceLine x={mark} stroke="var(--ink)" strokeDasharray="4 4" />}
            <Tooltip content={<ChartTooltip unit={unit} names={names} />} />
            {series.map((s, i) => (
              <Line
                key={s.code}
                dataKey={s.code}
                stroke={series.length > 1 ? COLORS[i] : 'var(--ink)'}
                strokeWidth={2}
                dot={false}
                connectNulls
                activeDot={{ r: 4, stroke: 'var(--canvas)', strokeWidth: 2 }}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="small muted">
        {points[0].date} ~ {points[points.length - 1].date} · {what}
      </figcaption>
    </figure>
  )
}
