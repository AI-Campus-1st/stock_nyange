// 도전 문항의 선수 용어 칩과 단어 카드 모달 (SCR-04-E06 자료 세트, SCR-04-E04 실데이터 문항 공용)
// - 문항 응답의 prereq: [{ term, category }]. 칩을 누르면 용어 사전(GET /api/glossary)의 단어 카드를 모달로 표시
import Modal from '../components/Modal.jsx'
import { useGlossary } from '../glossary/glossary.js'
import WordCard from '../lesson/WordCard.jsx'

export function PrereqChips({ prereq, onPick }) {
  if (!prereq?.length) return null
  return (
    <div className="prereq">
      <span className="small muted">먼저 알아 둘 단어</span>
      {prereq.map((p) => (
        <button key={`${p.term}-${p.category}`} type="button" className="chip-button" onClick={() => onPick(p)}>
          {p.term}
        </button>
      ))}
    </div>
  )
}

export function TermModal({ term, onClose }) {
  // 용어 사전을 불러오기 전이거나 사전에 없는 용어면 안내만
  const word = useGlossary()?.byTerm.get(term.term)
  return (
    <Modal title="단어 카드" onClose={onClose}>
      {word ? (
        <>
          <WordCard word={word} />
          <p className="small muted">
            분류 · {word.subcategory ? `${word.category} > ${word.subcategory}` : word.category}
          </p>
        </>
      ) : (
        <p className="muted">{term.term} 풀이를 준비 중이에요</p>
      )}
    </Modal>
  )
}
