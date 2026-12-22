// 주소(경로) → 화면 ID (screen_spec 2절). 버그 제보(POP-09)에 직전 화면 ID를 첨부할 때 사용
// - 위에서부터 차례로 비교해 처음 맞는 항목을 씀. 더 긴 경로를 앞에 둠 (/community/posts/3 → SCR-11, /community → SCR-10)
// - 주소 가운데 바뀌는 부분(종목 코드 등)은 정규식으로 비교
const SCREEN_IDS = [
  ['/home', 'SCR-14'],
  ['/learn', 'SCR-01'],
  ['/lesson', 'SCR-02'],
  ['/words', 'SCR-03'],
  ['/challenge', 'SCR-04'],
  ['/graduation', 'SCR-05'],
  ['/watchlist', 'SCR-06'],
  [/^\/stocks\/[^/]+\/peers$/, 'SCR-07'],
  ['/profile', 'SCR-08'],
  ['/account', 'SCR-09'],
  ['/community/posts', 'SCR-11'],
  ['/community', 'SCR-10'],
  ['/store', 'SCR-12'],
]

// 문자열은 경로의 앞부분으로 비교 (/lesson/12 → SCR-02), 정규식은 경로 전체로 비교. 모르는 경로는 null
function matches(pattern, pathname) {
  if (pattern instanceof RegExp) return pattern.test(pathname)
  return pathname === pattern || pathname.startsWith(`${pattern}/`)
}

export function screenIdOf(pathname) {
  if (!pathname) return null
  const hit = SCREEN_IDS.find(([pattern]) => matches(pattern, pathname))
  return hit ? hit[1] : null
}
