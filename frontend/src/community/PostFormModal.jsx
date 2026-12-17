// POP-05 글 작성·수정 (F-46, F-47)
// - 제목 50자, 본문 2,000자 (남은 글자 수 표시). 종목은 검색으로 1개 지정(선택)
// - 종목별 게시판에서 열면 그 종목으로 미리 지정 (defaultStock)
// - 등록하면 서버 판별 결과(status)에 따라
//   - 게시(visible·pending): onSaved(글)로 상세 화면 이동은 부른 쪽에서
//   - 숨김(hidden): 모달을 유지하고 사유 표시. 닫아도 숨긴 상태로 [내 글]에 보관
import { useState } from 'react'
import { api } from '../api.js'
import Modal from '../components/Modal.jsx'
import { StockSearch } from '../watchlist/WatchlistPage.jsx'
import { ADVICE_NOTICE, HIDDEN_REASONS } from './sort.js'

const TITLE_MAX = 50
const BODY_MAX = 2000
const NONE = new Set() // 종목 검색 결과에 '등록됨'을 표시하지 않음

export default function PostFormModal({ post = null, defaultStock = null, onClose, onSaved }) {
  const [title, setTitle] = useState(post?.title ?? '')
  const [body, setBody] = useState(post?.body ?? '')
  const [stock, setStock] = useState(post ? post.stock : defaultStock)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [hidden, setHidden] = useState(null) // 숨김 판정된 글

  // StockSearch는 onPick이 true를 돌려주면 검색 칸을 비움
  async function pickStock(picked) {
    setStock(picked)
    return true
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    const data = { title: title.trim(), body: body.trim(), stock_code: stock?.code ?? null }
    try {
      const saved = post ? await api.updatePost(post.post_id, data) : await api.createPost(data)
      if (saved.status === 'hidden') setHidden(saved)
      else onSaved(saved)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (hidden) {
    return (
      <Modal title="게시되지 않았어요" onClose={() => onClose(hidden)}>
        <p className="notice warn">이 글은 게시되지 않았어요: {HIDDEN_REASONS[hidden.hidden_reason]}</p>
        <div className="modal-actions">
          <button type="button" onClick={() => setHidden(null)}>
            수정하기
          </button>
          <button type="button" className="primary" onClick={() => onClose(hidden)}>
            닫기
          </button>
        </div>
      </Modal>
    )
  }

  return (
    <Modal title={post ? '글 수정' : '글쓰기'} onClose={() => onClose(null)}>
      <form className="form" onSubmit={submit}>
        <label className="field">
          <span>제목</span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={TITLE_MAX} required />
          <span className="small muted">{TITLE_MAX - title.length}자 남음</span>
        </label>
        <label className="field">
          <span>본문</span>
          <textarea value={body} onChange={(e) => setBody(e.target.value)} maxLength={BODY_MAX} rows={8} required
                    placeholder={ADVICE_NOTICE} />
          <span className="small muted">{BODY_MAX - body.length}자 남음</span>
        </label>
        <div className="field">
          <span>종목 (선택)</span>
          {stock ? (
            <p>
              <span className="tag">{stock.name}</span>
              <button type="button" className="link" onClick={() => setStock(null)}>
                지우기
              </button>
            </p>
          ) : (
            <StockSearch registered={NONE} full={false} search={api.searchStocks} onPick={pickStock} />
          )}
        </div>
        <p className="small muted">매수·매도 권유, 홍보, 욕설, 개인정보(전화번호·계좌번호 등)가 담긴 글은 게시되지 않아요</p>
        {error && (
          <p className="notice error small" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="primary" disabled={busy || !title.trim() || !body.trim()}>
          {busy ? '냥이가 글을 확인하고 있어요' : post ? '수정 완료' : '등록'}
        </button>
      </form>
    </Modal>
  )
}
