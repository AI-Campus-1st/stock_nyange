// 프로필 화면 관심 종목(SCR-08-E07) 목록: 관심 종목 업종 요약 API(GET /api/me/watchlist/sector-trends)
// - 목록 항목에 업종 트렌드(시장 대비)와 내 종목 vs 대장주 비교가 붙어 옴
// - API가 없으면(개발 서버) 개발 모드 저장소(devWatchlist.js) 목록을 그대로 사용. 이때 비교 한 줄은 표시하지 않음
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { useDevWatchlist } from './devWatchlist.js'

// 내 종목 vs 대장주 (docs/tech_spec.md 6-5 관심 종목 적용 문구)
const COMPARE_LABEL = { similar: '업종 흐름과 비슷', stronger: '업종보다 강함', weaker: '업종보다 약함' }

// 최근 1개월 비교 한 줄. 계산할 수 없으면 null
// - 예: "최근 1개월 업종보다 강함 +5.3%p · 업종은 시장보다 강함"
export function trendLine(stock) {
  const c = stock.comparison?.['1m']
  if (!c?.label) return null
  const diff = `${c.diff > 0 ? '+' : ''}${c.diff}%p`
  const sector = stock.sector_trend?.['1m']?.trend
  const sectorText = sector && sector !== '데이터 부족' ? ` · 업종은 ${sector}` : ''
  return `최근 1개월 ${COMPARE_LABEL[c.label]} ${diff}${sectorText}`
}

// enabled: 수료 사용자일 때만 불러옴
// - 반환: { items, loading, error }
export function useWatchSummary(enabled) {
  const devItems = useDevWatchlist()
  const [state, setState] = useState({ items: null, dev: false, error: null })

  useEffect(() => {
    if (!enabled) return
    let alive = true
    api
      .watchlistSectorTrends()
      .then((d) => alive && setState({ items: d.items, dev: false, error: null }))
      .catch((e) => alive && setState({ items: null, dev: e.notImplemented, error: e.notImplemented ? null : e.message }))
    return () => {
      alive = false
    }
  }, [enabled])

  if (state.dev) return { items: devItems, loading: false, error: null }
  return { items: state.items ?? [], loading: state.items === null && !state.error, error: state.error }
}
