// 업종 대장주 비교 개발 모드 대체 (대장주 비교 API 구현 전)
// - 서버가 할 계산(tech_spec 업종 트렌드 규칙)을 예시 데이터(samplePeers.js)로 같은 방식에 따라 계산해
//   GET /api/stocks/{code}/peers 응답 모양으로 돌려줌
// - 예시 데이터는 약 100KB라 이 화면에 들어올 때만 불러옴 (import() 동적 불러오기: 다른 화면의 첫 로딩에 포함되지 않음)

export const SIMILAR_THRESHOLD = 3 // 종목과 대장주 평균의 수익률 차이가 ±3%p 이내면 "업종 흐름과 비슷"
const PERIODS = { '1m': 20, '6m': 120 } // 거래일 수
const MIN_SECTOR = 4 // 업종 종목이 이보다 적으면 "같은 업종 종목이 적어요"

function appError(code, message) {
  const e = new Error(message)
  e.code = code
  return e
}

// 소수 첫째 자리 반올림 (%)
const round1 = (x) => Math.round(x * 10) / 10

// 기간 변화율(%): 마지막 거래일 값 / 기간 시작일 값 - 1. 시작일이나 마지막 날 시세가 없으면 null
function change(mc, days) {
  const end = mc[mc.length - 1]
  const start = mc[mc.length - 1 - days]
  if (start == null || end == null) return null
  return round1((end / start - 1) * 100)
}

// 대장주 평균(시가총액 가중): 대장주 시가총액 합의 변화율. 시작일 시세가 없는 종목은 빼고 사용 종목 수 기록
function weightedChange(list, days) {
  const usable = list.filter((s) => s.mc[s.mc.length - 1 - days] != null && s.mc[s.mc.length - 1] != null)
  if (usable.length === 0) return { value: null, used: 0 }
  const start = usable.reduce((sum, s) => sum + s.mc[s.mc.length - 1 - days], 0)
  const end = usable.reduce((sum, s) => sum + s.mc[s.mc.length - 1], 0)
  return { value: round1((end / start - 1) * 100), used: usable.length }
}

// 차이(%p) → 비교 결과 라벨
function labelOf(diff) {
  if (diff == null) return null
  if (Math.abs(diff) <= SIMILAR_THRESHOLD) return 'similar'
  return diff > 0 ? 'stronger' : 'weaker'
}

// 기간 차트: 기간 시작일을 0%로 둔 누적 수익률. 시세가 없는 날은 null (선이 끊김)
function chartOf(dates, list, days) {
  const from = dates.length - 1 - days
  return {
    dates: dates.slice(from),
    series: list.map((s) => {
      const base = s.mc[from]
      return {
        code: s.code,
        values: s.mc.slice(from).map((v) => (base == null || v == null ? null : round1((v / base - 1) * 100))),
      }
    }),
  }
}

// GET /api/stocks/{code}/peers 응답 모양
export async function devPeers(code) {
  const { SAMPLE_PEER_BASE_DATE, SAMPLE_PEER_DATES, SAMPLE_PEER_GROUPS, SAMPLE_PEER_STOCKS } = await import('./samplePeers.js')
  if (!/^\d{6}$/.test(code)) throw appError('STOCK_NOT_FOUND', '일치하는 종목이 없어요')
  const group = SAMPLE_PEER_GROUPS[code]
  // KRICS 업종 분류에 없는 종목 (예시 데이터에 없는 6자리 코드도 같은 상태로 봄)
  if (!group) throw appError('SECTOR_NOT_FOUND', '업종 정보가 없는 종목이에요')

  const stock = { code, ...SAMPLE_PEER_STOCKS[code] }
  const leaders = group.leaders.map((c) => ({ code: c, ...SAMPLE_PEER_STOCKS[c] }))

  const comparison = {}
  for (const [period, days] of Object.entries(PERIODS)) {
    const own = change(stock.mc, days)
    const avg = weightedChange(leaders, days)
    const diff = own == null || avg.value == null ? null : round1(own - avg.value)
    comparison[period] = { stock_return: own, leader_return: avg.value, leaders_used: avg.used, diff, label: labelOf(diff) }
  }

  const row = (s, role) => ({
    code: s.code,
    name: s.name,
    role,
    return_1m: change(s.mc, PERIODS['1m']),
    return_6m: change(s.mc, PERIODS['6m']),
    is_financial: s.is_financial,
    financial_year: s.fin?.year ?? null,
    debt_ratio: s.fin?.debt_ratio ?? null,
    op_margin: s.fin?.op_margin ?? null,
    revenue_growth: s.fin?.revenue_growth ?? null,
  })

  return {
    stock: { code, name: stock.name, market: stock.market, sector: stock.sector },
    base_date: SAMPLE_PEER_BASE_DATE,
    sector_size: group.sector_size,
    rank: group.rank,
    few_peers: group.sector_size < MIN_SECTOR,
    leaders: leaders.map((s) => ({ code: s.code, name: s.name })),
    comparison,
    rows: [row(stock, 'stock'), ...leaders.map((s) => row(s, 'leader'))],
    chart: {
      '1m': chartOf(SAMPLE_PEER_DATES, [stock, ...leaders], PERIODS['1m']),
      '6m': chartOf(SAMPLE_PEER_DATES, [stock, ...leaders], PERIODS['6m']),
    },
  }
}
