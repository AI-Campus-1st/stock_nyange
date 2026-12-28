// SCR-13 오늘의 문제 풀이 (F-57, F-58). screen_spec 21절
// - 주소: /news/{카드 번호}/quiz. 흐름 화면이라 하단 탭과 챗봇 버튼 없이 헤더 [닫기]
// - 카드 상세(GET /api/news/{id})의 문항을 한 문제씩 CMP-03으로 풀이 → 결과(E05)
//   - 이미 푼 문항은 처음 제출한 답과 해설로 보여 주고, 처음 들어올 때는 아직 풀지 않은 첫 문항부터 시작
//   - 모두 풀었으면 1번 문항부터 다시 표시 (POP-13과 E05의 [문제 다시 보기])
//   - 용어 풀이 툴팁(CMP-02)은 답을 제출한 뒤에만 표시 (tipsAfterAnswer)
// - 채점: POST /api/news/answers. 로그인 사용자가 두 카드의 문제를 모두 풀면 응답의 reward로 토스트 표시
//   - 맞혔거나 reward를 받으면 헤더 보유 코인 다시 조회 (배지 코인은 응답에 없고 서버 잔액에만 더해짐)
// - 비로그인: 안내 바(E02)로 로그인 유도. 푼 기록은 서버 세션에 보관했다가 로그인 때 계정으로 옮김 (보상 없음)
//   - 업종 카드는 로그인 전용이라 401이면 로그인 안내
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import { ProgressBar } from '../components/Progress.jsx'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import QuestionCard from '../lesson/QuestionCard.jsx'
import { useToast } from '../toast.jsx'
import { useWallet } from '../wallet.jsx'

// 상세 응답의 푼 문항 → QuestionCard saved 모양 {picked, result}
function savedOf(q) {
  if (!q.result) return null
  return { picked: q.my_answer, result: { result: q.result, answer: q.answer, explanation: q.explanation } }
}

function LoadError({ error, onRetry }) {
  if (error.status === 401) {
    return (
      <Locked
        title="로그인하면 열려요"
        condition="관심 업종 뉴스는 로그인한 사용자에게 보여 드려요"
        action={
          <Link to="/account?auth=login" className="button primary">
            로그인 / 가입
          </Link>
        }
      />
    )
  }
  if (error.status === 404) {
    return (
      <Empty
        title={error.message}
        action={
          <Link to="/home" className="button primary">
            홈으로
          </Link>
        }
      />
    )
  }
  return <ErrorState message={error.message} onRetry={onRetry} />
}

// E05 결과: 맞힌 수 / 문제 수, 문항별 정오, [홈으로] [문제 다시 보기]
function QuizResult({ questions, saved, onReview }) {
  const correct = questions.filter((q) => saved[q.question_id]?.result.result === 'correct').length
  return (
    <>
      <article className="panel is-card result-card">
        <img src="/mascot/mascot_happy.webp" alt="" width="96" height="96" />
        <p className="result-score">
          {correct} / {questions.length} 맞혔어요
        </p>
        <ol className="news-result-list">
          {questions.map((q, i) => {
            const ok = saved[q.question_id]?.result.result === 'correct'
            return (
              <li key={q.question_id} className="row-between small">
                <span>
                  {i + 1}. {q.term}
                </span>
                <span className={ok ? 'tag tag-done' : 'tag'}>{ok ? '맞힘' : '틀림'}</span>
              </li>
            )
          })}
        </ol>
      </article>
      <div className="actions">
        <Link to="/home" className="button primary">
          홈으로
        </Link>
        <button type="button" onClick={onReview}>
          문제 다시 보기
        </button>
      </div>
    </>
  )
}

export default function NewsQuizPage() {
  const { briefId } = useParams()
  const { isLoggedIn } = useAuth()
  const { showToast } = useToast()
  const { reload: reloadWallet } = useWallet()
  const [load, setLoad] = useState({ loading: true, data: null, error: null })
  const [saved, setSaved] = useState({}) // 문항 번호 → {picked, result}
  const [step, setStep] = useState(0) // 0 ~ 문항 수 - 1: 문제, 문항 수: 결과

  function fetchDetail() {
    setLoad({ loading: true, data: null, error: null })
    api
      .newsDetail(briefId)
      .then((data) => {
        const prev = {}
        data.questions.forEach((q) => {
          const s = savedOf(q)
          if (s) prev[q.question_id] = s
        })
        const first = data.questions.findIndex((q) => !q.result)
        setSaved(prev)
        setStep(first === -1 ? 0 : first) // -1: 안 푼 문항이 없음(모두 풀었음)
        setLoad({ loading: false, data, error: null })
      })
      .catch((e) => setLoad({ loading: false, data: null, error: e }))
  }

  useEffect(fetchDetail, [briefId])

  async function submit(question, answer) {
    const graded = await api.newsAnswer(question.question_id, answer)
    if (graded.reward) showToast(`경험치 +${graded.reward.xp}, 코인 +${graded.reward.coins}`)
    if (graded.reward || graded.result === 'correct') reloadWallet()
    return graded
  }

  let body
  if (load.loading) body = <Loading lines={5} />
  else if (load.error) body = <LoadError error={load.error} onRetry={fetchDetail} />
  else {
    const d = load.data
    const questions = d.questions
    const finished = step >= questions.length
    const q = questions[step]
    body = (
      <>
        <p className="eyebrow">
          오늘의 문제{d.kind === 'sector' && `: ${d.sector_name}`}
        </p>
        <p className="small muted">{d.headline}</p>

        {!isLoggedIn && (
          <div className="notice small news-guest-bar">
            <span>로그인하고 오늘의 문제를 모두 풀면 경험치와 코인을 받아요</span>
            <Link to="/account?auth=login" className="button small-button">
              로그인 / 가입
            </Link>
          </div>
        )}

        {questions.length === 0 && (
          <Empty
            title="오늘은 문제를 준비하지 못했어요"
            action={
              <Link to="/home" className="button primary">
                홈으로
              </Link>
            }
          />
        )}

        {questions.length > 0 && !finished && (
          <>
            <div className="lesson-progress">
              <span className="small">
                {step + 1} / {questions.length}
              </span>
              <ProgressBar value={step + 1} total={questions.length} label="오늘의 문제 진행" />
            </div>
            <QuestionCard
              // key: 문제가 바뀔 때마다 카드 상태(고른 보기, 채점 결과)를 새로 시작
              key={q.question_id}
              question={q}
              number={step + 1}
              total={questions.length}
              showNumber={false}
              reportable={isLoggedIn}
              tipsAfterAnswer
              saved={saved[q.question_id]}
              onSubmit={(answer) => submit(q, answer)}
              onAnswered={(s) => setSaved((prev) => ({ ...prev, [q.question_id]: s }))}
              onNext={() => {
                setStep(step + 1)
                // 다음 문항도 이미 풀었으면 해설까지 길게 표시되어 스크롤이 아래에 남으므로 맨 위로 올림
                if (saved[questions[step + 1]?.question_id]) window.scrollTo(0, 0)
              }}
              nextLabel={step === questions.length - 1 ? '결과 보기' : '다음 문제'}
            />
          </>
        )}

        {questions.length > 0 && finished && (
          <QuizResult questions={questions} saved={saved} onReview={() => setStep(0)} />
        )}
      </>
    )
  }

  return <section className="page lesson-page news-quiz-page">{body}</section>
}
