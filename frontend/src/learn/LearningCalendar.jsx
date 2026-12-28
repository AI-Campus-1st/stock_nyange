// SCR-08-E03 학습 달력: 월 달력 (월~일 7칸)
// - 오늘의 레슨을 마친 날 표시, 오늘 날짜 테두리, 주(줄)마다 목표 달성(5일 이상) 표시, 연속 달성 주
//   - 아직 시작하지 않은 주는 목표 칸을 비움 (0/5로 보이지 않게)
// - [이전 달] [다음 달]로 이동. 다음 달은 이번 달까지만 (앞으로의 달은 기록이 없음)
// - 처음 달은 프로필 화면이 함께 불러온 GET /api/me/learning의 calendar(이번 달). 다른 달은 ?month=YYYY-MM로 다시 조회
import { useState } from 'react'
import { api } from '../api.js'
import { IconChevron } from '../components/icons.jsx'

const WEEK_DAYS = ['월', '화', '수', '목', '금', '토', '일']

// 'YYYY-MM' 기준으로 n달 이동
function shiftMonth(month, n) {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(Date.UTC(y, m - 1 + n, 1))
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`
}

// 'YYYY-MM-DD'에 n일 더한 날짜 문자열 (시간대 영향을 받지 않게 UTC로 계산)
function addDays(iso, n) {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

// 한국 시간 기준 오늘 'YYYY-MM-DD' (서버의 날짜 기준과 같음)
function todayKst() {
  return new Date(Date.now() + 9 * 60 * 60 * 1000).toISOString().slice(0, 10)
}

function monthLabel(month) {
  const [y, m] = month.split('-')
  return `${y}년 ${Number(m)}월`
}

export default function LearningCalendar({ initial }) {
  const [cal, setCal] = useState(initial) // 지금 보이는 달의 calendar 응답
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const latest = initial.month // 이번 달 (다음 달 이동의 끝)

  async function go(n) {
    setBusy(true)
    setError(null)
    try {
      const d = await api.learning({ month: shiftMonth(cal.month, n), limit: 1 })
      setCal(d.calendar)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const done = new Set(cal.done_dates)
  const today = todayKst()
  return (
    <div className="calendar">
      <div className="calendar-head">
        <button type="button" className="small-button" onClick={() => go(-1)} disabled={busy} aria-label="이전 달">
          <IconChevron className="is-back" />
        </button>
        <strong aria-live="polite">{monthLabel(cal.month)}</strong>
        <button
          type="button"
          className="small-button"
          onClick={() => go(1)}
          disabled={busy || cal.month >= latest}
          aria-label="다음 달"
        >
          <IconChevron />
        </button>
      </div>
      {error && <p className="notice error small">{error}</p>}
      <table className="calendar-grid">
        <caption className="visually-hidden">{monthLabel(cal.month)} 오늘의 레슨 완료일과 주별 목표 달성</caption>
        <thead>
          <tr>
            {WEEK_DAYS.map((d) => (
              <th key={d} scope="col">
                {d}
              </th>
            ))}
            <th scope="col">목표</th>
          </tr>
        </thead>
        <tbody>
          {cal.weeks.map((w) => (
            <tr key={w.monday}>
              {WEEK_DAYS.map((_, i) => {
                const day = addDays(w.monday, i)
                const inMonth = day.startsWith(cal.month) // 앞뒤 달의 날짜는 흐리게, 완료 표시 없음
                const isDone = inMonth && done.has(day)
                const cls = [!inMonth && 'is-other', isDone && 'is-done', day === today && 'is-today'].filter(Boolean)
                return (
                  <td key={day} className={cls.join(' ')} aria-current={day === today ? 'date' : undefined}>
                    <span className="calendar-day">{Number(day.slice(8))}</span>
                    {isDone && <span className="visually-hidden">완료</span>}
                  </td>
                )
              })}
              <td className="calendar-week">
                {w.monday > today ? null : w.achieved ? (
                  <span className="tag tag-done">달성</span>
                ) : (
                  <span className="small muted">{w.done_days}/5</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        {cal.streak_weeks > 0 ? `${cal.streak_weeks}주 연속 달성 중` : '한 주에 5일 학습하면 목표 달성이에요'}
      </p>
    </div>
  )
}
