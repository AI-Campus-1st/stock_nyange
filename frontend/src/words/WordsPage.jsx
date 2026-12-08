// SCR-03 단어장 탭 (screen_spec 7절, F-43)
// - E01 요약: 배운 단어 수, 맞힌 단어 수, 다시 나올 예정 단어 수, 테스트 전 단어 수
// - E02 필터·검색: 상태 탭, 챕터 선택, 단어 검색 / 정렬: 최근 배운 순 · 가나다순
// - E03 단어 목록: 단어, 쉬운 풀이 한 줄, 상태 배지, 배운 날, 챕터·레슨, 맞힌·틀린 횟수(틀린 횟수에 건너뛴 횟수 포함)
// - E04 단어 상세: 목록에서 단어를 누르면 WordDetailModal
// - 배운 단어가 없으면 "오늘의 레슨을 시작하면 단어가 쌓여요" + [오늘의 레슨 시작]
// - 단어장 API 구현 전에는 개발 모드 예시 단어(devWords.js)로 대체
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, withDevFallback } from '../api.js'
import { Empty, ErrorState, Loading } from '../components/StatusView.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import WordDetailModal from './WordDetailModal.jsx'
import { devList, devSummary } from './devWords.js'
import { CHAPTERS, STATUS_FILTERS, STATUS_LABEL } from './status.js'

const SEARCH_DELAY_MS = 300

// 입력이 멈추고 delay가 지난 뒤의 값만 돌려줌 (글자마다 서버에 요청하지 않도록)
function useDebounced(value, delay) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(id)
  }, [value, delay])
  return debounced
}

function Summary({ summary }) {
  const items = [
    ['배운 단어', summary.learned],
    ['맞힘', summary.correct],
    ['다시 나올 예정', summary.retry],
    ['테스트 전', summary.untested],
  ]
  return (
    <dl className="panel words-summary">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt className="small muted">{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

function WordRow({ word, onOpen }) {
  return (
    <li>
      <button type="button" className="list-row word-row" onClick={() => onOpen(word)}>
        <div>
          <p className="list-title">
            {word.term} <span className={`tag status-${word.status}`}>{STATUS_LABEL[word.status]}</span>
          </p>
          <p className="word-row-explanation small">{word.explanation}</p>
          <p className="small muted">
            {word.learned_on} · {word.chapter_no}장 레슨 {word.lesson_seq} · 맞힘 {word.correct_count} · 틀림{' '}
            {word.wrong_count}
          </p>
        </div>
        <span className="chevron" aria-hidden="true">
          ›
        </span>
      </button>
    </li>
  )
}

function WordsBody() {
  const [summary, setSummary] = useState(null)
  const [list, setList] = useState(null)
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)
  const [status, setStatus] = useState('all')
  const [chapter, setChapter] = useState('')
  const [sort, setSort] = useState('recent')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(null) // 상세 모달을 연 단어
  const q = useDebounced(query.trim(), SEARCH_DELAY_MS)

  // 요약: 처음 한 번 (필터와 관계없는 전체 수)
  useEffect(() => {
    withDevFallback(() => api.wordsSummary(), devSummary())
      .then(setSummary)
      .catch((e) => setError(e.message))
  }, [reload])

  // 목록: 필터·검색·정렬이 바뀔 때마다 다시 요청
  useEffect(() => {
    let alive = true
    const params = { status, chapter, q, sort }
    withDevFallback(() => api.words(params), devList(params))
      .then((data) => alive && setList(data.items))
      .catch((e) => alive && setError(e.message))
    return () => {
      alive = false
    }
  }, [status, chapter, q, sort, reload])

  if (error)
    return (
      <ErrorState
        message={error}
        onRetry={() => {
          setError(null)
          setReload((n) => n + 1)
        }}
      />
    )
  if (!summary) return <Loading />
  if (summary.learned === 0) {
    return (
      <Empty
        title="오늘의 레슨을 시작하면 단어가 쌓여요"
        action={
          <Link to="/lesson/today" className="button primary">
            오늘의 레슨 시작
          </Link>
        }
      />
    )
  }

  return (
    <>
      <Summary summary={summary} />

      <div className="chips words-status" role="group" aria-label="상태">
        {STATUS_FILTERS.map((f) => (
          <button key={f.id} type="button" aria-pressed={status === f.id} onClick={() => setStatus(f.id)}>
            {f.label}
          </button>
        ))}
      </div>
      <div className="words-filters">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="단어 검색"
          aria-label="단어 검색"
          maxLength={30}
        />
        <select value={chapter} onChange={(e) => setChapter(e.target.value)} aria-label="챕터">
          <option value="">전체 챕터</option>
          {CHAPTERS.map((c) => (
            <option key={c.no} value={c.no}>
              {c.no}장 {c.title}
            </option>
          ))}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="정렬">
          <option value="recent">최근 배운 순</option>
          <option value="name">가나다순</option>
        </select>
      </div>

      {list === null ? (
        <Loading />
      ) : list.length === 0 ? (
        <p className="panel panel-soft small muted">조건에 맞는 단어가 없어요</p>
      ) : (
        <ul className="list" aria-label="단어 목록">
          {list.map((w) => (
            <WordRow key={`${w.term}-${w.category}`} word={w} onOpen={setOpen} />
          ))}
        </ul>
      )}

      {open && <WordDetailModal word={open} onClose={() => setOpen(null)} />}
    </>
  )
}

export default function WordsPage() {
  return (
    <section className="page">
      <h1 className="page-title">단어장</h1>
      <RequireLogin title="단어장">
        <WordsBody />
      </RequireLogin>
    </section>
  )
}
