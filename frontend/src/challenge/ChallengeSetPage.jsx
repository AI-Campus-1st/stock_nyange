// SCR-04-E06 도전 자료 세트 풀이 (흐름 화면: 하단 탭·챗봇 버튼 없이 헤더 [닫기]). screen_spec 8절
// - 주소: /challenge/sets/{세트 번호}
// - 자료(SetPassage)는 화면 위쪽에 고정하고 문항만 앞뒤로 넘김
//   - 세트 첫 문항은 본문 펼침으로 시작, 접힘 상태는 같은 세트 안에서 유지 (다른 세트로 가면 컴포넌트가 새로 만들어져 다시 펼침)
// - 문항: CMP-03 문항 카드. 문항마다 선수 용어 칩 → 단어 카드 모달
// - 마지막 문항 뒤 E05 풀이 요약 (푼 문항 수, 정답 수). [그만 풀기]·[닫기]로 도전 탭 복귀
// - 도전 API 구현 전에는 개발 모드 예시 세트(challenge/sampleChallenge.js)로 대체하고 채점도 예시 정답표로 함
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'
import { ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import QuestionCard from '../lesson/QuestionCard.jsx'
import WordCard from '../lesson/WordCard.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { SAMPLE_ANSWERS, SAMPLE_SETS, SAMPLE_TERMS } from './sampleChallenge.js'

// 개발 모드: 예시 세트에 없는 번호면 not_found 표시용 빈 응답
function devSet(setId) {
  return SAMPLE_SETS.find((s) => s.set_id === Number(setId)) ?? { notFound: true }
}

// 개발 모드 채점: POST /api/challenge/answers 응답과 같은 모양
function devGrade(questionId, answer) {
  const key = SAMPLE_ANSWERS[questionId]
  if (!key) throw new Error('예시 정답표에 없는 문항이에요')
  return { question_id: questionId, result: answer === key.answer ? 'correct' : 'wrong', ...key }
}

/* ---------- 자료 (제목 영역 + 접을 수 있는 본문) ---------- */

function SetPassage({ set, open, onToggle }) {
  const s = set.source
  // list 형식은 '항목: 값' 한 줄씩, text 형식은 문단. "(중략)" 줄은 흐리게
  const lines = set.passage.split('\n')
  return (
    <section className="panel set-passage" aria-label="자료">
      <div className="set-passage-head">
        <div>
          <p className="set-passage-title">{set.title}</p>
          <p className="small muted">
            {s.publisher} · {s.published_at} 기준
          </p>
        </div>
        <button type="button" className="small-button" aria-expanded={open} onClick={onToggle}>
          {open ? '접기' : '펼치기'}
        </button>
      </div>
      {open && (
        <div className="set-passage-body">
          {set.passage_format === 'list' ? (
            <ul className="passage-list">
              {lines.map((line, i) => (
                <li key={i} className={line === '(중략)' ? 'muted' : undefined}>
                  {line}
                </li>
              ))}
            </ul>
          ) : (
            lines.map((line, i) => <p key={i}>{line}</p>)
          )}
          {s.url && (
            <p className="small">
              출처 · {s.title}{' '}
              <a href={s.url} target="_blank" rel="noopener noreferrer">
                원문 보기
              </a>
            </p>
          )}
        </div>
      )}
    </section>
  )
}

/* ---------- 선수 용어 칩과 단어 카드 ---------- */

function PrereqChips({ prereq, onPick }) {
  if (!prereq?.length) return null
  return (
    <div className="prereq">
      <span className="small muted">먼저 알아 둘 단어</span>
      {prereq.map((p) => (
        <button key={`${p.term}-${p.category}`} type="button" className="chip-button" onClick={() => onPick(p)}>
          {p.term}
        </button>
      ))}
    </div>
  )
}

function TermModal({ term, onClose }) {
  // 용어 사전 API 연동 전: 예시 풀이(shared/glossary_terms.csv)에 없으면 안내만
  const word = SAMPLE_TERMS[term.term]
  return (
    <Modal title="단어 카드" onClose={onClose}>
      {word ? (
        <>
          <WordCard word={word} />
          <p className="small muted">
            분류 · {word.subcategory ? `${word.category} > ${word.subcategory}` : word.category}
          </p>
        </>
      ) : (
        <p className="muted">{term.term} 풀이를 준비 중이에요</p>
      )}
    </Modal>
  )
}

/* ---------- E05 풀이 요약 ---------- */

function SetSummary({ set, saved }) {
  const answered = Object.values(saved)
  const correct = answered.filter((a) => a.result.result === 'correct').length
  return (
    <article className="panel set-summary" aria-label="풀이 요약">
      <p className="eyebrow">풀이 요약</p>
      <strong className="panel-title">{set.title}</strong>
      <dl className="summary">
        <div>
          <dt>푼 문항</dt>
          <dd>
            {answered.length} / {set.questions.length}
          </dd>
        </div>
        <div>
          <dt>맞힌 문항</dt>
          <dd>{correct}</dd>
        </div>
      </dl>
      <Link to="/challenge" className="button primary">
        도전 탭으로
      </Link>
    </article>
  )
}

/* ---------- 풀이 흐름 ---------- */

function SetFlow({ setId }) {
  const [set, setSet] = useState(null)
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)
  const [index, setIndex] = useState(0) // 지금 보는 문항 위치 (0부터)
  const [saved, setSaved] = useState({}) // 문항 ID → {picked, result}. 이전 문항으로 돌아가도 결과 유지
  const [passageOpen, setPassageOpen] = useState(true)
  const [finished, setFinished] = useState(false)
  const [term, setTerm] = useState(null) // 단어 카드를 연 선수 용어

  useEffect(() => {
    let alive = true
    setError(null)
    withDevFallback(() => api.challengeSet(setId), devSet(setId))
      .then((data) => alive && setSet(data))
      .catch((e) => alive && setError(e))
    return () => {
      alive = false
    }
  }, [setId, reload])

  if (error?.code === 'LESSON_LOCKED') {
    return <Locked title="아직 열리지 않은 자료 세트예요" condition={error.message} />
  }
  if (error) return <ErrorState message={error.message} onRetry={() => setReload((n) => n + 1)} />
  if (!set) return <Loading />
  if (set.notFound) return <ErrorState message="자료 세트를 찾지 못했어요" />

  const questions = set.questions
  const q = questions[index]
  const last = index === questions.length - 1

  // 예시 세트로 진행 중이면 채점도 예시 정답표로 (서버에는 이 문항이 없음)
  const grade = (answer) => (set.devFallback ? devGrade(q.question_id, answer) : api.challengeAnswer(q.question_id, answer))

  function next() {
    if (last) setFinished(true)
    else setIndex(index + 1)
  }

  return (
    <div className="set-flow">
      {set.devFallback && <p className="notice small">개발 모드: 예시 자료 세트 (서버에 기록하지 않음)</p>}
      <SetPassage set={set} open={passageOpen} onToggle={() => setPassageOpen((v) => !v)} />

      {finished ? (
        <SetSummary set={set} saved={saved} />
      ) : (
        <>
          <div className="row-between set-progress">
            <strong className="small">
              문제 {index + 1}/{questions.length}
            </strong>
            <button type="button" className="link small" disabled={index === 0} onClick={() => setIndex(index - 1)}>
              이전 문제
            </button>
          </div>
          <PrereqChips prereq={q.prereq} onPick={setTerm} />
          <QuestionCard
            key={q.question_id}
            question={{ ...q, qtype: 'set' }}
            number={index + 1}
            total={questions.length}
            showNumber={false}
            saved={saved[q.question_id]}
            onSubmit={grade}
            onAnswered={(a) => setSaved((prev) => ({ ...prev, [q.question_id]: a }))}
            onNext={next}
            nextLabel={last ? '풀이 요약 보기' : '다음 문제'}
          />
          <Link to="/challenge" className="button set-quit">
            그만 풀기
          </Link>
        </>
      )}

      {term && <TermModal term={term} onClose={() => setTerm(null)} />}
    </div>
  )
}

export default function ChallengeSetPage() {
  const { setId } = useParams()
  return (
    <section className="page">
      <RequireLogin title="도전">
        {/* key: 다른 세트로 이동하면 상태(문항 위치·접힘·풀이 기록)를 새로 시작 */}
        <SetFlow key={setId} setId={setId} />
      </RequireLogin>
    </section>
  )
}
