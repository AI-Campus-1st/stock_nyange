// 도전 목록 API(GET /api/challenge/types)의 챕터 → 목록 행
// - 도전 탭 챕터별 목록(SCR-04-E02)과 학습 탭 수료 후 추천(SCR-01-E03)이 같이 사용
// - 자료 세트는 풀이 화면(SCR-04-E06), 실데이터 유형은 문항이 있을 때만 문항 풀이 화면(E04)으로 이동(to). 문항 준비 중이면 to = null

export function challengeItems(ch) {
  const sets = ch.sets.map((x) => ({
    ...x,
    id: `set-${x.set_id}`,
    to: `/challenge/sets/${x.set_id}`,
    kind: '자료 세트',
    meta: `${x.question_count}문항`,
  }))
  const types = ch.types.map((x) => ({
    ...x,
    to: x.data_status === 'ok' ? `/challenge/types/${x.qtype}` : null,
    id: `type-${x.qtype}`,
    kind: '실데이터',
    title: x.name,
    meta: x.data_status === 'ok' ? `${x.question_count}문항` : '문항 준비 중',
  }))
  return [...sets, ...types]
}

// 수료 후 추천 도전 문제 1개
// - 열린 챕터의 풀 수 있는 행(to가 있는 행)을 장 순서·목록 순서로 보고, 아직 한 문항도 풀지 않은 첫 행
// - 모두 한 번 이상 풀었으면 정답률이 가장 낮은 행 (같으면 앞의 행)
// - 풀 수 있는 행이 없으면 null
export function recommendChallenge(types) {
  const items = types.chapters
    .filter((ch) => ch.open)
    .flatMap((ch) => challengeItems(ch).map((x) => ({ ...x, chapter: ch.chapter_no })))
    .filter((x) => x.to)
  if (items.length === 0) return null
  const fresh = items.find((x) => x.solved === 0)
  if (fresh) return { ...fresh, reason: 'new' }
  const rate = (x) => x.correct_rate ?? 100
  const lowest = items.reduce((low, x) => (rate(x) < rate(low) ? x : low))
  return { ...lowest, reason: 'low' }
}
