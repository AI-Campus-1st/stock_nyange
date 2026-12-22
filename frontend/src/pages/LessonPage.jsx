// SCR-02 레슨 (흐름 화면: 하단 탭 대신 헤더 [닫기]). screen_spec 6절
// - 주소: /lesson/today(오늘의 레슨), /lesson/extra(추가 학습), /lesson/{번호}?mode=review(다시 보기)
// - 단어 카드는 테스트 문제의 단어 (서버가 문제와 1:1, 같은 순서로 줌. 다시 나온 문제도 포함)
// - 단계: 단어 카드 5장(E02) → 단어 테스트 5문제(E03, CMP-03) → 결과(E04, 맞힌 수·얻은 경험치·새로 받은 배지·코인)
//   - 코인 내역은 레슨 완료 응답의 coins(사유·금액·횟수)를 줄 이름으로 바꿔 표시. 합계가 나타날 때 헤더 보유 코인 다시 조회
// - 다시 보기: 그 레슨에서 출제된 단어의 카드만 (테스트·기록·경험치·추가 학습 횟수 반영 없음). 반복 레슨은 주소의 round로 구분
// - 체험 모드(비로그인): 1장 첫 레슨 1번만. 결과에 [로그인하고 저장], 다시 들어오면 "체험은 1번만 할 수 있어요"
// - 레슨 API(시작·답안·다시 보기)가 없으면(개발 서버) 예시 레슨(lesson/sampleLesson.js)으로 대체
//   - 예시 레슨으로 진행하면 레슨 완료 API도 부르지 않고 예시 결과를 사용 (서버에 시작 기록이 없으므로)
// - 체험 모드도 같은 레슨 API(시작·답안·완료) 사용. 서버가 비로그인이면 1장 첫 레슨을 체험 세션에 기록 (app/trial.py)
// - 테스트 문제가 없는 레슨(낼 수 있는 문항이 하나도 없음)은 카드 다음에 바로 레슨 완료
// - 시작·다시 보기 오류는 코드별 안내와 갈 곳 버튼(START_ERRORS). 그 밖의 오류만 [다시 시도]
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { api, withDevFallback } from '../api.js'
import { useAuth } from '../auth.jsx'
import { ProgressBar } from '../components/Progress.jsx'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import QuestionCard from '../lesson/QuestionCard.jsx'
import WordCard from '../lesson/WordCard.jsx'
import { useGraduated } from '../learn/graduated.jsx'
import { SAMPLE_ANSWERS, SAMPLE_QUESTIONS, SAMPLE_WORDS } from '../lesson/sampleLesson.js'
import { useWallet } from '../wallet.jsx'

const EXTRA_DAILY_LIMIT = 4
const ROW_GAP_MS = 400
// 코인 단가 초안 (shared/store_items.json): 레슨 완료 10, 단어 정답 2. 개발 모드 예시 결과에만 사용
const DEV_COIN_LESSON = 10
const DEV_COIN_PER_CORRECT = 2

function devLesson(kind) {
  return {
    lesson_id: 1,
    kind,
    chapter_no: 1,
    chapter_title: '주식',
    seq: 1,
    title: '주식과 시장 지수',
    extra_used_today: kind === 'extra' ? 1 : 0,
    words: SAMPLE_WORDS,
    questions: SAMPLE_QUESTIONS,
  }
}

// 개발 모드 채점: 서버 채점 응답과 같은 모양으로 돌려줌
function devGrade(questionId, answer) {
  const key = SAMPLE_ANSWERS[questionId]
  if (!key) throw new Error('예시 정답표에 없는 문항이에요')
  const result = answer === null ? 'skipped' : answer === key.answer ? 'correct' : 'wrong'
  return { question_id: questionId, result, answer: key.answer, explanation: key.explanation }
}

function devComplete(lesson, correct) {
  return {
    lesson_id: lesson.lesson_id,
    remaining_extra: lesson.kind === 'today' ? EXTRA_DAILY_LIMIT : EXTRA_DAILY_LIMIT - lesson.extra_used_today,
    chapter_completed: false,
    unlocked_chapter: null,
    course_completed: false,
    completed_on: null,
    coins: [
      { reason: 'lesson_complete', amount: DEV_COIN_LESSON, count: 1 },
      { reason: 'word_correct', amount: correct * DEV_COIN_PER_CORRECT, count: correct },
    ],
  }
}

// 레슨 완료 응답의 코인 내역 { reason, amount, count } → 결과 화면 한 줄 { label, amount }
// - 단어 정답은 "단어 정답 N개 × 단가", 7일 연속·배지를 한 번에 여러 번 받으면 "× N"
// - 배지 코인은 배지마다 금액이 달라 받은 배지 수만 표시 (금액은 합계)
function coinLabel({ reason, amount, count }) {
  if (reason === 'word_correct') return `단어 정답 ${count}개 × ${count ? amount / count : 0}`
  const name = { lesson_complete: '레슨 완료', chapter_complete: '챕터 완료', streak_7: '7일 연속 학습',
    course_complete: '수료', badge: '배지 획득' }[reason] ?? reason
  return count > 1 ? `${name} × ${count}` : name
}

const toCoinRows = (coins) => coins.filter((c) => c.amount > 0).map((c) => ({ label: coinLabel(c), amount: c.amount }))

// SCR-02-E00 레슨 구분 태그
function kindLabel(mode, lesson) {
  if (mode === 'trial') return '체험 레슨'
  if (mode === 'review') return '다시 보기'
  if (lesson.kind === 'extra') return `추가 학습 ${lesson.extra_used_today + 1}/${EXTRA_DAILY_LIMIT}`
  return '오늘의 레슨'
}

/* ---------- E04 결과 ---------- */

function CoinRows({ coins, onShown }) {
  // 화면에 나타난 줄 수: 0 → 내역 줄 수 → 내역 줄 수 + 1(합계). setTimeout으로 줄마다 간격을 두고 늘림
  const [visible, setVisible] = useState(0)
  const total = coins.reduce((sum, c) => sum + c.amount, 0)

  useEffect(() => {
    const steps = coins.length + 1
    const ids = []
    for (let i = 1; i <= steps; i += 1) {
      ids.push(
        window.setTimeout(() => {
          setVisible(i)
          if (i === steps) onShown(total) // 합계가 나타날 때 헤더 보유 코인 증가
        }, i * ROW_GAP_MS),
      )
    }
    // 화면을 벗어나면 남은 타이머를 모두 취소
    return () => ids.forEach((id) => window.clearTimeout(id))
  }, [coins, total, onShown])

  return (
    <div className="coin-rows">
      <p className="eyebrow">받은 코인</p>
      {coins.map((c, i) => (
        <p key={c.label} className={visible > i ? 'coin-row is-shown' : 'coin-row'}>
          <span>{c.label}</span>
          <strong>+{c.amount}</strong>
        </p>
      ))}
      <p className={visible > coins.length ? 'coin-row coin-total is-shown' : 'coin-row coin-total'}>
        <span>합계</span>
        <strong>+{total}</strong>
      </p>
    </div>
  )
}

function LessonResult({ mode, words, graded, done, onCoinsShown }) {
  const correct = graded.filter((g) => g.result === 'correct').length
  // 틀린 단어: 오답과 건너뛴 문항의 단어 (중복 제거)
  const wrongTerms = [...new Set(graded.filter((g) => g.result !== 'correct').map((g) => g.term))]
  const complete = done.data
  // 수료한 레슨인지: 수료 코인은 수료할 때 1번만 지급. course_completed는 수료 뒤 반복 레슨에서도 true
  const justGraduated = complete?.coins?.some((c) => c.reason === 'course_complete')
  // useMemo: 응답이 바뀔 때만 새 배열을 만듦. CoinRows의 useEffect가 다시 그릴 때마다 처음부터 다시 시작하지 않게 함
  const coins = useMemo(() => (complete?.coins ? toCoinRows(complete.coins) : []), [complete])

  return (
    <>
      <article className="panel result-card">
        <p className="result-score">
          {correct} / {graded.length} 맞혔어요
        </p>
        {complete?.xp_gained != null && (
          <p className="small">
            경험치 +{complete.xp_gained} · Lv.{complete.level}
          </p>
        )}
        {complete?.new_badges?.length > 0 && (
          <p className="small">
            새로 받은 배지{' '}
            {complete.new_badges.map((b) => (
              <span key={b.code} className="tag">
                {b.name}
              </span>
            ))}
          </p>
        )}
        {complete?.reward_items?.length > 0 && (
          <p className="small">
            냥이 꾸미기 아이템을 받았어요{' '}
            {complete.reward_items.map((i) => (
              <span key={i.item_id} className="tag">
                {i.name}
              </span>
            ))}{' '}
            <Link to="/store">입혀 보기</Link>
          </p>
        )}
        {coins.length > 0 && <CoinRows coins={coins} onShown={onCoinsShown} />}
      </article>

      {/* 체험 모드: 체험한 단어 5개 / 로그인: 틀린 단어(건너뛴 문항 포함) */}
      {mode === 'trial' ? (
        <article className="panel">
          <strong>체험한 단어</strong>
          <p className="small">
            {words.map((w) => (
              <span key={w.term} className="tag">
                {w.term}
              </span>
            ))}
          </p>
        </article>
      ) : (
        wrongTerms.length > 0 && (
          <article className="panel">
            <strong>틀린 단어</strong>
            <p className="small">
              {wrongTerms.map((t) => (
                <span key={t} className="tag">
                  {t}
                </span>
              ))}
            </p>
            <p className="small muted">내일 테스트에 다시 나와요</p>
          </article>
        )
      )}

      {done.error && (
        <p className="notice warn small" role="alert">
          {done.error}
        </p>
      )}

      {complete?.unlocked_chapter && (
        <article className="panel block block-mint">
          <strong>{complete.unlocked_chapter}장이 열렸어요</strong>
        </article>
      )}

      {mode === 'trial' ? (
        <article className="panel">
          <p className="small">로그인하면 기록이 저장되고 다음 레슨이 열려요</p>
          <Link to="/account?auth=login" className="button primary">
            로그인하고 저장
          </Link>
        </article>
      ) : (
        <div className="actions">
          {justGraduated && (
            <Link to="/graduation" className="button primary">
              수료 확인하기
            </Link>
          )}
          {complete?.remaining_extra > 0 && !justGraduated && (
            <Link to="/lesson/extra" className="button primary">
              추가 학습 (오늘 {complete.remaining_extra}회 남음)
            </Link>
          )}
          <Link to="/words" className="button">
            단어장 보기
          </Link>
          <Link to="/learn" className="button">
            학습으로
          </Link>
        </div>
      )}
    </>
  )
}

/* ---------- 레슨 진행 ---------- */

// 레슨 시작·다시 보기 오류 코드 → 안내 화면 (screen_spec SCR-02 상태)
// - 다시 요청해도 결과가 같은 오류라 [다시 시도] 대신 갈 곳 버튼 1개
// - 표에 없는 오류(접속 실패, 서버 오류)는 ErrorState + [다시 시도]
const TO_LEARN = { to: '/learn', label: '학습으로' }
const START_ERRORS = {
  TODAY_LESSON_REQUIRED: (e) => ({ title: e.message, to: '/lesson/today', label: '오늘의 레슨 시작' }),
  EXTRA_LIMIT_REACHED: (e) => ({ title: '오늘 학습을 모두 마쳤어요. 내일 다시 만나요', hint: e.message, ...TO_LEARN }),
  LESSON_LOCKED: (e) => ({ locked: true, title: '아직 열리지 않은 레슨이에요', hint: e.message, ...TO_LEARN }),
  TODAY_LESSON_DONE: (e) => ({ title: e.message, to: '/lesson/extra', label: '추가 학습' }),
  LESSON_ALREADY_COMPLETED: (e, key) => ({
    title: e.message,
    to: `/lesson/${encodeURIComponent(key)}?mode=review`,
    label: '다시 보기',
  }),
  ALL_LESSONS_DONE: (e) => ({ title: e.message, ...TO_LEARN }),
  LESSON_NOT_FOUND: (e) => ({ title: e.message, ...TO_LEARN }),
}

function LessonStartError({ error, lessonKey, onRetry }) {
  const toView = START_ERRORS[error.code]
  if (!toView) return <ErrorState message={error.message} onRetry={onRetry} />
  const v = toView(error, lessonKey)
  const action = (
    <Link to={v.to} className="button primary">
      {v.label}
    </Link>
  )
  return v.locked ? (
    <Locked title={v.title} condition={v.hint} action={action} />
  ) : (
    <Empty title={v.title} hint={v.hint} action={action} />
  )
}

function LessonFlow({ mode, lessonKey, round }) {
  const { reloadTrial } = useAuth()
  const { previewGain, reload } = useWallet()
  const { reload: reloadGraduated } = useGraduated()
  const [load, setLoad] = useState({ loading: true, lesson: null, error: null })
  const [step, setStep] = useState(0) // 0~4: 단어 카드, 5~9: 문제, 10: 결과 (다시 보기는 카드까지만)
  const [graded, setGraded] = useState([]) // 채점 응답 + 단어
  const [done, setDone] = useState({ data: null, error: null }) // 레슨 완료 응답

  const kind = lessonKey === 'extra' ? 'extra' : 'today'

  function fetchLesson() {
    setLoad({ loading: true, lesson: null, error: null })
    const call =
      mode === 'trial'
        ? withDevFallback(() => api.startLesson('today', 'today'), devLesson('today'))
        : mode === 'review'
          ? withDevFallback(() => api.lessonReview(lessonKey, round), devLesson('today'))
          : withDevFallback(() => api.startLesson(lessonKey === 'extra' ? 'next' : lessonKey, kind), devLesson(kind))
    call
      .then((lesson) => setLoad({ loading: false, lesson, error: null }))
      .catch((e) => setLoad({ loading: false, lesson: null, error: e })) // 코드별 안내를 위해 Error 객체 그대로
  }

  // 주소가 바뀌면 LessonPage가 key로 이 구성요소를 새로 만들므로 처음 한 번만 불러옴
  useEffect(fetchLesson, [])

  if (load.loading) return <Loading lines={5} />
  if (load.error) return <LessonStartError error={load.error} lessonKey={lessonKey} onRetry={fetchLesson} />

  const lesson = load.lesson
  const cards = lesson.words.length
  const questions = lesson.questions ?? []
  const inCards = step < cards
  const qIndex = step - cards
  const finished = mode !== 'review' && qIndex >= questions.length

  async function submitAnswer(question, answer) {
    // 예시 채점(devGrade)은 API가 없을 때만 계산 (실제 문항은 예시 정답표에 없어 미리 계산하면 오류)
    const graded1 = lesson.devFallback
      ? devGrade(question.question_id, answer)
      : await withDevFallback(() => api.answerQuestion(lesson.lesson_id, question.question_id, answer), {}).then((r) =>
          r.devFallback ? devGrade(question.question_id, answer) : r,
        )
    setGraded((list) => [...list, { ...graded1, term: question.term }])
    return graded1
  }

  async function finish() {
    setStep((s) => s + 1)
    if (mode === 'trial') {
      // 체험 완료 기록 (로그인 후 POP-02에서 저장 여부 확인). 결과 화면은 화면의 채점 결과로 표시
      if (!lesson.devFallback) await api.completeLesson(lesson.lesson_id).then(reloadTrial).catch(() => {})
      return
    }
    const correct = graded.filter((g) => g.result === 'correct').length
    if (lesson.devFallback) {
      setDone({ data: devComplete(lesson, correct), error: null })
      return
    }
    try {
      const result = await api.completeLesson(lesson.lesson_id)
      setDone({ data: result, error: null })
      // 서버가 지급한 코인을 헤더에 반영. 코인 내역이 있으면 합계가 나타날 때(CoinRows) 반영
      if (!result.coins?.some((c) => c.amount > 0)) reload()
      // 수료나 2주 연속 배지로 열리는 탭·화면 잠금 해제
      if (result.course_completed || result.new_badges?.some((b) => b.code === 'streak_2')) reloadGraduated()
    } catch (e) {
      setDone({ data: null, error: e.message })
    }
  }

  // E01 진행 표시: 카드 1/5 → 문제 1/5
  const progress = inCards
    ? { label: `카드 ${step + 1}/${cards}`, value: step + 1, total: cards }
    : { label: `문제 ${Math.min(qIndex + 1, questions.length)}/${questions.length}`, value: Math.min(qIndex + 1, questions.length), total: questions.length }

  return (
    <>
      <p className="eyebrow">
        <span className="tag">{kindLabel(mode, lesson)}</span>
        {lesson.chapter_no}장 {lesson.chapter_title} · 레슨 {lesson.seq} {lesson.title}
      </p>
      {lesson.devFallback && mode !== 'trial' && <p className="small muted">개발 모드: 예시 레슨 (서버에 기록하지 않음)</p>}

      {!finished && (
        <div className="lesson-progress">
          <span className="small">{progress.label}</span>
          <ProgressBar value={progress.value} total={progress.total} label="레슨 진행" />
        </div>
      )}

      {inCards && (
        <>
          <WordCard word={lesson.words[step]} />
          <div className="row-between">
            <button type="button" disabled={step === 0} onClick={() => setStep(step - 1)}>
              이전
            </button>
            {step < cards - 1 && (
              <button type="button" className="primary" onClick={() => setStep(step + 1)}>
                다음 카드
              </button>
            )}
            {step === cards - 1 && mode !== 'review' && (
              <button type="button" className="primary" onClick={questions.length > 0 ? () => setStep(step + 1) : finish}>
                {questions.length > 0 ? '테스트 시작' : '레슨 마치기'}
              </button>
            )}
            {step === cards - 1 && mode === 'review' && (
              <Link to="/learn" className="button primary">
                학습으로
              </Link>
            )}
          </div>
        </>
      )}

      {!inCards && !finished && (
        <QuestionCard
          // key: 문제가 바뀔 때마다 카드 상태(고른 보기, 채점 결과)를 새로 시작
          key={questions[qIndex].question_id}
          question={questions[qIndex]}
          number={qIndex + 1}
          total={questions.length}
          showNumber={false}
          skippable
          onSubmit={(answer) => submitAnswer(questions[qIndex], answer)}
          onNext={qIndex === questions.length - 1 ? finish : () => setStep(step + 1)}
          nextLabel={qIndex === questions.length - 1 ? '결과 보기' : '다음 문제'}
        />
      )}

      {finished && (
        <LessonResult
          mode={mode}
          words={lesson.words}
          graded={graded}
          done={done}
          onCoinsShown={lesson.devFallback ? previewGain : reload}
        />
      )}
    </>
  )
}

export default function LessonPage() {
  const { lessonId } = useParams()
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const { isLoggedIn, trialRecord } = useAuth()
  // 들어올 때 이미 체험했는지 (useState 초기값은 처음 한 번만 계산)
  // - 체험 결과 화면에서 기록이 생겨도(reloadTrial) 결과가 "체험은 1번만" 안내로 바뀌지 않게 함
  const [trialUsedOnEntry] = useState(() => Boolean(trialRecord))

  const review = searchParams.get('mode') === 'review'
  let body

  if (isLoggedIn) {
    body = (
      <LessonFlow
        key={location.pathname + location.search}
        mode={review ? 'review' : 'lesson'}
        lessonKey={lessonId}
        round={searchParams.get('round')}
      />
    )
  } else if (review || lessonId !== 'today') {
    // 체험 모드는 1장 첫 레슨만. 추가 학습·다시 보기는 로그인 필요
    body = (
      <Locked
        title="로그인하면 열려요"
        condition="체험 모드에서는 1장 첫 레슨만 할 수 있어요"
        action={
          <Link to="/account?auth=login" className="button primary">
            로그인 / 가입
          </Link>
        }
      />
    )
  } else if (trialUsedOnEntry) {
    body = (
      <Locked
        title="체험은 1번만 할 수 있어요"
        condition="로그인하면 기록이 저장되고 다음 레슨이 열려요"
        action={
          <Link to="/account?auth=login" className="button primary">
            로그인 / 가입
          </Link>
        }
      />
    )
  } else {
    body = <LessonFlow key={location.pathname} mode="trial" lessonKey="today" />
  }

  return <section className="page lesson-page">{body}</section>
}
