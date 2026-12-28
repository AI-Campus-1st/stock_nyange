// SCR-03 단어장 탭 (screen_spec 7절, F-43)
// - E01 요약: 배운 단어 수, 맞힌 단어 수, 다시 나올 예정 단어 수, 테스트 전 단어 수
// - E02 필터·검색: 상태 탭, 단어 검색 / 정렬: 최근 배운 순 · 가나다순
// - E05 장 카드: 1·2·3장 카드를 눌러 접고 펼침 (처음에는 모두 접힘, 펼친 장은 이 브라우저에 기억)
//   - 아직 배우지 않은 단어도 표시하고, 배운 단어가 위에 옴 (순서는 서버가 정함)
//   - 검색어가 있거나 상태를 고르면 장 카드 대신 일치하는 단어만 한 목록으로 표시
// - E03 단어 목록: 단어, 쉬운 풀이 한 줄, 상태 배지, 배운 날, 챕터·레슨, 맞힌·틀린 횟수(틀린 횟수에 건너뛴 횟수 포함)
// - E04 단어 상세: 목록에서 단어를 누르면 WordDetailModal
// - 배운 단어가 없으면 장 카드 위에 "오늘의 레슨을 시작하면 배운 단어가 표시돼요" + [오늘의 레슨 시작]
// - 단어장 API가 없는 개발 환경에서는 예시 단어(devWords.js)로 대체
// - 레슨에서 빠진 단어(chapter_no가 null)는 챕터·레슨 표시를 생략하고 '그 밖의 단어' 카드에 표시 (있을 때만)
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, withDevFallback } from '../api.js'
import { ErrorState, Loading } from '../components/StatusView.jsx'
import Meta from '../components/Meta.jsx'
import { IconChevron, IconSearch } from '../components/icons.jsx'
import useDebounced from '../hooks/useDebounced.js'
import { useOpenChapters } from '../hooks/useOpenChapters.js'
import RequireLogin from '../pages/RequireLogin.jsx'
import WordDetailModal from './WordDetailModal.jsx'
import { devList, devSummary } from './devWords.js'
import { CHAPTERS, STATUS_FILTERS, STATUS_LABEL } from './status.js'

const SEARCH_DELAY_MS = 300
const TODO_STATUS = ['retry', 'untested'] // 배지로 알릴 상태: 아직 풀 문제가 남은 단어

function Summary({ summary }) {
  const items = [
    ['배운 단어', summary.learned],
    ['맞힘', summary.correct],
    ['다시 나올 예정', summary.retry],
    ['테스트 전', summary.untested],
  ]
  return (
    <dl className="words-summary">
      {items.map(([label, value]) => (
        // 맨 앞 '배운 단어' 수만 와인색으로 강조
        <div key={label} className={label === '배운 단어' ? 'is-key' : undefined}>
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
            {word.term}{' '}
            {/* 상태 배지는 할 일이 남은 단어에만. 맞힌 단어와 배우기 전 단어는 아래 줄에서 알 수 있음 */}
            {TODO_STATUS.includes(word.status) && (
              <span className={`tag status-${word.status}`}>{STATUS_LABEL[word.status]}</span>
            )}
          </p>
          <p className="word-row-explanation small">{word.explanation}</p>
          <Meta
            items={
              word.status === 'new'
                ? [`${word.chapter_no}장 레슨 ${word.lesson_seq}에서 배워요`]
                : [
                    word.learned_on,
                    word.chapter_no && `${word.chapter_no}장 레슨 ${word.lesson_seq}`,
                    `맞힘 ${word.correct_count}`,
                    `틀림 ${word.wrong_count}`,
                  ]
            }
          />
        </div>
        <span className="chevron" aria-hidden="true">
          <IconChevron />
        </span>
      </button>
    </li>
  )
}

function WordList({ words, onOpen }) {
  return (
    <ul className="list is-cols" aria-label="단어 목록">
      {words.map((w) => (
        <WordRow key={`${w.term}-${w.category}`} word={w} onOpen={onOpen} />
      ))}
    </ul>
  )
}

// E05 장 카드 1개. 제목 줄 전체가 접기·펼치기 버튼이고, 단어 목록은 펼친 장만 그림
function WordChapter({ no, title, words, expanded, onToggle, onOpen }) {
  const bodyId = `words-ch-${no}-body`
  const learned = words.filter((w) => w.status !== 'new').length
  return (
    <section className="panel chapter-card" aria-labelledby={`words-ch-${no}`}>
      <h2 id={`words-ch-${no}`} className="section-title">
        <button type="button" className="chapter-toggle" aria-expanded={expanded} aria-controls={bodyId} onClick={onToggle}>
          <span>{title}</span>
          <span className="chapter-toggle-meta">
            <span className="small muted">
              배운 단어 {learned} / {words.length}
            </span>
            <span className={`chevron chapter-chevron${expanded ? ' is-open' : ''}`} aria-hidden="true">
              <IconChevron />
            </span>
          </span>
        </button>
      </h2>
      {expanded && (
        <div id={bodyId}>
          {words.length > 0 ? <WordList words={words} onOpen={onOpen} /> : <p className="small muted">아직 단어가 없어요</p>}
        </div>
      )}
    </section>
  )
}

function WordChapters({ words, onOpen }) {
  const { openChapters, toggleChapter } = useOpenChapters('words-open-chapters')
  const groups = CHAPTERS.map((c) => ({
    no: c.no,
    title: `${c.no}장 ${c.title}`,
    words: words.filter((w) => w.chapter_no === c.no),
  }))
  const rest = words.filter((w) => !CHAPTERS.some((c) => c.no === w.chapter_no))
  if (rest.length > 0) groups.push({ no: 0, title: '그 밖의 단어', words: rest })
  return (
    <div className="chapter-list">
      {groups.map((g) => (
        <WordChapter
          key={g.no}
          {...g}
          expanded={openChapters.includes(g.no)}
          onToggle={() => toggleChapter(g.no)}
          onOpen={onOpen}
        />
      ))}
    </div>
  )
}

function WordsBody() {
  const [summary, setSummary] = useState(null)
  const [list, setList] = useState(null) // { words, narrowed }. narrowed: 검색이나 상태로 좁힌 목록인지
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)
  const [status, setStatus] = useState('all')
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
    const params = { status, q, sort }
    const narrowed = q !== '' || status !== 'all'
    withDevFallback(() => api.words(params), devList(params))
      .then((data) => alive && setList({ words: data.items, narrowed }))
      .catch((e) => alive && setError(e.message))
    return () => {
      alive = false
    }
  }, [status, q, sort, reload])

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

  return (
    // 넓은 화면에서는 맨 위 한 줄에 검색과 요약을 나란히 두고, 단어 목록은 2열
    <div className="words-layout">
      <div className="words-top">
        <div className="words-search">
          <IconSearch />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="단어 검색"
            aria-label="단어 검색"
            maxLength={30}
          />
        </div>
        <Summary summary={summary} />
      </div>
      {summary.learned === 0 && (
        <div className="panel block-tint">
          <p className="small">오늘의 레슨을 시작하면 배운 단어가 표시돼요</p>
          <Link to="/lesson/today" className="button primary">
            오늘의 레슨 시작
          </Link>
        </div>
      )}

      <div className="words-tools">
        <div className="chips chips-scroll" role="group" aria-label="상태">
          {STATUS_FILTERS.map((f) => (
            <button key={f.id} type="button" aria-pressed={status === f.id} onClick={() => setStatus(f.id)}>
              {f.label}
            </button>
          ))}
        </div>
        <select className="words-sort" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="정렬">
          <option value="recent">최근 배운 순</option>
          <option value="name">가나다순</option>
        </select>
      </div>

      {list === null ? (
        <Loading />
      ) : !list.narrowed ? (
        <WordChapters words={list.words} onOpen={setOpen} />
      ) : list.words.length === 0 ? (
        <p className="panel panel-soft small muted">조건에 맞는 단어가 없어요</p>
      ) : (
        <WordList words={list.words} onOpen={setOpen} />
      )}

      {open && <WordDetailModal word={open} onClose={() => setOpen(null)} />}
    </div>
  )
}

export default function WordsPage() {
  return (
    <section className="page page-wide">
      <h1 className="visually-hidden">단어장</h1>
      <RequireLogin title="단어장">
        <WordsBody />
      </RequireLogin>
    </section>
  )
}
