// SCR-07 업종 대장주 비교 (screen_spec 11절, F-33, F-27)
// - 진입: 관심 종목 관리(SCR-06)·프로필 화면 관심 종목(SCR-08-E07)의 [대장주 비교]. 로그인·수료 사용자만
// - E01 종목 헤더, E02 한 줄 안내, E03 수익률 겹쳐 보기(1개월·6개월 전환), E04 비교 표, E05 용어 풀이 툴팁
// - 상태: 업종 상위 3개 안의 종목(자신을 뺀 다음 순위 3개), 업종 종목 4개 미만, 금융업(재무비율 미비교), 업종 정보 없음
// - 표시 원칙: 지난 기간의 비교 정보만 보여 줌. 종목 교체 권유·앞으로의 주가 예측 표현 없음
//   - 수익률 차트 아래 고정 문구 "과거 데이터 기준이며 미래를 보장하지 않아요" (screen_spec 고정 문구)
// - 탭 화면(AppLayout variant="tabs"): 하단 탭 바·챗봇 버튼 표시
// - 대장주 비교 API가 없으면(개발 서버) 개발 모드 계산(devPeers.js)으로 대체
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api.js'
import Meta from '../components/Meta.jsx'
import { ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import TermTip from '../components/TermTip.jsx'
import { useGraduated } from '../learn/graduated.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { SIMILAR_THRESHOLD, devPeers } from './devPeers.js'

// 선 색: 종목은 1번(와인색), 대장주는 순서대로 2~4번. 색은 종목을 따라가며 순위로 다시 칠하지 않음
const COLORS = ['#9c3347', '#2a78d6', '#c98500', '#1baf7a']
const PERIOD_LABEL = { '1m': '1개월', '6m': '6개월' }

// E05 용어 풀이 (용어 사전 API 연동 전. "업종 흐름"·"매출 성장률"은 용어 사전에 없어 화면용 풀이)
const TERMS = {
  업종: '비슷한 사업을 하는 회사들의 묶음',
  '업종 대장주': '같은 업종에서 시가총액이 가장 큰 종목. 여기서는 이 종목을 뺀 상위 3종목',
  '업종 흐름': '같은 업종 대장주들의 시가총액이 함께 오르거나 내린 방향과 크기',
  부채비율: '부채총계를 자본총계로 나눈 비율. 높을수록 빚에 기대는 정도가 큼',
  영업이익률: '매출액 중 영업이익이 차지하는 비율',
  '매출 성장률': '작년보다 매출액이 얼마나 늘었거나 줄었는지 나타낸 비율',
}

const tip = (term) => <TermTip term={term}>{TERMS[term]}</TermTip>

// +1.2% / -3.4% / 값 없음은 "-". toFixed(1): 소수 첫째 자리까지 항상 표시(-10 → -10.0)
function pct(x) {
  if (x == null) return '-'
  return `${x > 0 ? '+' : ''}${x.toFixed(1)}%`
}

const ratio = (x) => (x == null ? '-' : `${x.toFixed(1)}%`)

/* ---------- E02 한 줄 안내 ---------- */

const RESULT = {
  similar: '업종 흐름과 비슷해요',
  stronger: '업종보다 강했어요',
  weaker: '업종보다 약했어요',
}

function Summary({ name, period, c }) {
  if (c.label == null) {
    return <p className="peers-summary">최근 {PERIOD_LABEL[period]} 시세가 부족해 대장주와 비교하지 못했어요</p>
  }
  return (
    <>
      <p className="peers-summary">
        최근 {PERIOD_LABEL[period]} {name} 수익률은 <strong>{pct(c.stock_return)}</strong>, 같은 업종 대장주 평균은{' '}
        <strong>{pct(c.leader_return)}</strong>로 <strong>{RESULT[c.label]}</strong>
      </p>
      {c.label !== 'similar' && (
        <p className="small muted">
          차이가 {SIMILAR_THRESHOLD}%p보다 커요. 업종과 다르게 움직인 이유는 이 종목의 공시와 뉴스에서 확인할 수 있어요
        </p>
      )}
    </>
  )
}

/* ---------- E03 수익률 겹쳐 보기 ---------- */

// 차트 위 마우스·손가락 위치의 날짜별 값 (글자는 본문 색, 색 점으로 종목 구분)
function ChartTooltip({ active, payload, label, names }) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tooltip">
      <p className="small">{label}</p>
      <ul>
        {payload.map((p) => (
          <li key={p.dataKey} className="small">
            <span className="legend-dot" style={{ background: p.color }} aria-hidden="true" />
            {names[p.dataKey]} <strong>{pct(p.value)}</strong>
          </li>
        ))}
      </ul>
    </div>
  )
}

function ReturnChart({ chart, rows }) {
  const names = Object.fromEntries(rows.map((r) => [r.code, r.name]))
  // Recharts 데이터 모양: 날짜마다 한 객체, 종목 코드를 키로 수익률 { date, '005930': -1.2, ... }
  const data = chart.dates.map((date, i) => {
    const point = { date }
    chart.series.forEach((s) => {
      point[s.code] = s.values[i]
    })
    return point
  })

  return (
    <figure className="peers-chart">
      <ul className="chart-legend" aria-label="범례">
        {rows.map((r, i) => (
          <li key={r.code} className="small">
            <span className="legend-dot" style={{ background: COLORS[i] }} aria-hidden="true" />
            {r.role === 'stock' ? <strong>{r.name}</strong> : r.name}
          </li>
        ))}
      </ul>
      <div className="chart-box" role="img" aria-label="기간 시작일을 0%로 둔 종목과 대장주의 누적 수익률 선 차트. 값은 아래 표에도 있음">
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--hairline-soft)" vertical={false} />
            <XAxis
              dataKey="date"
              tickFormatter={(d) => d.slice(5).replace('-', '.')}
              tick={{ fontSize: 12 }}
              minTickGap={24}
              tickLine={false}
              axisLine={{ stroke: 'var(--hairline)' }}
            />
            <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 12 }} width={44} tickLine={false} axisLine={false} />
            <ReferenceLine y={0} stroke="var(--ink)" strokeOpacity={0.4} />
            <Tooltip content={<ChartTooltip names={names} />} />
            {rows.map((r, i) => (
              <Line
                key={r.code}
                dataKey={r.code}
                stroke={COLORS[i]}
                strokeWidth={r.role === 'stock' ? 3 : 2}
                dot={false}
                activeDot={{ r: 4, stroke: 'var(--canvas)', strokeWidth: 2 }}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="small muted">기간 시작일을 0%로 둔 시가총액 변화율</figcaption>
    </figure>
  )
}

/* ---------- E04 비교 표 ---------- */

function CompareTables({ data }) {
  const { rows } = data
  const financial = rows.some((r) => r.is_financial)
  const year = rows.find((r) => r.financial_year)?.financial_year

  return (
    <>
      <div className="table-scroll">
        <table className="peers-table">
          <caption className="small">주가 수익률 ({data.base_date} 기준)</caption>
          <thead>
            <tr>
              <th scope="col">종목</th>
              <th scope="col">1개월</th>
              <th scope="col">6개월</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.code} className={r.role === 'stock' ? 'is-stock' : undefined}>
                <th scope="row">{r.name}</th>
                <td>{pct(r.return_1m)}</td>
                <td>{pct(r.return_6m)}</td>
              </tr>
            ))}
            <tr className="is-average">
              <th scope="row">대장주 평균</th>
              <td>{pct(data.comparison['1m'].leader_return)}</td>
              <td>{pct(data.comparison['6m'].leader_return)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      {financial ? (
        <p className="panel panel-soft small">금융업은 재무비율을 비교하지 않아요. 재무제표 구조가 달라 주가만 비교해요</p>
      ) : (
        <div className="table-scroll">
          <table className="peers-table">
            <caption className="small">재무비율 ({year ? `${year}년 사업보고서` : '사업보고서'} 기준)</caption>
            <thead>
              <tr>
                <th scope="col">종목</th>
                <th scope="col">{tip('부채비율')}</th>
                <th scope="col">{tip('영업이익률')}</th>
                <th scope="col">{tip('매출 성장률')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.code} className={r.role === 'stock' ? 'is-stock' : undefined}>
                  <th scope="row">{r.name}</th>
                  <td>{ratio(r.debt_ratio)}</td>
                  <td>{ratio(r.op_margin)}</td>
                  <td>{pct(r.revenue_growth)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

/* ---------- 화면 ---------- */

function PeersBody({ code }) {
  const [state, setState] = useState({ data: null, dev: false, error: null })
  const [period, setPeriod] = useState('1m')

  function load() {
    setState({ data: null, dev: false, error: null })
    api
      .stockPeers(code)
      .then((data) => setState({ data, dev: false, error: null }))
      .catch(async (e) => {
        if (!e.notImplemented) return setState({ data: null, dev: false, error: e })
        try {
          setState({ data: await devPeers(code), dev: true, error: null })
        } catch (devError) {
          setState({ data: null, dev: true, error: devError })
        }
      })
  }

  // code가 바뀌면(다른 종목의 [대장주 비교]) 다시 불러옴
  useEffect(load, [code])

  const { data, dev, error } = state
  if (error?.code === 'SECTOR_NOT_FOUND') {
    return (
      <article className="panel panel-soft">
        <strong>업종 정보 없음</strong>
        <p className="small">거래소 업종 분류(KRICS)에 없는 종목이라 대장주와 비교할 수 없어요</p>
        <Link to="/watchlist" className="button small-button">
          관심 종목 관리
        </Link>
      </article>
    )
  }
  if (error) return <ErrorState message={error.message} onRetry={load} />
  if (!data) return <Loading />

  const { stock } = data
  return (
    <>
      {dev && <p className="notice small">개발 모드: 서버 DB 예시 데이터 ({data.base_date} 기준)</p>}

      {/* E01 종목 헤더 */}
      <header className="peers-header">
        <h1 className="page-title">{stock.name}</h1>
        <Meta items={[stock.code, stock.market, <>{tip('업종')} {stock.sector}</>]} />
        <p className="small muted">시세 {data.base_date} 기준</p>
      </header>

      {/* 상태 안내 */}
      {data.few_peers && (
        <p className="notice small">같은 업종 종목이 적어요. 이 업종에 있는 {data.sector_size - 1}종목과만 비교해요</p>
      )}
      {!data.few_peers && data.rank != null && data.rank <= 3 && (
        <p className="small muted">이 종목은 업종 시가총액 {data.rank}위라 자신을 뺀 다음 순위 3종목과 비교해요</p>
      )}

      {/* E02 한 줄 안내 */}
      <article className="panel block-tint">
        <p className="eyebrow">
          {tip('업종 대장주')}: {data.leaders.map((l) => l.name).join(', ')}
        </p>
        <Summary name={stock.name} period={period} c={data.comparison[period]} />
        {data.comparison[period].leaders_used < data.leaders.length && (
          <p className="small muted">
            대장주 중 {data.comparison[period].leaders_used}종목만 계산에 썼어요 (기간 시작일 시세 없음)
          </p>
        )}
      </article>

      {/* E03 수익률 겹쳐 보기 */}
      <section aria-labelledby="peers-chart-title">
        <div className="row-between">
          <h2 id="peers-chart-title" className="section-title">
            수익률 겹쳐 보기
          </h2>
          <div className="chips peers-period" role="group" aria-label="기간">
            {Object.entries(PERIOD_LABEL).map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={period === id}
                onClick={() => setPeriod(id)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <ReturnChart chart={data.chart[period]} rows={data.rows} />
        <p className="small muted">과거 데이터 기준이며 미래를 보장하지 않아요</p>
      </section>

      {/* E04 비교 표 */}
      <section aria-labelledby="peers-table-title">
        <h2 id="peers-table-title" className="section-title">
          비교 표
        </h2>
        <CompareTables data={data} />
      </section>

      <p className="small muted">
        {tip('업종 흐름')}은 지난 기간의 흐름을 요약한 것이며 앞으로의 주가를 예측하지 않아요
      </p>
    </>
  )
}

export default function PeersPage() {
  const { code } = useParams()
  const { graduated } = useGraduated()
  return (
    <section className="page">
      <RequireLogin title="업종 대장주 비교">
        {graduated === null ? (
          <Loading />
        ) : graduated ? (
          <PeersBody code={code} />
        ) : (
          <Locked title="업종 대장주 비교" condition="수료 후 열려요" />
        )}
      </RequireLogin>
    </section>
  )
}
