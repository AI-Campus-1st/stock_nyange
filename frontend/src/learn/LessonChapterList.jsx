// SCR-01-E07 레슨 목록: 학습 탭 아래 장별 레슨 목록 (로그인, 수료 전후 모두)
// - GET /api/learn/chapters. 장 제목 줄을 눌러 접고 펼침 (처음에는 모두 접힘, 펼친 장은 이 브라우저에 기억)
// - 완료한 레슨만 누를 수 있고 SCR-02 다시 보기(단어 카드만)로 이동. 진행 중·남은 레슨은 상태만 표시
//   (레슨 순서는 오늘의 레슨·추가 학습으로만 진행)
// - 잠긴 장은 레슨 대신 열리는 조건
// - API가 없으면(개발 서버에서 백엔드가 꺼진 경우) 목록을 표시하지 않음
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { ErrorState } from '../components/StatusView.jsx'
import { IconLock } from '../components/icons.jsx'
import { useOpenChapters } from '../hooks/useOpenChapters.js'

const LESSON_STATUS = { done: '완료', in_progress: '진행 중' }

function LessonRow({ lesson }) {
  const body = (
    <>
      <div>
        <p className="list-title">레슨 {lesson.seq}</p>
        <p className="small muted">{lesson.title}</p>
      </div>
      <span className="lesson-row-meta">
        {LESSON_STATUS[lesson.status] && <span className="tag">{LESSON_STATUS[lesson.status]}</span>}
        {lesson.status === 'done' && (
          <span className="chevron" aria-hidden="true">
            ›
          </span>
        )}
      </span>
    </>
  )
  return (
    <li>
      {lesson.status === 'done' ? (
        <Link to={`/lesson/${lesson.lesson_id}?mode=review`} className="list-row list-link" aria-label={`레슨 ${lesson.seq} 다시 보기`}>
          {body}
        </Link>
      ) : (
        <div className="list-row">{body}</div>
      )}
    </li>
  )
}

function LessonChapter({ ch, expanded, onToggle }) {
  const done = ch.lessons.filter((l) => l.status === 'done').length
  const bodyId = `lesson-ch-${ch.chapter_no}-body`
  return (
    <section className="list-section" aria-labelledby={`lesson-ch-${ch.chapter_no}`}>
      <h3 id={`lesson-ch-${ch.chapter_no}`} className="section-title">
        <button type="button" className="chapter-toggle" aria-expanded={expanded} aria-controls={bodyId} onClick={onToggle}>
          <span>
            {ch.chapter_no}장 {ch.title}
          </span>
          <span className="chapter-toggle-meta">
            <span className="small muted">{ch.status === 'locked' ? '잠김' : `완료 ${done} / ${ch.lessons.length}`}</span>
            <span className={`chevron chapter-chevron${expanded ? ' is-open' : ''}`} aria-hidden="true">
              ›
            </span>
          </span>
        </button>
      </h3>
      {expanded && (
        <div id={bodyId}>
          {ch.status === 'locked' ? (
            <p className="panel panel-soft lock-text small">
              <IconLock /> {ch.chapter_no - 1}장 레슨을 모두 완료하면 열려요
            </p>
          ) : (
            <ul className="list">
              {ch.lessons.map((lesson) => (
                <LessonRow key={lesson.lesson_id} lesson={lesson} />
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}

export default function LessonChapterList() {
  const { openChapters, toggleChapter } = useOpenChapters('learn-open-chapters')
  const [chapters, setChapters] = useState(null) // null: 불러오는 중 / [] 이상: 장 목록
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let alive = true // 화면을 떠난 뒤 도착한 응답은 버림
    setError(null)
    api
      .learnChapters()
      .then((d) => alive && setChapters(d))
      .catch((e) => alive && setError(e))
    return () => {
      alive = false
    }
  }, [reload])

  if (error?.notImplemented) return null
  return (
    <section className="lesson-list" aria-labelledby="lesson-list-title">
      <h2 id="lesson-list-title" className="section-title">
        레슨 목록
      </h2>
      <p className="small muted">마친 레슨을 누르면 단어 카드를 다시 볼 수 있어요</p>
      {error && <ErrorState message={error.message} onRetry={() => setReload((n) => n + 1)} />}
      {chapters?.map((ch) => (
        <LessonChapter
          key={ch.chapter_no}
          ch={ch}
          expanded={openChapters.includes(ch.chapter_no)}
          onToggle={() => toggleChapter(ch.chapter_no)}
        />
      ))}
    </section>
  )
}
