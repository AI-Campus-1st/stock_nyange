// 데이터 기준 시점 (SCR-00-E05): 화면을 처음 열 때 한 번 조회
// - 응답: { base_date: 'YYYY-MM-DD' | null, last_success_at, stale }
// - 조회에 실패하면 null을 돌려주고 화면에는 기준일을 표시하지 않음 (다른 화면 동작에 영향 없음)
import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function useDataStatus() {
  const [status, setStatus] = useState(null)

  useEffect(() => {
    let active = true
    api
      .dataStatus()
      .then((body) => active && setStatus(body))
      .catch(() => active && setStatus(null))
    return () => {
      active = false
    }
  }, [])

  return status
}
