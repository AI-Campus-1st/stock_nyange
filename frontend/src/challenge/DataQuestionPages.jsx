// 실데이터 문항(SCR-04-E04) 풀이 화면 (흐름 화면: 하단 탭 대신 [닫기])
// - 주소 /challenge/types/{유형}. GET /api/challenge/questions?type= 로 1문항씩, [다음 문제]면 다음 문항을 새로 받음
// - 자료: 차트(지연 로딩) + 풀이용 표. 채점은 POST /api/challenge/answers (정답·해설은 채점 응답에서 처음 받음)
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import QuestionCard from '../lesson/QuestionCard.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'

const MaterialChart = lazy(() => import('./MaterialChart.jsx'))

// 문항 자료: 차트 → 풀이용 표 (표만으로도 풀 수 있게 만든 자료)
function QuestionMaterials({ q }) {
  if (!q.chart && !q.table) return null
  return (
    <section className="panel" aria-label="자료">
      {q.chart && (
        <Suspense fallback={<Loading />}>
          <MaterialChart chart={q.chart} />
        </Suspense>
      )}
      {q.table && (
        <div className="table-scroll">
          <table className="peers-table question-table">
            <thead>
              <tr>
                {q.table.columns.map((c) => (
                  <th key={c} scope="col">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {q.table.rows.map((row, i) => (
                <tr key={i}>
                  {row.map((cell, j) =>
                    j === 0 ? (
                      <th key={j} scope="row">
                        {cell}
                      </th>
                    ) : (
                      <td key={j}>{typeof cell === 'number' ? cell.toLocaleString('ko-KR') : cell}</td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

const grade = (q) => (answer) => api.challengeAnswer(q.question_id, answer)

// 응답을 불러오는 공통 상태. load가 바뀌거나 retry하면 다시 부름
function useLoad(load, deps) {
  const [state, setState] = useState({ data: null, error: null })
  const [n, setN] = useState(0)
  useEffect(() => {
    let alive = true
    setState({ data: null, error: null })
    load()
      .then((data) => alive && setState({ data, error: null }))
      .catch((error) => alive && setState({ data: null, error }))
    return () => {
      alive = false
    }
  }, [...deps, n]) // eslint-disable-line react-hooks/exhaustive-deps
  return [state, () => setN((x) => x + 1)]
}

/* ---------- 실데이터 문항 ---------- */

function RealDataFlow({ qtype }) {
  const [{ data: q, error }, reload] = useLoad(() => api.challengeQuestion(qtype), [qtype])

  if (error?.code === 'LESSON_LOCKED') return <Locked title="아직 열리지 않은 문제 유형이에요" condition={error.message} />
  if (error?.code === 'QUESTION_NOT_FOUND') {
    return (
      <Empty
        title="지금 풀 수 있는 문제를 모두 풀었어요"
        hint="새 문제가 만들어지면 다시 풀 수 있어요"
        action={
          <Link to="/challenge" className="button primary">
            도전 탭으로
          </Link>
        }
      />
    )
  }
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!q) return <Loading />

  return (
    <div className="set-flow">
      <QuestionMaterials q={q} />
      <QuestionCard
        key={q.question_id}
        question={{ ...q, label: q.type_name }}
        showNumber={false}
        onSubmit={grade(q)}
        onNext={reload}
        nextLabel="다음 문제"
      />
      <Link to="/challenge" className="button set-quit">
        그만 풀기
      </Link>
    </div>
  )
}

export function RealDataPage() {
  const { qtype } = useParams()
  return (
    <section className="page">
      <RequireLogin title="도전">
        <RealDataFlow key={qtype} qtype={qtype} />
      </RequireLogin>
    </section>
  )
}
