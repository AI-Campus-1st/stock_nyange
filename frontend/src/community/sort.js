// 커뮤니티 글 정렬과 시간 표시 (tech_spec 6-8)
// - 커뮤니티 글 API(F-46) 연동 전 예시 데이터에 서버와 같은 규칙을 적용하기 위한 함수
// - 연동 후에는 서버가 정렬해서 보내므로 sortPosts는 쓰지 않고 relativeTime만 사용

// 1개월 전 날짜 (달력 기준). 1개월 전 같은 날짜가 없으면 그 달의 마지막 날
// - 예: 3월 31일 → 2월 28일(또는 29일), 12월 8일 → 11월 8일
export function oneMonthBefore(date) {
  const y = date.getFullYear()
  const m = date.getMonth() - 1
  // new Date(연, 월 + 1, 0): 그 달의 0일 = 지난달 마지막 날 → 그 달의 날짜 수
  const lastDay = new Date(y, m + 1, 0).getDate()
  return new Date(y, m, Math.min(date.getDate(), lastDay))
}

// 인기순: 최근 1개월(경계일 포함) 안에 작성된 글만, 좋아요 많은 순, 같으면 최신순
// 최신순: 기간 제한 없이 작성 시각 최신순
export function sortPosts(posts, sort, now = new Date()) {
  const byLatest = (a, b) => new Date(b.created_at) - new Date(a.created_at)
  if (sort === 'latest') return [...posts].sort(byLatest)

  const start = oneMonthBefore(new Date(now.getFullYear(), now.getMonth(), now.getDate()))
  return posts
    .filter((p) => new Date(p.created_at) >= start)
    .sort((a, b) => b.like_count - a.like_count || byLatest(a, b))
}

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
