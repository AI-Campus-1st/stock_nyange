// 숫자가 이전 값에서 새 값까지 올라가는 표시 (헤더 보유 코인 SCR-00-E08, 냥이 꾸미기 코인 잔액 SCR-12-E01)
// - 값이 늘어날 때만 ms 동안 올라가고, 끝나면 pop을 잠깐 true로 바꿔 강조
// - 값이 줄거나(구매) 처음 표시할 때, 움직임 줄이기 설정이면 바로 새 값 표시
// - requestAnimationFrame: 브라우저가 화면을 다시 그릴 때마다 호출. 지난 시간 비율(0~1)만큼 값을 계산
import { useEffect, useRef, useState } from 'react'

function prefersReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

export default function useCountUp(target, ms = 700) {
  const [shown, setShown] = useState(target)
  const [pop, setPop] = useState(false)
  const prev = useRef(target)

  useEffect(() => {
    const from = prev.current
    prev.current = target
    setPop(false) // 강조 중에 값이 바뀌면 아래 정리 함수가 강조를 끄는 타이머를 취소하므로 여기서 끔
    if (target == null || from == null || target <= from || prefersReducedMotion()) {
      setShown(target)
      return undefined
    }

    let frame = 0
    let timer = 0
    const start = performance.now()
    const step = (now) => {
      const ratio = Math.min(1, (now - start) / ms)
      setShown(Math.round(from + (target - from) * ratio))
      if (ratio < 1) {
        frame = requestAnimationFrame(step)
      } else {
        setPop(true)
        timer = window.setTimeout(() => setPop(false), 250)
      }
    }
    frame = requestAnimationFrame(step)
    return () => {
      cancelAnimationFrame(frame)
      window.clearTimeout(timer)
    }
  }, [target, ms])

  return { shown, pop }
}
