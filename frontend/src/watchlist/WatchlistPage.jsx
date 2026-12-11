// SCR-06 관심 종목 관리 (screen_spec 10절, F-02, F-40)
// - 진입: 프로필 탭 관심 종목 [관리], 수료 화면 [관심 종목 등록하기]. 로그인·수료 사용자만
// - E01 종목 검색: 종목명 또는 6자리 코드 → 후보(종목명, 코드, 시장). 후보를 누르면 바로 등록. 등록한 종목은 "등록됨"
// - E02 종목 목록: 종목명, 코드, 업종, 등록일, [대장주 비교](SCR-07, 데이터 부족 종목은 비활성), [삭제], "N / 30종목"
// - E03 이번 주 맞춤 문제(맞춤 문제 API의 문항 수, [풀기]는 맞춤 문제 풀이 화면), E04 개인정보 안내
// - 관심 종목 API가 없으면(개발 서버) 개발 모드 저장소(devWatchlist.js)로 대체. 프로필 탭과 같은 목록을 씀
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import useDebounced from '../hooks/useDebounced.js'
import { useGraduated } from '../learn/graduated.jsx'
import { useLearnPreview } from '../learn/learnPreview.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { WATCHLIST_LIMIT, devAdd, devRemove, devSearch, useDevWatchlist } from './devWatchlist.js'

const SEARCH_DELAY_MS = 300
const NO_MATCH = '일치하는 종목이 없어요. 종목명이나 6자리 코드를 확인해 주세요'

/* ---------- E01 종목 검색 ---------- */

// 커뮤니티 글쓰기·종목별 게시판(community/)에서도 사용
export function StockSearch({ inputRef, registered, full, search, onPick }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState(null) // null: 검색 전, []: 일치 없음
  const q = useDebounced(query.trim(), SEARCH_DELAY_MS)

  useEffect(() => {
    if (!q) {
      setResults(null)
      return undefined
    }
    let alive = true
    search(q)
      .then((d) => alive && setResults(d.items))
      .catch(() => alive && setResults([]))
    return () => {
      alive = false
    }
  }, [q, search])

  async function pick(stock) {
    const ok = await onPick(stock)
    if (ok) {
      setQuery('')
      setResults(null)
    }
  }

  return (
    <div className="stock-search">
      <input
        ref={inputRef}
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="종목명 또는 6자리 코드"
        aria-label="종목 검색"
        maxLength={30}
        disabled={full}
      />
      {full && <p className="small muted">최대 30종목까지 등록할 수 있어요</p>}
      {results?.length === 0 && <p className="small muted">{NO_MATCH}</p>}
      {results?.length > 0 && (
        <ul className="stock-results" aria-label="검색 결과">
          {results.map((s) => {
            const done = registered.has(s.code)
            return (
              <li key={s.code}>
                <button type="button" className="stock-result" disabled={done} onClick={() => pick(s)}>
                  <strong>{s.name}</strong>
                  <span className="small muted">
                    {s.code} · {s.market}
                  </span>
                  {done && <span className="tag">등록됨</span>}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

/* ---------- E02 종목 목록 ---------- */

function WatchRow({ stock, onRemove, busy }) {
  const lacking = stock.data_status === 'insufficient'
  return (
    <li className="watch-manage-row">
      <div>
        <p className="list-title">
          {stock.name} {lacking && <span className="tag tag-retry">데이터 부족</span>}
        </p>
        <p className="small muted">
          {stock.code} · {stock.sector} · {stock.added_on} 등록
        </p>
        {lacking && <p className="small muted">데이터가 쌓이면 맞춤 문제와 대장주 비교에 들어가요</p>}
      </div>
      <div className="watch-manage-actions">
        {lacking ? (
          <button type="button" className="small-button" disabled title="데이터가 쌓이면 비교할 수 있어요">
            대장주 비교
          </button>
        ) : (
          <Link to={`/stocks/${stock.code}/peers`} className="button small-button">
            대장주 비교
          </Link>
        )}
        <button type="button" className="small-button" disabled={busy} onClick={() => onRemove(stock)}>
          삭제
        </button>
      </div>
    </li>
  )
}

/* ---------- 화면 ---------- */

function WatchlistBody() {
  const { data } = useLearnPreview()
  const devItems = useDevWatchlist()
  const [mode, setMode] = useState(null) // 'api': 관심 종목 API 사용 / 'dev': 개발 모드 저장소
  const [apiItems, setApiItems] = useState([])
  const [loadError, setLoadError] = useState(null)
  const [message, setMessage] = useState(null) // 등록·삭제 실패 안내
  const [busy, setBusy] = useState(false)
  const [weekly, setWeekly] = useState(null) // 이번 주 맞춤 문제 수. null: 불러오지 못함(숫자 없이 표시)
  const weeklySeq = useRef(0) // 마지막 요청 번호. 먼저 보낸 요청의 응답이 늦게 와도 무시
  const inputRef = useRef(null)

  useEffect(() => {
    api
      .watchlist()
      .then((d) => {
        setApiItems(d.items)
        setMode('api')
      })
      .catch((e) => (e.notImplemented ? setMode('dev') : setLoadError(e.message)))
  }, [])

  const items = mode === 'dev' ? devItems : apiItems

  // 이번 주 맞춤 문제 수: 맞춤 문제 API(GET /api/me/custom-questions)의 문항 수
  // - 백엔드가 현재 관심 종목으로 문항을 걸러, 종목 추가·삭제 뒤에도 다시 불러옴
  // - 개발 모드(관심 종목 API 없음)에서만 예시 데이터 값 사용
  const loadWeekly = useCallback(() => {
    const seq = ++weeklySeq.current
    if (mode === 'dev') {
      setWeekly(data.profile.watchlist.weeklyQuestions)
      return
    }
    api.customQuestions().then(
      (c) => seq === weeklySeq.current && setWeekly(c.questions.length),
      () => seq === weeklySeq.current && setWeekly(null),
    )
  }, [mode, data])

  useEffect(() => {
    if (mode) loadWeekly()
  }, [mode, loadWeekly])

  // 등록 종목이 없으면 검색창에 포커스 (screen_spec 10절 "등록 종목 없음")
  useEffect(() => {
    if (mode && items.length === 0) inputRef.current?.focus()
  }, [mode, items.length])

  // 종목 검색 API가 없으면 개발 모드 후보로 대체
  // - useCallback: mode가 바뀔 때만 새 함수를 만들어, 검색 칸의 useEffect가 화면을 다시 그릴 때마다 재요청하지 않게 함
  const search = useCallback(
    async (q) => {
      if (mode === 'dev') return devSearch(q)
      try {
        return await api.searchStocks(q)
      } catch (e) {
        if (e.notImplemented) return devSearch(q)
        throw e
      }
    },
    [mode],
  )

  if (loadError) return <ErrorState message={loadError} />
  if (!mode) return <Loading />

  async function add(stock) {
    setMessage(null)
    setBusy(true)
    try {
      if (mode === 'dev') devAdd(stock.code)
      else {
        const item = await api.addWatchlist(stock.code)
        setApiItems((list) => [...list, item])
        loadWeekly()
      }
      return true
    } catch (e) {
      setMessage(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  async function remove(stock) {
    setMessage(null)
    setBusy(true)
    try {
      if (mode === 'dev') devRemove(stock.code)
      else {
        await api.removeWatchlist(stock.code)
        setApiItems((list) => list.filter((s) => s.code !== stock.code))
        loadWeekly()
      }
    } catch (e) {
      setMessage(e.message)
    } finally {
      setBusy(false)
    }
  }

  const registered = new Set(items.map((s) => s.code))

  return (
    <>
      {mode === 'dev' && <p className="notice small">개발 모드: 예시 종목 (이 브라우저에만 저장)</p>}

      <StockSearch
        inputRef={inputRef}
        registered={registered}
        full={items.length >= WATCHLIST_LIMIT}
        search={search}
        onPick={add}
      />
      {message && (
        <p className="notice warn small" role="alert">
          {message}
        </p>
      )}

      <section aria-labelledby="watch-list-title">
        <div className="row-between">
          <h2 id="watch-list-title" className="section-title">
            관심 종목
          </h2>
          <span className="small">
            {items.length} / {WATCHLIST_LIMIT}종목
          </span>
        </div>
        {items.length === 0 ? (
          <p className="panel panel-soft small">관심 종목을 등록하면 매주 맞춤 문제가 나와요</p>
        ) : (
          <ul className="list watch-manage-list">
            {items.map((s) => (
              <WatchRow key={s.code} stock={s} onRemove={remove} busy={busy} />
            ))}
          </ul>
        )}
      </section>

      {items.length > 0 && (
        <article className="panel block block-lilac row-between">
          <strong>이번 주 맞춤 문제{weekly != null && ` ${weekly}개`}</strong>
          <Link to="/challenge/custom" className="button primary small-button">
            풀기
          </Link>
        </article>
      )}

      <p className="small muted">관심 종목은 맞춤 문제와 대장주 비교에만 쓰여요. 보유 수량·금액은 받지 않아요</p>
    </>
  )
}

export default function WatchlistPage() {
  const { graduated } = useGraduated()
  return (
    <section className="page">
      <h1 className="page-title">관심 종목 관리</h1>
      <RequireLogin title="관심 종목">
        {graduated === null ? (
          <Loading />
        ) : graduated ? (
          <WatchlistBody />
        ) : (
          <Locked title="관심 종목" condition="수료 후 열려요" />
        )}
      </RequireLogin>
    </section>
  )
}
