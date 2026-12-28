// 학습·도전·프로필 화면 예시 데이터
// - 학습 API(F-34·F-38·F-39, B 담당) 연동 전 화면 배치 확인용. 숫자와 제목은 모두 예시
// - 연동 시 이 파일 대신 /api/learn/today, /api/me/profile 응답으로 교체 (tech_spec 8-3)
// - stage: before(오늘의 레슨 전) / done(오늘의 레슨 완료) / graduated(수료)

export const STAGES = [
  { id: 'before', label: '오늘의 레슨 전' },
  { id: 'done', label: '오늘의 레슨 완료' },
  { id: 'graduated', label: '수료' },
]

// 월~일 7칸 중 오늘의 레슨을 마친 요일 (0 = 월요일)
const WEEK_DAYS = ['월', '화', '수', '목', '금', '토', '일']

export function sampleData(stage) {
  const done = stage !== 'before'
  const graduated = stage === 'graduated'
  const weekDone = graduated ? [0, 1] : done ? [0, 1, 2, 3] : [0, 1, 2]

  return {
    graduated,
    lessonsLeft: !graduated, // 수료 상태는 수료 후 카드를 확인할 수 있게 남은 레슨이 없는 것으로 둠
    week: { done: weekDone.length, goal: 5, streak: 2, days: WEEK_DAYS.map((d, i) => ({ label: d, done: weekDone.includes(i) })) },
    todayLesson: {
      chapter: '1장 주식',
      no: 4,
      title: '시가총액과 거래량',
      words: ['시가총액', '거래량', '상장', '호가', '종가'],
      retryCount: 2,
      completed: done,
    },
    extra: { nextTitle: '레슨 5 · 상장과 공모', left: graduated ? 0 : 4 },
    chapter: { name: '1장 주식', correct: done ? 22 : 18, total: 60 },
    // 수료 후 추천 도전 문제 (개발 서버 예시. 실제 세트 번호가 없어 [풀기]는 도전 탭으로)
    afterGraduation: {
      challenge: { title: 'SK하이닉스 자기주식 취득 공시', kind: '자료 세트', meta: '3문항', chapter: 3, reason: 'new', to: '/challenge' },
      account: { stock: '삼성전자', returnPct: 4.2 },
    },
    profile: {
      level: graduated ? 7 : 3,
      xpPct: 60,
      recentBadge: graduated ? '수료' : '첫 주 목표 달성',
      badges: { earned: graduated ? 6 : 3, total: 12 },
      chapters: graduated
        ? [
            { no: 1, name: '주식', status: 'done', correct: 60, total: 60, lessonsDone: 10 },
            { no: 2, name: '금융', status: 'done', correct: 48, total: 50, lessonsDone: 8 },
            { no: 3, name: '공시', status: 'done', correct: 52, total: 55, lessonsDone: 9 },
          ]
        : [
            { no: 1, name: '주식', status: 'current', correct: done ? 22 : 18, total: 60, lessonsDone: done ? 4 : 3 },
            { no: 2, name: '금융', status: 'locked', correct: 0, total: 50, lessonsDone: 0 },
            { no: 3, name: '공시', status: 'locked', correct: 0, total: 55, lessonsDone: 0 },
          ],
      lessonLog: [
        { date: '12-07', lesson: '1장 레슨 4', kind: '오늘의 레슨', score: 4 },
        { date: '12-04', lesson: '1장 레슨 3', kind: '오늘의 레슨', score: 5 },
        { date: '12-03', lesson: '1장 레슨 2', kind: '추가 학습', score: 3 },
      ].slice(done ? 0 : 1),
      account: {
        stock: '삼성전자',
        grantedOn: '2026-11-27',
        grantAmount: 1000000,
        shares: 0.12,
        returnPct: 4.2,
        value: 1042000,
        baseDate: '2026-12-04',
        prices: [
          { date: '2026-11-27', close: 8333333 },
          { date: '2026-11-28', close: 8400000 },
          { date: '2026-12-01', close: 8550000 },
          { date: '2026-12-02', close: 8480000 },
          { date: '2026-12-03', close: 8610000 },
          { date: '2026-12-04', close: 8683333 },
        ],
      },
    },
  }
}

