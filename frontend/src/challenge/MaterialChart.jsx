// 실데이터 문항의 차트 자료 (Recharts). 차트 라이브러리가 커서 QuestionMaterials가 지연 로딩
// - chart.unit 'won': 1종목 캔들 (시가·고가·저가·종가, 상승 빨강·하락 파랑), 'pct': 여러 종목의 첫날 0% 기준 누적 수익률 선
// - chart.mark_date: 표시한 날(급변일 문항)을 세로 점선으로
// - 축·격자·색은 대장주 비교 차트(peers/PeersPage.jsx)와 같은 방식
import { Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600']
const UP = '#e5383b'
const DOWN = '#257de0'

const won = (v) => (v == null ? '-' : `${v.toLocaleString('ko-KR')}원`)
const pct = (v) => (v == null ? '-' : `${v}%`)

// 캔들 1개: Bar가 [저가, 고가] 범위로 그린 칸(y~y+height) 안에 꼬리(선)와 몸통(시가~종가 사각형)을 그림
function Candle({ x, y, width, height, payload }) {
  const { open, high, low, close } = payload
  if (open == null || close == null || high == null || low == null) return null
  const color = close > open ? UP : close < open ? DOWN : 'var(--ink)'
  const py = (v) => (high === low ? y : y + ((high - v) / (high - low)) * height)  // 가격 → 세로 위치
  const top = py(Math.max(open, close))
  const cx = x + width / 2
  return (
    <g stroke={color} fill={color}>
      <line x1={cx} x2={cx} y1={y} y2={y + height} />
      <rect x={x} y={top} width={width} height={Math.max(1, py(Math.min(open, close)) - top)} />
    </g>
  )
}

function ChartTooltip({ active, payload, label, unit, names }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="chart-tooltip">
      <p className="small">{label}</p>
      {unit === 'won'
        ? [['시가', p.open], ['고가', p.high], ['저가', p.low], ['종가', p.close]].map(([k, v]) => (
            <p key={k} className="small">
              {k} <strong>{won(v)}</strong>
            </p>
          ))
        : payload.map((s) => (
            <p key={s.dataKey} className="small">
              {names[s.dataKey]} <strong>{pct(s.value)}</strong>
            </p>
          ))}
    </div>
  )
}

export default function MaterialChart({ chart }) {
  const { unit, series, points, mark_date: mark } = chart
  const names = Object.fromEntries(series.map((s) => [s.code, s.name ?? s.code]))
  const what = unit === 'won' ? `${names[series[0].code]} 일봉` : '첫날을 0%로 둔 종목별 누적 수익률'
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
      <div
        className="chart-box"
        role="img"
        aria-label={`${what} ${unit === 'won' ? '캔들' : '선'} 차트${mark ? `. 점선은 ${mark}` : ''}`}
      >
        <ResponsiveContainer width="100%" height={220}>
          <ComposedChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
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
            {unit === 'won' ? (
              <Bar
                dataKey={(p) => (p.low == null ? null : [p.low, p.high])}
                shape={<Candle />}
                isAnimationActive={false}
              />
            ) : (
              series.map((s, i) => (
                <Line
                  key={s.code}
                  dataKey={s.code}
                  stroke={COLORS[i]}
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                  activeDot={{ r: 4, stroke: 'var(--canvas)', strokeWidth: 2 }}
                  isAnimationActive={false}
                />
              ))
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="small muted">
        {points[0].date} ~ {points[points.length - 1].date} · {what}
      </figcaption>
    </figure>
  )
}
