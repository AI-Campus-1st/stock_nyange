// 주간 리더보드 카드 (학습 탭: 활동 점수 learn, 도전 탭: challenge). GET /api/leaderboard/{board}
// - 정답 1문제당 1점(같은 문항은 한 주에 1번), 학습은 월~일 7일 모두 오늘의 레슨 완료 시 +10점
// - 매주 월요일 0시 초기화. 학습은 지난주 1·2·3등에게 코인 지급(rewards)
// - 순위는 부가 정보라 불러오지 못하면 카드를 그리지 않음 (탭의 다른 카드는 그대로)
import { useEffect, useState } from 'react'
import { api } from '../api.js'

const TITLE = { learn: '이번 주 학습 랭킹', challenge: '이번 주 도전 랭킹' }

function Row({ row }) {
  return (
    <li className={row.mine ? 'rank-row mine' : 'rank-row'}>
      <span className="rank-no">{row.rank}</span>
      <span className="rank-name">{row.nickname}</span>
      <span className="rank-score">{row.score}점</span>
    </li>
  )
}

// className: 화면마다 다른 배치용 클래스 (학습 탭 learn-rank, 도전 탭 is-wide)
export default function LeaderboardCard({ board, className = '' }) {
  const [data, setData] = useState(null)

  useEffect(() => {
    let alive = true
    api
      .leaderboard(board)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null))
    return () => {
      alive = false
    }
  }, [board])

  if (!data) return null
  const meOutside = data.me && !data.items.some((r) => r.mine)
  return (
    <article className={`panel leaderboard ${className}`}>
      <div className="rank-head">
        <p className="eyebrow">{TITLE[board]}</p>
        <p className="small muted">
          {data.week_start.slice(5).replace('-', '.')} ~ {data.week_end.slice(5).replace('-', '.')}, 매주 월요일 초기화
        </p>
        {data.rewards.length > 0 && (
          <p className="small muted">{data.rewards.map((coins, i) => `${i + 1}등 ${coins}코인`).join(', ')}</p>
        )}
      </div>
      {data.items.length === 0 ? (
        <p className="small">아직 순위가 없어요</p>
      ) : (
        <ol className="rank-list">
          {data.items.map((r) => (
            <Row key={r.rank} row={r} />
          ))}
          {meOutside && <Row row={data.me} />}
        </ol>
      )}
      {!data.me && data.items.length > 0 && <p className="small muted">문제를 맞히면 순위에 올라요</p>}
    </article>
  )
}
