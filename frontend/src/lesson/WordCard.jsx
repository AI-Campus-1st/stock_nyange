// SCR-02-E02 단어 카드 1장
// - 단어, 영문·약어, 쉬운 풀이, 실제 자료 예시 문장(단어에 밑줄)과 출처·기준일, 관련 단어
// - 용어 풀이 툴팁(CMP-02): 쉬운 풀이 안의 다른 사전 용어(카드의 단어 자신 제외)와 관련 단어 태그
//   - 용어 사전을 불러오기 전이거나 사전에 없는 말은 툴팁 없이 글자만 표시
import TermTip from '../components/TermTip.jsx'
import { findTerms, useGlossary } from '../glossary/glossary.js'
import Sentence from './Sentence.jsx'

// 문장 안 사전 용어에 툴팁을 붙여 표시
function TermText({ text, index, exclude }) {
  return findTerms(text, index, exclude).map((part, i) =>
    part.entry ? (
      <TermTip key={i} term={part.text}>
        {part.entry.explanation}
      </TermTip>
    ) : (
      <span key={i}>{part.text}</span>
    ),
  )
}

export default function WordCard({ word }) {
  const index = useGlossary()
  return (
    <article className="panel word-card">
      <div className="word-card-head">
        <h2 className="word-term">{word.term}</h2>
        {word.english && <span className="small muted">{word.english}</span>}
      </div>
      <p className="word-explanation">
        <TermText text={word.explanation} index={index} exclude={word.term} />
      </p>
      {word.example && (
        <>
          <p className="eyebrow">실제 자료에서는</p>
          <Sentence sentence={word.example.sentence} underline={word.example.underline} source={word.example} />
        </>
      )}
      {word.related?.length > 0 && (
        <p className="small">
          관련 단어 ·{' '}
          {word.related.map((r) => {
            const entry = index?.byTerm.get(r)
            return (
              <span key={r} className="tag">
                {entry ? <TermTip term={r}>{entry.explanation}</TermTip> : r}
              </span>
            )
          })}
        </p>
      )}
    </article>
  )
}
