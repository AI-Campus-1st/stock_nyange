// SCR-02-E02 단어 카드 1장
// - 단어, 영문·약어, 쉬운 풀이, 실제 자료 예시 문장(단어에 밑줄)과 출처·기준일, 관련 단어
// - 용어 풀이 툴팁(CMP-02): 쉬운 풀이 안의 다른 사전 용어(카드의 단어 자신 제외)와 관련 단어 태그
//   - 용어 사전을 불러오기 전이거나 사전에 없는 말은 툴팁 없이 글자만 표시
import GlossaryText from '../components/GlossaryText.jsx'
import TermTip from '../components/TermTip.jsx'
import { useGlossary } from '../glossary/glossary.js'
import Sentence from './Sentence.jsx'

// - hideTerm: 단어가 이미 창 제목에 있는 화면(단어 상세)에서는 단어 타일 없이 영문만 표시
export default function WordCard({ word, hideTerm = false }) {
  const index = useGlossary()
  return (
    <article className="panel is-card word-card">
      {hideTerm ? (
        word.english && <p className="small muted">{word.english}</p>
      ) : (
        <div className="word-card-head">
          <h2 className="word-term">{word.term}</h2>
          {word.english && <span className="small muted">{word.english}</span>}
        </div>
      )}
      <p className="word-explanation">
        <GlossaryText text={word.explanation} exclude={word.term} />
      </p>
      {word.example && (
        <>
          <p className="eyebrow">실제 자료에서는</p>
          <Sentence sentence={word.example.sentence} underline={word.example.underline} source={word.example} />
        </>
      )}
      {word.related?.length > 0 && (
        <p className="small">
          관련 단어:{' '}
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
