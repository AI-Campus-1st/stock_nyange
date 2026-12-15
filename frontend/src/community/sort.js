// 커뮤니티 글 시간 표시와 상태 문구 (tech_spec 6-8)
// - 정렬은 서버(GET /api/community/posts)가 처리

// 숨김 사유 (판별 유형)
export const HIDDEN_REASONS = {
  advice: '투자 권유로 판단됐어요',
  spam: '홍보·스팸으로 판단됐어요',
  abuse: '욕설·비방으로 판단됐어요',
  privacy: '개인정보가 담겨 있어요',
}

// 글·댓글 입력란 안내 (입력 전 placeholder로 표시)
export const ADVICE_NOTICE = '과도한 투자 권유는 제재의 대상이 될 수 있어요'

// 작성 시각을 상대 시간으로: 방금 / N분 전 / N시간 전 / N일 전 / 7일 넘으면 날짜(M월 D일)
export function relativeTime(iso, now = new Date()) {
  const date = new Date(iso)
  const minutes = Math.floor((now - date) / 60000)
  if (minutes < 1) return '방금'
  if (minutes < 60) return `${minutes}분 전`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}시간 전`
  const days = Math.floor(hours / 24)
  if (days <= 7) return `${days}일 전`
  return `${date.getMonth() + 1}월 ${date.getDate()}일`
}
