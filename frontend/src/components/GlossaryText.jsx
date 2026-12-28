// 문장 안 사전 용어에 용어 풀이 툴팁(CMP-02)을 붙여 표시 (단어 카드, 문항, 챗봇 답변 공통)
// - 용어 사전을 불러오기 전이나 실패하면 툴팁 없이 글자만 표시
// - exclude: 툴팁을 붙이지 않을 단어 (문자열 1개 또는 배열)
// - format: 용어가 아닌 글자 조각에 적용할 함수 (뉴스 제목의 줄바꿈 정리 등)
// - nested: 버튼 안(문항 보기)에 들어가는 경우 (TermTip 참고)
import { findTerms, useGlossary } from '../glossary/glossary.js'
import TermTip from './TermTip.jsx'

export default function GlossaryText({ text, exclude, nested = false, format = (s) => s }) {
  const index = useGlossary()
  return findTerms(text, index, exclude).map((part, i) =>
    part.entry ? (
      <TermTip key={i} term={part.text} nested={nested}>
        {part.entry.explanation}
      </TermTip>
    ) : (
      format(part.text)
    ),
  )
}
