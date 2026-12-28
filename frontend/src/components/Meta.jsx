// 보조 정보 한 줄: 날짜, 개수처럼 짧은 정보 여러 개를 구분 기호 없이 간격으로만 나눔
// - items: 표시할 조각의 배열. 비어 있는 값(null, false, '')은 건너뜀
// - 조각 안에서는 줄이 바뀌지 않아 날짜가 중간에서 끊기지 않음 (조각 사이에서만 줄바꿈)
export default function Meta({ items, className = 'small muted' }) {
  return (
    <p className={`meta ${className}`}>
      {items.filter(Boolean).map((item, i) => (
        <span key={i}>{item}</span>
      ))}
    </p>
  )
}
