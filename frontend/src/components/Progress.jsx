// 진행 막대 2종
// - GoalBar: 주간 목표 "N/5일" (SCR-01-E04). 목표 칸 수만큼 점을 찍고, 완료한 날까지 채움
// - ProgressBar: 챕터 진도 "맞힌 문제 N / 전체 M문제" (SCR-01-E05, SCR-08-E02)
// - 채운 막대는 바깥 막대(position: relative) 위에 겹친 안쪽 막대(position: absolute)의 너비(%)로 표시

export function GoalBar({ done, goal }) {
  const filled = Math.min(done, goal)
  return (
    <div className="goal-bar" role="img" aria-label={`이번 주 ${goal}일 중 ${done}일 완료`}>
      <span className="goal-fill" style={{ width: `${(filled / goal) * 100}%` }} />
      {Array.from({ length: goal }, (_, i) => (
        <span key={i} className={i < filled ? 'goal-dot is-on' : 'goal-dot'} style={{ left: `${((i + 0.5) / goal) * 100}%` }} />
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
