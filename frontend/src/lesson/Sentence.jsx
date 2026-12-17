// 예시 문장 표시 (단어 카드와 단어 문항 공통)
// - underline({start, end})이 있으면 그 부분에 밑줄 (뜻 맞추기 문항, 단어 카드 예시)
// - 문장 안 "(   )"는 빈칸으로 표시 (빈칸 채우기 문항)
// - 출처: 매체·제목·날짜("YYYY-MM-DD 기준"), 링크가 있으면 원문 보기
// - tips: 밑줄·빈칸이 아닌 글자 부분의 사전 용어에 툴팁 (문항). exclude는 툴팁을 붙이지 않을 단어
// - underlineTip: 밑줄 부분에도 툴팁 (문항의 정답 공개 후)
//   - 밑줄 부분은 문항이 묻는 단어라 풀이 중에는 툴팁을 붙이지 않음 (뜻이 보이면 정답이 드러남)
import GlossaryText from '../components/GlossaryText.jsx'

const BLANK = '(   )'

function Body({ sentence, underline, tips, exclude, underlineTip }) {
  // 글자 부분: tips면 툴팁을 붙여 표시, 아니면 그대로
  const plain = (text) => (tips ? <GlossaryText text={text} exclude={exclude} /> : text)
  if (underline && underline.start >= 0 && underline.end > underline.start) {
    // slice(시작, 끝): 문자열의 일부를 잘라 냄. 밑줄 앞 / 밑줄 부분 / 밑줄 뒤로 나눔
    const marked = sentence.slice(underline.start, underline.end)
    return (
      <>
        {plain(sentence.slice(0, underline.start))}
        <u className="term-underline">{underlineTip ? <GlossaryText text={marked} /> : marked}</u>
        {plain(sentence.slice(underline.end))}
      </>
    )
  }
  const parts = sentence.split(BLANK)
  if (parts.length > 1) {
    // split으로 빈칸 기준 조각을 나누고, 조각 사이마다 빈칸 표시를 끼워 넣음
    return parts.map((part, i) => (
      <span key={i}>
        {plain(part)}
        {i < parts.length - 1 && (
          <span className="blank" aria-label="빈칸">
            &nbsp;
          </span>
        )}
      </span>
    ))
  }
  return plain(sentence)
}

export function SourceLine({ source }) {
  if (!source?.publisher && !source?.source_title) return null
  return (
    <p className="small muted source-line">
      {source.publisher}
      {source.source_title && ` · ${source.source_title}`}
      {source.published_at && ` · ${source.published_at} 기준`}
      {source.source_url && (
        <>
          {' '}
          <a href={source.source_url} target="_blank" rel="noreferrer">
            원문 보기
          </a>
        </>
      )}
    </p>
  )
}

export default function Sentence({ sentence, underline, source, tips = false, exclude, underlineTip = false }) {
  return (
    <figure className="sentence">
      <blockquote>
        <Body sentence={sentence} underline={underline} tips={tips} exclude={exclude} underlineTip={underlineTip} />
      </blockquote>
      {source && (
        <figcaption>
          <SourceLine source={source} />
        </figcaption>
      )}
    </figure>
  )
}
