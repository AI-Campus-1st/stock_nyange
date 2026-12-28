// 진행 표시 2종
// - GoalPaws: 주간 목표 "N/5일" (SCR-01-E04). 목표 일수만큼 발바닥 도장을 놓고 완료한 날까지 와인색으로 표시
// - ProgressBar: 챕터 진도 "맞힌 단어 N / 전체 M단어" (SCR-01-E05, SCR-08-E02)
// - 채운 막대는 바깥 막대(position: relative) 위에 겹친 안쪽 막대(position: absolute)의 너비(%)로 표시

// 발바닥 도장 1개: 원 바탕(글자색을 따라감) + 발가락 4개와 발볼(CSS .paw)
function Paw({ on }) {
  return (
    <svg viewBox="0 0 46 46" className={on ? 'is-on' : undefined}>
      <circle cx="23" cy="23" r="23" fill="currentColor" />
      <g className="paw">
        <ellipse cx="13" cy="21" rx="3.4" ry="4.4" transform="rotate(-24 13 21)" />
        <ellipse cx="19.4" cy="14.6" rx="3.5" ry="4.7" transform="rotate(-7 19.4 14.6)" />
        <ellipse cx="26.6" cy="14.6" rx="3.5" ry="4.7" transform="rotate(7 26.6 14.6)" />
        <ellipse cx="33" cy="21" rx="3.4" ry="4.4" transform="rotate(24 33 21)" />
        <path d="M23 21.5c4.6 0 9 5 9 8.8 0 2.6-2 3.9-4.2 3.9-1.8 0-3-.8-4.8-.8s-3 .8-4.8 .8c-2.2 0-4.2-1.3-4.2-3.9 0-3.8 4.4-8.8 9-8.8z" />
      </g>
    </svg>
  )
}

// style의 --goal: 목표 일수만큼 칸을 나누도록 CSS에 넘기는 값
export function GoalPaws({ done, goal }) {
  const filled = Math.min(done, goal)
  return (
    <div className="goal-paws" style={{ '--goal': goal }} role="img" aria-label={`이번 주 ${goal}일 중 ${done}일 완료`}>
      {Array.from({ length: goal }, (_, i) => (
        <Paw key={i} on={i < filled} />
      ))}
    </div>
  )
}

export function ProgressBar({ value, total, label }) {
  const pct = total > 0 ? Math.round((value / total) * 100) : 0
  return (
    <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={value} aria-label={label}>
      <span className="progress-fill" style={{ width: `${pct}%` }} />
    </div>
  )
}
