// 학습·도전·프로필 탭 예시 데이터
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
    week: { done: weekDone.length, goal: 5, streak: 2, days: WEEK_DAYS.map((d, i) => ({ label: d, done: weekDone.includes(i) })) },
    todayLesson: {
      chapter: '1장 주식',
      no: 4,
      title: '시가총액과 거래량',
      words: ['시가총액', '거래량', '상장', '호가', '종가'],
      retryCount: 2,
      completed: done,
    },
    extra: { nextTitle: '레슨 5 · 상장과 공모', left: 4 },
    chapter: { name: '1장 주식', correct: done ? 22 : 18, total: 60 },
    afterGraduation: { weeklyQuestions: 5, account: { stock: '삼성전자', returnPct: 4.2 } },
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
      account: { stock: '삼성전자', shares: 0.12, returnPct: 4.2, baseDate: '2026-12-04' },
      // 관심 종목 (F-02): 종목 행을 누르면 POP-10 애널리스트 의견. 코드는 개발 DB에 의견이 수집된 종목 기준
      // (삼성전자는 의견이 없는 상태 확인용)
      watchlist: {
        weeklyQuestions: 5,
        stocks: [
          { code: '047050', name: '포스코인터내셔널', sector: '상사' },
          { code: '278470', name: '에이피알', sector: '화장품' },
          { code: '051900', name: 'LG생활건강', sector: '화장품' },
          { code: '005930', name: '삼성전자', sector: '반도체' },
        ],
      },
    },
    challenge: {
      chapters: [
        {
          no: 1,
          name: '주식',
          open: true,
          items: [
            { id: 'set-1', kind: '자료 세트', title: '삼성전자 액면분할 기사', meta: '4문항', solved: 2, rate: 50 },
            { id: 'type-1', kind: '실데이터', title: '변동폭 비교', meta: '차트 2개 비교', solved: 10, rate: 70 },
          ],
        },
        {
          no: 2,
          name: '금융',
          open: true,
          items: [
            { id: 'set-2', kind: '자료 세트', title: '금융위원회 가계대출 관리 보도자료', meta: '4문항', solved: 0, rate: null },
          ],
        },
        {
          no: 3,
          name: '공시',
          open: graduated,
          items: [
            { id: 'set-3', kind: '자료 세트', title: '유상증자 결정 공시', meta: '5문항', solved: 0, rate: null },
            { id: 'type-3', kind: '실데이터', title: '원인 공시 찾기', meta: '급변일 공시 고르기', solved: 0, rate: null },
          ],
        },
      ],
    },
  }
}

// 개발용 레슨 결과 미리보기의 받은 코인 내역 (단가는 shared/store_items.json 초안: 레슨 10, 단어 정답 2)
export const SAMPLE_LESSON_RESULT = {
  correct: 4,
  total: 5,
  xp: 40,
  coins: [
    { label: '레슨 완료', amount: 10 },
    { label: '단어 정답 4개 × 2', amount: 8 },
  ],
}

// POP-02 체험 기록 저장 확인용 예시 체험 기록 (체험 모드는 1장 첫 레슨 1번만 가능)
// - 레슨(F-34) 연동 시 세션에 보관한 실제 체험 기록으로 교체
export const SAMPLE_TRIAL_RECORD = {
  lesson: '1장 레슨 1 · 주식이란',
  correct: 3,
  total: 5,
  words: ['주식', '주주', '배당', '시가', '증권사'],
}
