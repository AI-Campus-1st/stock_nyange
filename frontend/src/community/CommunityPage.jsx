// SCR-10 커뮤니티 탭 (심화: F-46, F-47, F-54)
// - 이용 조건: 수료 사용자만. 비로그인은 "로그인하면 열려요", 수료 전은 "수료 후 열려요" 잠금
// - 하위 탭(E07): [게시판](기본) / [애널리스트 의견]. 주소의 ?view=analyst로 구분해 뒤로 가기로 돌아올 수 있게 함
// - [게시판] [전체]: 맨 위 한 줄 요약 카드(E11, 누르면 [애널리스트 의견]) → 안내(E06) → 정렬(E03) → 글 목록(E05)
// - 정렬: 인기순(기본, 최근 1개월 좋아요순) / 최신순
// - 글 목록은 커뮤니티 글 API 연동 전이라 예시 데이터(community/sampleData.js) 사용
// - 애널리스트 의견은 GET /api/analyst/sectors 연결. 개발 서버에서 수집된 의견이 없으면 예시 데이터로 표시
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api.js'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import { useGraduated } from '../learn/graduated.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { SAMPLE_ANALYST, SAMPLE_POSTS } from './sampleData.js'
import { relativeTime, sortPosts } from './sort.js'

const BOARDS = [
  { id: 'all', label: '전체' },
  { id: 'stock', label: '종목별' },
  { id: 'mine', label: '내 글' },
]
const SORTS = [
  { id: 'popular', label: '인기순' },
  { id: 'latest', label: '최신순' },
]
const PENDING = '커뮤니티 글 API 연동 후 사용할 수 있어요'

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
      <strong className="headline-text">{summary.headline}</strong>
      <span className="small muted">
        AI가 증권사 의견을 요약했어요 · {summary.generated_on} <span aria-hidden="true">›</span>
      </span>
    </button>
  )
}

function PostCard({ post }) {
  return (
    <li className="post-card">
      <p className="post-title">
        {post.stock && <span className="tag">{post.stock.name}</span>}
        {post.title}
      </p>
      <p className="post-body small">{post.body}</p>
      <p className="post-meta small muted">
        {post.nickname} · {relativeTime(post.created_at)} · 좋아요 {post.like_count} · 댓글 {post.comment_count}
      </p>
    </li>
  )
}

function Board({ analyst, onOpenAnalyst }) {
  const [board, setBoard] = useState('all')
  const [sort, setSort] = useState('popular')

  const posts = sortPosts(SAMPLE_POSTS, sort)
  const headline = analyst.data?.summary?.headline

  return (
    <>
      <div className="chips" role="group" aria-label="게시판 전환">
        {BOARDS.map((b) => (
          <button key={b.id} type="button" aria-pressed={board === b.id} onClick={() => setBoard(b.id)}>
            {b.label}
          </button>
        ))}
      </div>

      {board !== 'all' ? (
        <Empty title={`${BOARDS.find((b) => b.id === board).label} 게시판을 준비 중이에요`} hint={PENDING} />
      ) : (
        <>
          {/* E11 한 줄 요약: 없으면(생성 실패·의견 없음) 숨김 */}
          {headline && (
            <HeadlineCard summary={analyst.data.summary} isSample={analyst.data.isSample} onOpen={onOpenAnalyst} />
          )}
          <p className="small muted">종목 매수·매도 권유, 홍보 글은 게시되지 않아요</p>
          <div className="row-between">
            <div className="chips sort-chips" role="group" aria-label="정렬">
              {SORTS.map((s) => (
                <button key={s.id} type="button" aria-pressed={sort === s.id} onClick={() => setSort(s.id)}>
                  {s.label}
                </button>
              ))}
            </div>
            <span className="small muted">{sort === 'popular' ? '최근 1개월 · 좋아요순' : '전체 기간'}</span>
          </div>
          {posts.length === 0 ? (
            <Empty title="아직 글이 없어요. 첫 글을 남겨 보세요" />
          ) : (
            <ul className="post-list">
              {posts.map((p) => (
                <PostCard key={p.post_id} post={p} />
              ))}
            </ul>
          )}
          <p className="muted small">개발 모드: 예시 글 (서버 저장 없음)</p>
        </>
      )}

      {/* E04 글쓰기: POP-05는 커뮤니티 글 API 연동 시 연결 */}
      <button type="button" className="primary write-fab" disabled title={PENDING}>
        글쓰기
      </button>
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
        증권사 의견이며 투자 권유가 아니에요 · 출처: 미래에셋증권 리서치 리포트{isSample && ' · 개발 모드 예시'}
      </p>

      {/* E10 업계 분석 요약: 요약본 없으면 숨김. 문장은 줄바꿈으로 구분되어 옴 */}
      {summary && (
        <article className="panel block block-lilac">
          <p className="eyebrow">업계 분석 요약</p>
          {summary.text.split('\n').map((line) => (
            <p key={line} className="summary-line">
              {line}
            </p>
          ))}
          <p className="small muted">AI가 증권사 의견을 요약했어요 · {summary.generated_on}</p>
        </article>
      )}

      {sectors.length === 0 ? (
        <Empty title="아직 수집된 의견이 없어요" />
      ) : (
        <ul className="sector-list">
          {sectors.map((s) => (
            <li key={s.sector} className="panel">
              <div className="row-between">
                <strong className="panel-title">{s.sector}</strong>
                <span className="small muted">기준일 {asOf}</span>
              </div>
              <p className="small">
                비중확대 {s.counts['비중확대'] ?? 0} · 중립 {s.counts['중립'] ?? 0} · 비중축소 {s.counts['비중축소'] ?? 0}
              </p>
              <ul className="opinion-list">
                {s.opinions.map((o) => (
                  <li key={o.broker} className="row-between small">
                    <span>{o.broker}</span>
                    <span>
                      <strong>{o.opinion}</strong> · {o.published_at}
                    </span>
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

// 수료 확인 (learn/graduated.jsx). 불러오는 중이면 로딩
function RequireGraduated({ children }) {
  const { graduated } = useGraduated()
  if (graduated === null) return <Loading lines={3} />
  if (graduated) return children
  return (
    <Locked
      title="커뮤니티"
      condition="수료 후 열려요. 1~3장 레슨을 모두 마치면 다른 학습자와 이야기를 나눌 수 있어요"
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
      <h1 className="page-title">커뮤니티</h1>
      <RequireLogin title="커뮤니티">
        <RequireGraduated>
          <CommunityBody />
        </RequireGraduated>
      </RequireLogin>
    </section>
  )
}
