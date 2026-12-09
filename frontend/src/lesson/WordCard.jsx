// SCR-02-E02 단어 카드 1장
// - 단어, 영문·약어, 쉬운 풀이, 실제 자료 예시 문장(단어에 밑줄)과 출처·기준일, 관련 단어
// - 용어 풀이 툴팁(CMP-02)은 용어 사전 API(GET /api/glossary) 구현 후 연결
import Sentence from './Sentence.jsx'

export default function WordCard({ word }) {
  return (
    <article className="panel word-card">
      <div className="word-card-head">
        <h2 className="word-term">{word.term}</h2>
        {word.english && <span className="small muted">{word.english}</span>}
      </div>
      <p className="word-explanation">{word.explanation}</p>
      {word.example && (
        <>
          <p className="eyebrow">실제 자료에서는</p>
          <Sentence sentence={word.example.sentence} underline={word.example.underline} source={word.example} />
        </>
      )}
      {word.related?.length > 0 && (
        <p className="small">
          관련 단어 ·{' '}
          {word.related.map((r) => (
            <span key={r} className="tag">
              {r}
            </span>
          ))}
        </p>
      )}
    </article>
  )
}
