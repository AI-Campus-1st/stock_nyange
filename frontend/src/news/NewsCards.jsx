// 홈 탭 오늘의 뉴스 카드(SCR-14-E01·E02)와 상세 팝업(POP-13). screen_spec 21절
// - E01 일반 시황 카드는 누구나, E02 관심 업종 카드는 로그인 사용자에게 개인화 업종 카드가 있을 때만 (GET /api/news/today)
// - 카드를 누르면 POP-13: 헤드라인, 요약, 심화 내용(사전 용어 툴팁), 출처, [오늘의 문제 풀기] → SCR-13
// - 뉴스 카드가 없으면 E01 자리에 "오늘의 뉴스를 준비 중이에요", 불러오기 실패는 E01 자리에만 [다시 시도]
// - 로그인 상태가 바뀌거나 관심 업종을 바꾸면(SECTOR_EVENT) 다시 조회
// - 용어 풀이 툴팁(CMP-02): 카드 요약과 팝업의 헤드라인·요약·심화 내용 안의 사전 용어(DB 용어 사전, GET /api/glossary)
//   - 카드는 전체가 버튼이라 버튼 안에 버튼을 넣을 수 없어 nested 툴팁(글자, 마우스 올림으로 열림) 사용
//   - 카드 헤드라인은 1줄 말줄임(overflow: hidden)이라 툴팁 상자가 잘리므로 툴팁 없이 표시
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import GlossaryText from '../components/GlossaryText.jsx'
import Modal from '../components/Modal.jsx'
import { Empty, ErrorState, Loading } from '../components/StatusView.jsx'
import { SECTOR_EVENT } from './SectorPickModal.jsx'

// 'YYYY-MM-DD' → 'M월 D일'
export function shortDate(iso) {
  const [, m, d] = iso.split('-').map(Number)
  return `${m}월 ${d}일`
}

// 카드 머리글 작은 제목: 일반 시황은 "오늘의 뉴스", 업종 카드는 "관심 업종 · 업종명"
export function cardTitle(card) {
  return card.kind === 'sector' ? `관심 업종 · ${card.sector_name}` : '오늘의 뉴스'
}

function useNewsToday(isLoggedIn) {
  const [state, setState] = useState({ loading: true, data: null, error: null })

  const reload = useCallback(() => {
    setState((s) => ({ ...s, loading: true, error: null }))
    api
      .newsToday()
      .then((data) => setState({ loading: false, data, error: null }))
      .catch((e) => setState({ loading: false, data: null, error: e.message }))
  }, [])

  useEffect(() => {
    reload()
    window.addEventListener(SECTOR_EVENT, reload)
    return () => window.removeEventListener(SECTOR_EVENT, reload)
  }, [reload, isLoggedIn])

  return { ...state, reload }
}

// 문제가 없는 카드(생성 실패·출제 중지)의 안내. 서버도 이 카드를 푼 것으로 세어 보상을 판단
const NO_QUESTION_TEXT = '오늘은 문제가 없어 완료로 처리했어요'

// 카드 아래 문제 상태 → { text, state }. state: 'pending' / 'done'
// - 상태는 작은 표시(누를 수 없는 글자 상자)로 그림. 점 색으로 구분: 안 푼 문제가 있으면 빨강, 모두 풀었거나 문제가 없으면 초록
//   - 하나도 안 풀었으면 "아직 안 풀었어요 · 오늘의 문제 N개", 일부만 풀었으면 "아직 안 풀었어요 · N문제 남음"
//   - 모두 풀었으면 "오늘의 문제 완료"
function quizStatus(card) {
  const total = card.question_count
  const left = total - card.answered_count
  if (total === 0) return { text: NO_QUESTION_TEXT, state: 'done' }
  if (left <= 0) return { text: '오늘의 문제 완료', state: 'done' }
  const count = left === total ? `오늘의 문제 ${total}개` : `${left}문제 남음`
  return { text: `아직 안 풀었어요 · ${count}`, state: 'pending' }
}

// 카드 색: 일반 시황(주 카드)은 연두, 관심 업종 카드는 연보라
const CARD_COLOR = { market: 'block-lime', sector: 'block-lilac' }

function NewsCard({ card, onOpen }) {
  const status = quizStatus(card)
  return (
    <button
      type="button"
      className={`panel panel-link news-card block ${CARD_COLOR[card.kind]}`}
      onClick={() => onOpen(card)}
    >
      <span className="news-card-head">
        <span className="eyebrow">{cardTitle(card)}</span>
        <span className="small muted">{shortDate(card.brief_date)}</span>
      </span>
      <strong className="panel-title news-headline">{card.headline}</strong>
      <span className="news-summary">
        {card.summary.map((s, i) => (
          <span key={i} className="small">
            <GlossaryText text={s} nested />
          </span>
        ))}
      </span>
      <span className={`small news-quiz-badge is-${status.state}`}>
        <span className="news-quiz-dot" aria-hidden="true" />
        {status.text}
      </span>
    </button>
  )
}

// 홈 탭 뉴스 카드 묶음 (E01 → E02)
export default function NewsCards({ isLoggedIn }) {
  const { loading, data, error, reload } = useNewsToday(isLoggedIn)
  const [open, setOpen] = useState(null) // 상세 팝업을 연 카드

  if (loading && !data) return <Loading lines={2} label="오늘의 뉴스를 불러오는 중이에요" />
  if (error) return <ErrorState message={`오늘의 뉴스를 불러오지 못했어요. ${error}`} onRetry={reload} />

  // 두 카드의 문제를 모두 풀어야 보상이 지급되므로, 안 푼 문제가 있는 동안만 조건을 안내
  const cards = [data.market, data.sector].filter(Boolean)
  const hasUnsolved = cards.some((card) => quizStatus(card).state === 'pending')

  return (
    <>
      {data.market ? (
        <NewsCard card={data.market} onOpen={setOpen} />
      ) : (
        <Empty title="오늘의 뉴스를 준비 중이에요" />
      )}
      {data.sector && <NewsCard card={data.sector} onOpen={setOpen} />}
      {isLoggedIn && hasUnsolved && (
        <p className="small muted">
          {cards.length > 1 ? '두 카드의 문제를' : '오늘의 문제를'} 모두 풀면 경험치와 코인을 받아요
        </p>
      )}
      {open && <NewsDetailModal card={open} onClose={() => setOpen(null)} />}
    </>
  )
}

/* ---------- POP-13 오늘의 뉴스 상세 ---------- */

// 출처 한 줄: 기사 제목(없으면 주소) 링크 + 매체·날짜
function SourceItem({ source }) {
  let label = source.title
  if (!label) {
    try {
      label = new URL(source.url).hostname
    } catch {
      label = source.url
    }
  }
  const meta = [source.publisher, source.published_at].filter(Boolean).join(' · ')
  return (
    <li className="small">
      <a href={source.url} target="_blank" rel="noopener noreferrer">
        {label}
      </a>
      {meta && <span className="muted"> · {meta}</span>}
    </li>
  )
}

function NewsDetailModal({ card, onClose }) {
  const [state, setState] = useState({ loading: true, data: null, error: null })

  const load = useCallback(() => {
    setState({ loading: true, data: null, error: null })
    api
      .newsDetail(card.brief_id)
      .then((data) => setState({ loading: false, data, error: null }))
      .catch((e) => setState({ loading: false, data: null, error: e.message }))
  }, [card.brief_id])

  useEffect(load, [load])

  const d = state.data
  const total = d?.questions.length ?? 0
  const allDone = total > 0 && d.questions.every((q) => q.result)

  return (
    <Modal title={cardTitle(card)} onClose={onClose} className="news-modal">
      <p className="small muted">{shortDate(card.brief_date)}</p>
      <p className="panel-title">
        <GlossaryText text={card.headline} />
      </p>
      <div className="news-summary">
        {card.summary.map((s, i) => (
          <p key={i} className="small">
            <GlossaryText text={s} />
          </p>
        ))}
      </div>
      {state.loading && <Loading lines={3} />}
      {state.error && <ErrorState message={state.error} onRetry={load} />}
      {d && (
        <>
          <div className="news-body">
            {d.body.split('\n').filter(Boolean).map((para, i) => (
              <p key={i}>
                <GlossaryText text={para} />
              </p>
            ))}
          </div>
          {d.sources.length > 0 && (
            <div className="news-sources">
              <p className="eyebrow">출처</p>
              <ul>
                {d.sources.map((s, i) => (
                  <SourceItem key={s.url ?? i} source={s} />
                ))}
              </ul>
            </div>
          )}
          <div className="news-quiz-action">
            {total > 0 ? (
              <Link to={`/news/${d.brief_id}/quiz`} className="button primary">
                {allDone ? '문제 다시 보기' : `오늘의 문제 풀기 · ${total}문제`}
              </Link>
            ) : (
              <span className="small news-quiz-badge is-done">
                <span className="news-quiz-dot" aria-hidden="true" />
                {NO_QUESTION_TEXT}
              </span>
            )}
          </div>
        </>
      )}
    </Modal>
  )
}
