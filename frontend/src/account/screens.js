// 주소(경로) → 화면 ID (screen_spec 2절). 버그 제보(POP-09)에 직전 화면 ID를 첨부할 때 사용
const SCREEN_IDS = [
  ['/learn', 'SCR-01'],
  ['/lesson', 'SCR-02'],
  ['/words', 'SCR-03'],
  ['/challenge', 'SCR-04'],
  ['/profile', 'SCR-08'],
  ['/account', 'SCR-09'],
  ['/store', 'SCR-12'],
  ['/community', 'SCR-10'],
]

// 경로의 앞부분으로 비교 (/lesson/12 → SCR-02). 모르는 경로는 null
export function screenIdOf(pathname) {
  const hit = SCREEN_IDS.find(([prefix]) => pathname === prefix || pathname?.startsWith(`${prefix}/`))
  return hit ? hit[1] : null
}
