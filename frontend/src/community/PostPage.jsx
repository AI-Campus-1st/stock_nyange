// SCR-11 커뮤니티 글 상세 (F-46, F-47, F-48)
// - 제목, 종목 태그(누르면 그 종목 게시판), 닉네임, 작성·수정 시각, 본문(텍스트만, 용어 툴팁)
// - 본인 글: 상태 표시(확인 중·숨김 사유), [수정] → POP-05, [삭제] → 확인 후 삭제하고 목록으로
// - 좋아요: 누르면 켜고 다시 누르면 취소 (서버가 돌려준 좋아요 수로 표시)
// - 댓글: 목록, 본인 댓글 [수정] [삭제], 500자 입력
// - 신고(E05, POP-06): 다른 사람의 글·댓글에 [신고]. 이미 신고했으면 "신고했어요" 비활성
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api.js'
import Meta from '../components/Meta.jsx'
import GlossaryText from '../components/GlossaryText.jsx'
import Modal from '../components/Modal.jsx'
import { Empty, ErrorState, Loading } from '../components/StatusView.jsx'
import RequireLogin from '../pages/RequireLogin.jsx'
import { useToast } from '../toast.jsx'
import Author from './Author.jsx'
import { RequireCommunity, StatusTag } from './CommunityPage.jsx'
import PostFormModal from './PostFormModal.jsx'
import ReportModal from './ReportModal.jsx'
import { ADVICE_NOTICE, relativeTime } from './sort.js'

const COMMENT_MAX = 500

// 댓글 수(comment_count)에 포함되는 댓글이면 1, 숨김이면 0
function shown(comment) {
  return comment.status === 'hidden' ? 0 : 1
}

function edited(item) {
  return new Date(item.updated_at) - new Date(item.created_at) > 1000
}

// 다른 사람의 글·댓글에 보이는 [신고] 버튼
function ReportButton({ reported, onClick, className = 'link' }) {
  return (
    <button type="button" className={className} onClick={onClick} disabled={reported}>
      {reported ? '신고했어요' : '신고'}
    </button>
  )
}

function Comment({ comment, onChange, onRemove, onReport }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(comment.body)
  const [error, setError] = useState(null)

  async function save() {
    setError(null)
    try {
      onChange(await api.updateComment(comment.comment_id, text.trim()))
      setEditing(false)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <li className="comment">
      <Meta
        className="author-line small muted"
        items={[
          <Author item={comment} />,
          relativeTime(comment.created_at),
          edited(comment) && '수정됨',
          <StatusTag item={comment} />,
        ]}
      />
      {editing ? (
        <>
          <textarea aria-label="댓글 수정" value={text} onChange={(e) => setText(e.target.value)} maxLength={COMMENT_MAX} rows={3} />
          {error && <p className="notice error small">{error}</p>}
          <div className="modal-actions">
            <button type="button" onClick={() => setEditing(false)}>
              취소
            </button>
            <button type="button" className="primary" onClick={save} disabled={!text.trim()}>
              수정 완료
            </button>
          </div>
        </>
      ) : (
        <p className="comment-body">{comment.body}</p>
      )}
      {comment.mine && !editing && (
        <p>
          <button type="button" className="link small" onClick={() => setEditing(true)}>
            수정
          </button>
          <button type="button" className="link small" onClick={() => onRemove(comment)}>
            삭제
          </button>
        </p>
      )}
      {!comment.mine && (
        <p>
          <ReportButton className="link small" reported={comment.reported} onClick={() => onReport(comment)} />
        </p>
      )}
    </li>
  )
}

function CommentForm({ postId, onAdded }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function send(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onAdded(await api.addComment(postId, text.trim()))
      setText('')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="form" onSubmit={send}>
      <textarea
        aria-label="댓글"
        placeholder={`댓글을 입력해 주세요. ${ADVICE_NOTICE}`}
        value={text}
        onChange={(e) => setText(e.target.value)}
        maxLength={COMMENT_MAX}
        rows={3}
      />
      <div className="row-between">
        <span className="small muted">
          {text.length}/{COMMENT_MAX}
        </span>
        <button type="submit" className="primary" disabled={busy || !text.trim()}>
          등록
        </button>
      </div>
      {error && (
        <p className="notice error small" role="alert">
          {error}
        </p>
      )}
    </form>
  )
}

function PostBody({ postId }) {
  const [state, setState] = useState({ loading: true, post: null, error: null })
  const [editing, setEditing] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [reporting, setReporting] = useState(null) // 신고 대상: { post_id } 또는 { comment_id }
  const [message, setMessage] = useState(null)
  const navigate = useNavigate()
  const { showToast } = useToast()

  function load() {
    setState({ loading: true, post: null, error: null })
    api
      .communityPost(postId)
      .then((post) => setState({ loading: false, post, error: null }))
      .catch((e) => setState({ loading: false, post: null, error: e }))
  }

  // 글 ID가 바뀔 때마다 다시 불러옴
  useEffect(load, [postId])

  if (state.loading) return <Loading />
  if (state.error?.code === 'POST_NOT_FOUND') {
    return (
      <Empty
        title="글을 찾을 수 없어요"
        action={
          <Link to="/community" className="button">
            목록으로
          </Link>
        }
      />
    )
  }
  if (state.error) return <ErrorState message={state.error.message} onRetry={load} />

  const post = state.post
  const setPost = (next) => setState((s) => ({ ...s, post: { ...s.post, ...next } }))

  async function like() {
    setMessage(null)
    try {
      setPost(await api.toggleLike(post.post_id))
    } catch (e) {
      setMessage(e.message)
    }
  }

  async function remove() {
    try {
      await api.deletePost(post.post_id)
      showToast('글을 삭제했어요')
      navigate('/community', { replace: true })
    } catch (e) {
      setConfirmDelete(false)
      setMessage(e.message)
    }
  }

  async function removeComment(comment) {
    setMessage(null)
    try {
      await api.deleteComment(comment.comment_id)
      setPost({
        comments: post.comments.filter((c) => c.comment_id !== comment.comment_id),
        comment_count: post.comment_count - shown(comment),
      })
    } catch (e) {
      setMessage(e.message)
    }
  }

  const stockLink = post.stock &&
    `/community?${new URLSearchParams({ board: 'stock', stock: post.stock.code, name: post.stock.name })}`

  return (
    <>
      <article className="panel post-panel">
        <p className="post-title">
          {post.stock && (
            <Link to={stockLink} className="tag">
              {post.stock.name}
            </Link>
          )}
          {post.title} <StatusTag item={post} />
        </p>
        <Meta
          className="author-line small muted"
          items={[<Author item={post} />, relativeTime(post.created_at), edited(post) && `${relativeTime(post.updated_at)} 수정`]}
        />
        <p className="post-full">
          <GlossaryText text={post.body} />
        </p>
        <div className="row-between">
          <button type="button" className="like-button" aria-pressed={post.liked} onClick={like}>
            좋아요 {post.like_count}
          </button>
          {post.mine && (
            <span>
              <button type="button" className="link" onClick={() => setEditing(true)}>
                수정
              </button>
              <button type="button" className="link" onClick={() => setConfirmDelete(true)}>
                삭제
              </button>
            </span>
          )}
          {!post.mine && <ReportButton reported={post.reported} onClick={() => setReporting({ post_id: post.post_id })} />}
        </div>
      </article>
      {message && (
        <p className="notice error small" role="alert">
          {message}
        </p>
      )}

      <section aria-labelledby="comments-title">
        <h2 id="comments-title" className="section-title">
          댓글 {post.comment_count}
        </h2>
        <ul className="comment-list">
          {post.comments.map((c) => (
            <Comment
              key={c.comment_id}
              comment={c}
              onChange={(next) =>
                setPost({
                  comments: post.comments.map((x) => (x.comment_id === next.comment_id ? next : x)),
                  // 수정 후 다시 판별: 게시 중 <-> 숨김이 바뀐 만큼 댓글 수 조정
                  comment_count: post.comment_count + shown(next) - shown(c),
                })
              }
              onRemove={removeComment}
              onReport={(comment) => setReporting({ comment_id: comment.comment_id })}
            />
          ))}
        </ul>
        <CommentForm
          postId={post.post_id}
          onAdded={(c) => setPost({ comments: [...post.comments, c], comment_count: post.comment_count + shown(c) })}
        />
      </section>

      {editing && (
        <PostFormModal
          post={post}
          onClose={(hidden) => {
            setEditing(false)
            if (hidden) load()
          }}
          onSaved={(saved) => {
            setEditing(false)
            setState((s) => ({ ...s, post: saved }))
          }}
        />
      )}
      {reporting && (
        <ReportModal
          target={reporting}
          onClose={() => setReporting(null)}
          onReported={() => {
            setPost(
              reporting.post_id
                ? { reported: true }
                : { comments: post.comments.map((c) => (c.comment_id === reporting.comment_id ? { ...c, reported: true } : c)) },
            )
            setReporting(null)
          }}
        />
      )}
      {confirmDelete && (
        <Modal title="글을 삭제할까요?" onClose={() => setConfirmDelete(false)}>
          <p>댓글과 좋아요도 함께 지워지고 되돌릴 수 없어요</p>
          <div className="modal-actions">
            <button type="button" onClick={() => setConfirmDelete(false)}>
              취소
            </button>
            <button type="button" className="primary" onClick={remove}>
              삭제
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}

export default function PostPage() {
  const { postId } = useParams()
  return (
    <section className="page">
      <p>
        <Link to="/community" className="back-link">
          커뮤니티로 돌아가기
        </Link>
      </p>
      <RequireLogin title="커뮤니티">
        <RequireCommunity>
          <PostBody postId={postId} />
        </RequireCommunity>
      </RequireLogin>
    </section>
  )
}
