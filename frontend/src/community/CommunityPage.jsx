// SCR-10 커뮤니티 탭 (심화: F-46, F-47, F-54)
// - 이용 조건: 수료했거나 2주 연속 배지를 받은 회원. 비로그인은 "로그인하면 열려요", 그 밖은 "주간 목표를 2주 연속 달성하면 열려요" 잠금
// - 하위 탭(E07): [게시판](기본) / [애널리스트 의견]. 주소의 ?view=analyst로 구분해 뒤로 가기로 돌아올 수 있게 함
// - [게시판] 전환(E01)과 종목도 주소에 남김 (?board=stock&stock=005930&name=삼성전자): 글 상세의 종목 태그에서 바로 이동
// - [게시판] [전체]: 맨 위 한 줄 요약 카드(E11, 누르면 [애널리스트 의견]) → 안내(E06) → 정렬(E03) → 글 목록(E05)
// - 정렬: 인기순(기본, 최근 1개월 좋아요순) / 최신순. 정렬은 서버(GET /api/community/posts)가 처리
// - 글 목록은 20개씩 [더 보기]로 이어서 불러옴 (서버의 next_cursor 사용)
// - 애널리스트 의견은 GET /api/analyst/sectors 연결. 개발 서버에서 수집된 의견이 없으면 예시 데이터로 표시
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api.js'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import Meta from '../components/Meta.jsx'
import { IconChevron } from '../components/icons.jsx'
import useOnline from '../hooks/useOnline.js'
import { useGraduated } from '../learn/graduated.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { useToast } from '../toast.jsx'
import { StockSearch } from '../watchlist/WatchlistPage.jsx'
import Author from './Author.jsx'
import PostFormModal from './PostFormModal.jsx'
import { SAMPLE_ANALYST } from './sampleData.js'
import { HIDDEN_REASONS, relativeTime } from './sort.js'

const BOARDS = [
  { id: 'all', label: '전체' },
  { id: 'stock', label: '종목별' },
  { id: 'mine', label: '내 글' },
]
const SORTS = [
  { id: 'popular', label: '인기순' },
  { id: 'latest', label: '최신순' },
]
const NONE = new Set()

// 애널리스트 의견 불러오기: 한 줄 요약 카드와 [애널리스트 의견] 탭이 같은 응답을 함께 씀
function useAnalyst() {
  const [state, setState] = useState({ loading: true, data: null, error: null })

  function load() {
    setState({ loading: true, data: null, error: null })
    api
      .analystSectors()
      .then((data) => {
        // 개발 서버에서 의견·요약이 하나도 없으면 화면 확인용 예시로 대체 (isSample 표시)
        const empty = !data.summary && data.sectors.length === 0
        setState({ loading: false, data: import.meta.env.DEV && empty ? { ...SAMPLE_ANALYST, isSample: true } : data, error: null })
      })
      .catch((e) => setState({ loading: false, data: null, error: e.message }))
  }

  // 처음 화면에 나타날 때 한 번 불러옴 (빈 배열 []: 다시 실행할 조건 없음)
  useEffect(load, [])

  return { ...state, reload: load }
}

/* ---------- [게시판] ---------- */

function HeadlineCard({ summary, isSample, onOpen }) {
  return (
    <button type="button" className="headline-card" onClick={onOpen}>
      <span className="eyebrow">애널리스트 한 줄 요약{isSample && ' (예시)'}</span>
      <strong className="headline-text">
        {summary.headline} <IconChevron />
      </strong>
      <span className="small muted">
        AI가 증권사 의견을 요약했어요 <span className="nowrap">({summary.generated_on})</span>
      </span>
    </button>
  )
}

// 작성자 본인에게만 보이는 상태 표시 (UI-MODERATION-PENDING, UI-MODERATION-HIDDEN)
export function StatusTag({ item }) {
  if (!item.mine || item.status === 'visible') return null
  if (item.status === 'pending') return <span className="tag">확인 중이에요</span>
  return <span className="tag tag-retry">숨김 처리됨: {HIDDEN_REASONS[item.hidden_reason]}</span>
}

function PostCard({ post }) {
  return (
    <li>
      <Link to={`/community/posts/${post.post_id}`} className="post-card">
        <p className="post-title">
          {post.stock && <span className="tag">{post.stock.name}</span>}
          {post.title} <StatusTag item={post} />
        </p>
        <p className="post-body small">{post.body}</p>
        <Meta
          className="author-line small muted"
          items={[
            <Author item={post} />,
            relativeTime(post.created_at),
            `좋아요 ${post.like_count}`,
            `댓글 ${post.comment_count}`,
          ]}
        />
      </Link>
    </li>
  )
}

// 글 목록 불러오기: key(게시판·정렬·종목)가 바뀌면 처음부터, loadMore는 next_cursor로 이어서
// - 늦게 도착한 이전 요청의 응답은 버림 (요청 번호 비교)
function usePostPages(fetchPage, key) {
  const [state, setState] = useState({ items: [], next: null, loading: true, error: null })
  const requestId = useRef(0)

  const load = useCallback(
    (cursor) => {
      const id = ++requestId.current
      setState((s) => ({ ...s, items: cursor ? s.items : [], loading: true, error: null }))
      fetchPage(cursor)
        .then((d) => {
          if (id !== requestId.current) return
          setState((s) => ({ items: cursor ? [...s.items, ...d.items] : d.items, next: d.next_cursor, loading: false, error: null }))
        })
        .catch((e) => id === requestId.current && setState((s) => ({ ...s, loading: false, error: e.message })))
    },
    [fetchPage],
  )

  // key가 바뀔 때만 처음부터 다시 불러옴 (fetchPage는 매번 새 함수일 수 있어 조건에서 뺌)
  useEffect(() => load(null), [key])

  return { ...state, reload: () => load(null), loadMore: () => load(state.next) }
}

// E02 종목 선택: 검색 또는 관심 종목 칩. 선택하면 종목명과 [변경]
function StockPicker({ stock, onPick }) {
  const [watch, setWatch] = useState([])

  useEffect(() => {
    api
      .watchlist()
      .then((d) => setWatch(d.items))
      .catch(() => setWatch([]))
  }, [])

  // StockSearch는 onPick이 true를 돌려주면 검색 칸을 비움
  async function pickFound(found) {
    onPick(found)
    return true
  }

  if (stock) {
    return (
      <p className="row-between">
        <strong>{stock.name}</strong>
        <button type="button" className="link" onClick={() => onPick(null)}>
          변경
        </button>
      </p>
    )
  }
  return (
    <>
      <StockSearch registered={NONE} full={false} search={api.searchStocks} onPick={pickFound} />
      {watch.length > 0 && (
        <div className="chips" role="group" aria-label="관심 종목">
          {watch.map((s) => (
            <button key={s.code} type="button" onClick={() => onPick({ code: s.code, name: s.name })}>
              {s.name}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

function Board({ analyst, onOpenAnalyst }) {
  const [searchParams, setSearchParams] = useSearchParams()
  const board = BOARDS.some((b) => b.id === searchParams.get('board')) ? searchParams.get('board') : 'all'
  const code = searchParams.get('stock')
  const stock = board === 'stock' && code ? { code, name: searchParams.get('name') || code } : null
  const [sort, setSort] = useState('popular')
  const [writing, setWriting] = useState(false)
  const online = useOnline()
  const navigate = useNavigate()
  const { showToast } = useToast()

  // 게시판·종목을 주소에 기록 (?view 등 다른 값은 지움: [게시판] 하위 탭 안에서만 바뀜)
  function openBoard(next, picked = null) {
    setSearchParams(next === 'all' ? {} : { board: next, ...(picked && { stock: picked.code, name: picked.name }) })
  }

  const fetchPage = useCallback(
    (cursor) => {
      if (board === 'mine') return api.myCommunityPosts(cursor)
      return api.communityPosts({ stock: stock?.code, sort, cursor })
    },
    [board, stock?.code, sort],
  )
  const waiting = board === 'stock' && !stock // 종목을 고르기 전
  const pages = usePostPages(waiting ? () => Promise.resolve({ items: [], next_cursor: null }) : fetchPage,
    `${board}|${stock?.code}|${sort}`)
  const headline = analyst.data?.summary?.headline

  function saved(post) {
    setWriting(false)
    showToast(post.status === 'pending' ? '글이 등록됐어요. 냥이가 확인 중이에요' : '글이 등록됐어요')
    navigate(`/community/posts/${post.post_id}`)
  }

  return (
    <>
      <div className="chips chips-scroll" role="group" aria-label="게시판 전환">
        {BOARDS.map((b) => (
          <button key={b.id} type="button" aria-pressed={board === b.id} onClick={() => openBoard(b.id)}>
            {b.label}
          </button>
        ))}
      </div>

      {/* E11 한 줄 요약: [전체]에서만. 없으면(생성 실패·의견 없음) 숨김 */}
      {board === 'all' && headline && (
        <HeadlineCard summary={analyst.data.summary} isSample={analyst.data.isSample} onOpen={onOpenAnalyst} />
      )}
      {board === 'stock' && <StockPicker stock={stock} onPick={(picked) => openBoard('stock', picked)} />}

      {board !== 'mine' && (
        <>
          <p className="small muted">종목 매수·매도 권유, 홍보 글은 게시되지 않아요</p>
          <div className="row-between">
            <span className="small muted">{sort === 'popular' ? '최근 1개월, 좋아요 많은 순' : '전체 기간, 최신순'}</span>
            <select className="plain-select" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="정렬">
              {SORTS.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
        </>
      )}

      {waiting ? (
        <Empty title="종목을 골라 주세요" hint="종목명이나 6자리 코드로 찾을 수 있어요" />
      ) : pages.error && pages.items.length === 0 ? (
        <ErrorState message={pages.error} onRetry={pages.reload} />
      ) : pages.loading && pages.items.length === 0 ? (
        <Loading />
      ) : pages.items.length === 0 ? (
        <Empty
          title={
            board === 'mine'
              ? '아직 쓴 글이 없어요'
              : `${stock ? `${stock.name}에 ` : ''}아직 글이 없어요`
          }
        />
      ) : (
        <>
          <ul className="post-list">
            {pages.items.map((p) => (
              <PostCard key={p.post_id} post={p} />
            ))}
          </ul>
          {pages.error && <p className="notice error small">{pages.error}</p>}
          {pages.next && (
            <button type="button" onClick={pages.loadMore} disabled={pages.loading}>
              {pages.loading ? '불러오는 중이에요' : '더 보기'}
            </button>
          )}
        </>
      )}

      {/* E04 글쓰기 → POP-05. 종목별 게시판이면 그 종목으로 미리 지정 */}
      <button type="button" className="primary write-fab" disabled={!online} onClick={() => setWriting(true)}>
        글쓰기
      </button>
      {writing && (
        <PostFormModal defaultStock={stock} onClose={() => setWriting(false)} onSaved={saved} />
      )}
    </>
  )
}

/* ---------- [애널리스트 의견] ---------- */

function AnalystView({ analyst }) {
  if (analyst.loading) return <Loading />
  if (analyst.error) return <ErrorState message={analyst.error} onRetry={analyst.reload} />

  const { summary, sectors, as_of: asOf, isSample } = analyst.data

  return (
    <>
      {/* E09 안내·출처: 의견이 없어도 유지 */}
      <p className="notice warn small">
        증권사 의견이며 투자 권유가 아니에요. 출처: 미래에셋증권 리서치 리포트{isSample && ' (개발 모드 예시)'}
      </p>

      {/* E10 업계 분석 요약: 요약본 없으면 숨김. 문장은 줄바꿈으로 구분되어 옴 */}
      {summary && (
        <article className="panel block-tint">
          <p className="eyebrow">업계 분석 요약</p>
          {summary.text.split('\n').map((line) => (
            <p key={line} className="summary-line">
              {line}
            </p>
          ))}
          <p className="small muted">AI가 증권사 의견을 요약했어요 <span className="nowrap">({summary.generated_on})</span></p>
        </article>
      )}

      {sectors.length === 0 ? (
        <Empty title="아직 수집된 의견이 없어요" />
      ) : (
        <ul className="sector-list" aria-label={`업종별 의견, 기준일 ${asOf}`}>
          <li className="sector-date small muted" aria-hidden="true">
            기준일 {asOf}
          </li>
          {sectors.map((s) => (
            <li key={s.sector} className="sector-row">
              <strong className="panel-title">{s.sector}</strong>
              <Meta className="small" items={['비중확대', '중립', '비중축소'].map((k) => `${k} ${s.counts[k] ?? 0}`)} />
              <ul className="opinion-list">
                {s.opinions.map((o) => (
                  <li key={o.broker} className="row-between small">
                    <span>{o.broker}</span>
                    <Meta className="" items={[<strong>{o.opinion}</strong>, o.published_at]} />
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

/* ---------- 탭 본문 ---------- */

function CommunityBody() {
  const [searchParams, setSearchParams] = useSearchParams()
  const view = searchParams.get('view') === 'analyst' ? 'analyst' : 'board'
  const analyst = useAnalyst()

  // 하위 탭 전환: 주소를 바꿔 기록에 남김 (뒤로 가기로 [게시판] 복귀)
  // 같은 페이지 안의 전환이라 스크롤 위치가 남으므로 맨 위로 올림
  function openView(next) {
    setSearchParams(next === 'analyst' ? { view: 'analyst' } : {})
    window.scrollTo(0, 0)
  }

  return (
    <>
      <div className="tabs" role="tablist" aria-label="커뮤니티 하위 탭">
        <button type="button" role="tab" aria-selected={view === 'board'} onClick={() => openView('board')}>
          게시판
        </button>
        <button type="button" role="tab" aria-selected={view === 'analyst'} onClick={() => openView('analyst')}>
          애널리스트 의견
        </button>
      </div>
      {view === 'board' ? (
        <Board analyst={analyst} onOpenAnalyst={() => openView('analyst')} />
      ) : (
        <AnalystView analyst={analyst} />
      )}
    </>
  )
}

// 커뮤니티 이용 확인 (learn/graduated.jsx의 communityOpen: 수료 또는 2주 연속 배지). 불러오는 중이면 로딩. 글 상세(PostPage)에서도 사용
export function RequireCommunity({ children }) {
  const { communityOpen } = useGraduated()
  if (communityOpen === null) return <Loading lines={3} />
  if (communityOpen) return children
  return (
    <Locked
      title="커뮤니티"
      condition="해금 조건: 주간 목표(한 주 5일 학습)를 2주 연속 달성하거나 1~3장 레슨을 모두 마치면 열려요"
      action={
        <Link to="/learn" className="button primary">
          레슨 하러 가기
        </Link>
      }
    />
  )
}

export default function CommunityPage() {
  return (
    <section className="page">
      <h1 className="visually-hidden">커뮤니티</h1>
      <RequireLogin title="커뮤니티">
        <RequireCommunity>
          <CommunityBody />
        </RequireCommunity>
      </RequireLogin>
    </section>
  )
}
