// CMP-01-E06 답변 말풍선: 답변 본문, 단어 사전 보조정보(term_notes), 출처 카드(CMP-01-E07)
// - 근거 없음(no_evidence) 답변이고 onWebSearch가 있으면 [일반 정보 찾아보기] 버튼 (#257)
// - 본문은 서버가 준 answer를 그대로 표시. 줄바꿈(\n)마다 문단을 나눔
// - 용어 풀이 툴팁(CMP-02): 답변 본문 안의 사전 용어. 단어 사전 보조정보(term_notes)로 이미 설명한 단어는 제외
import { Link } from 'react-router-dom'
import GlossaryText from '../components/GlossaryText.jsx'

// 단어 사전 보조정보 한 줄: "영어: Exchange Rate · 분류: 금융·경제 > 환율·국제수지"
// - subcategory가 null이면 상위 분류까지만
// - 같은 단어가 여러 분류로 오면 줄마다 단어를 앞에 붙여 구분 (withTerm)
function noteLine(note, withTerm) {
  const category = note.subcategory ? `${note.category} > ${note.subcategory}` : note.category
  const parts = [`영어: ${note.english}`, `분류: ${category}`]
  if (withTerm) parts.unshift(note.term)
  return parts.join(' · ')
}

export function TermNotes({ notes }) {
  // 응답에 term_notes가 없거나(백엔드 반영 전) 빈 배열이면 영역 자체를 그리지 않음
  if (!notes?.length) return null
  // 단어별 등장 횟수: 2번 이상 나온 단어만 줄 앞에 단어를 붙임
  const count = {}
  for (const n of notes) count[n.term] = (count[n.term] ?? 0) + 1
  return (
    <div className="chat-term-notes muted small">
      {notes.map((n, i) => (
        <p key={i}>{noteLine(n, count[n.term] > 1)}</p>
      ))}
    </div>
  )
}

// 출처 카드: 유형 배지, 문서명, 일자, [레슨 보기](레슨 주소) 또는 [원문](바깥 주소)
// - 용어 사전(/glossary/…)과 문항(/questions/…) 출처는 연결할 화면이 없어 링크를 표시하지 않음
function SourceCard({ source, onNavigate }) {
  const inApp = source.url?.startsWith('/')
  const hasLink = inApp ? source.url.startsWith('/lesson/') : Boolean(source.url)
  return (
    <li className="chat-source">
      <span className={`tag source-${source.source_type}`}>{source.label}</span>
      <span className="chat-source-title">{source.title}</span>
      {source.published_at && <span className="muted small nowrap">{source.published_at}</span>}
      {hasLink &&
        (inApp ? (
          <Link to={source.url} className="small" onClick={onNavigate}>
            레슨 보기
          </Link>
        ) : (
          <a href={source.url} target="_blank" rel="noopener noreferrer" className="small">
            원문
          </a>
        ))}
    </li>
  )
}

export default function ChatAnswer({ turn, onNavigate, onWebSearch }) {
  const explained = turn.term_notes?.map((n) => n.term) // 보조정보로 이미 설명한 단어
  return (
    <div className="chat-bubble chat-bubble-answer">
      {turn.answer.split('\n').map((line, i) => (
        <p key={i}>
          <GlossaryText text={line} exclude={explained} />
        </p>
      ))}
      <TermNotes notes={turn.term_notes} />
      {turn.answer_type === 'no_evidence' && onWebSearch && (
        <button type="button" className="small-button" onClick={onWebSearch}>
          일반 정보 찾아보기
        </button>
      )}
      {turn.sources?.length > 0 && (
        <ul className="chat-sources" aria-label="출처">
          {turn.sources.map((s) => (
            <SourceCard key={s.n} source={s} onNavigate={onNavigate} />
          ))}
        </ul>
      )}
    </div>
  )
}
