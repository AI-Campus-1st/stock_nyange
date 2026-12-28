// 실데이터 문항(SCR-04-E04) 풀이 화면 (흐름 화면: 하단 탭 대신 [닫기])
// - 주소 /challenge/types/{유형}. GET /api/challenge/questions?type= 로 1문항씩, [다음 문제]면 다음 문항을 새로 받음
// - 자료: 차트(지연 로딩) + 풀이용 표. 채점은 POST /api/challenge/answers (정답·해설은 채점 응답에서 처음 받음)
//   - 채점 뒤 헤더 보유 코인 다시 조회 (배지 코인은 응답에 없고 서버 잔액에만 더해짐)
// - 문항 위 선수 용어 칩 → 단어 카드 모달 (자료 세트 풀이와 공용, PrereqTerms.jsx)
// - E05 풀이 요약: [그만 풀기]를 누르거나 더 풀 문제가 없을 때, 이번에 1문항 이상 풀었으면 표시 (하나도 안 풀었으면 바로 도전 탭)
//   - 이번에 푼 문항 수, 정답 수, 유형 정답률 변화(시작 전 → 지금)
//   - 정답률은 도전 탭과 같은 값(GET /api/challenge/types, 문항별 마지막 결과 기준)을 시작할 때와 요약을 열 때 1번씩 조회
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import QuestionCard from '../lesson/QuestionCard.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { useWallet } from '../wallet.jsx'
import { PrereqChips, TermModal } from './PrereqTerms.jsx'

const MaterialChart = lazy(() => import('./MaterialChart.jsx'))

// 문항 자료: 차트 → 풀이용 표 (표만으로도 풀 수 있게 만든 자료)
export function QuestionMaterials({ q }) {
  if (!q.chart && !q.table) return null
  return (
    <section className="panel is-card" aria-label="자료">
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

/* ---------- E05 풀이 요약 ---------- */

// 유형 목록 응답에서 이 유형의 푼 수·정답률 ({solved, correct_rate}). 못 받으면 null
function typeStats(qtype) {
  return api
    .challengeTypes()
    .then((d) => d.chapters.flatMap((c) => c.types).find((t) => t.qtype === qtype) ?? null)
    .catch(() => null)
}

const rateText = (t) => (t && t.correct_rate !== null ? `${t.correct_rate}%` : '처음')

// - answers: 이번에 푼 문항의 채점 결과 목록, before: 시작할 때의 유형 정답률
function RealDataSummary({ qtype, typeName, answers, before }) {
  const [after, setAfter] = useState(undefined) // 불러오는 중이면 undefined
  useEffect(() => {
    let alive = true
    typeStats(qtype).then((t) => alive && setAfter(t))
    return () => {
      alive = false
    }
  }, [qtype])

  const correct = answers.filter((r) => r === 'correct').length
  return (
    <article className="panel is-card set-summary" aria-label="풀이 요약">
      <p className="eyebrow">풀이 요약</p>
      <strong className="panel-title">{typeName}</strong>
      <dl className="summary">
        <div>
          <dt>푼 문항</dt>
          <dd>{answers.length}</dd>
        </div>
        <div>
          <dt>맞힌 문항</dt>
          <dd>{correct}</dd>
        </div>
        {after !== null && before !== null && (
          <div>
            <dt>유형 정답률</dt>
            <dd>{after === undefined ? '불러오는 중' : `${rateText(before)} → ${rateText(after)}`}</dd>
          </div>
        )}
      </dl>
      <Link to="/challenge" className="button primary">
        도전 탭으로
      </Link>
    </article>
  )
}

/* ---------- 실데이터 문항 ---------- */

function RealDataFlow({ qtype }) {
  const { reload: reloadWallet } = useWallet()
  const [{ data: q, error }, reload] = useLoad(() => api.challengeQuestion(qtype), [qtype])
  const [answers, setAnswers] = useState([]) // 이번에 푼 문항의 채점 결과 ('correct' 등)
  const [typeName, setTypeName] = useState('') // 요약 제목 (문항을 받은 뒤 기억, 소진 시에도 표시)
  const [before, setBefore] = useState(undefined) // 시작할 때의 유형 정답률. 못 받으면 null
  const [finished, setFinished] = useState(false)
  const [term, setTerm] = useState(null) // 단어 카드를 연 선수 용어

  useEffect(() => {
    let alive = true
    typeStats(qtype).then((t) => alive && setBefore(t))
    return () => {
      alive = false
    }
  }, [qtype])

  useEffect(() => {
    if (q?.type_name) setTypeName(q.type_name)
  }, [q])

  async function grade(answer) {
    const graded = await api.challengeAnswer(q.question_id, answer)
    reloadWallet()
    return graded
  }

  // 1문항 이상 풀었으면 [그만 풀기]·문제 소진 시 요약 표시
  if (answers.length > 0 && (finished || error?.code === 'QUESTION_NOT_FOUND')) {
    return <RealDataSummary qtype={qtype} typeName={typeName} answers={answers} before={before ?? null} />
  }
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
      <PrereqChips prereq={q.prereq} onPick={setTerm} />
      <QuestionCard
        key={q.question_id}
        question={{ ...q, label: q.type_name }}
        showNumber={false}
        onSubmit={grade}
        onAnswered={(a) => setAnswers((prev) => [...prev, a.result.result])}
        onNext={reload}
        nextLabel="다음 문제"
      />
      {answers.length > 0 ? (
        <button type="button" className="button set-quit" onClick={() => setFinished(true)}>
          그만 풀기
        </button>
      ) : (
        <Link to="/challenge" className="button set-quit">
          그만 풀기
        </Link>
      )}
      {term && <TermModal term={term} onClose={() => setTerm(null)} />}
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
