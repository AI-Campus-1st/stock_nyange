// 학습 탭(SCR-01)과 프로필 화면(SCR-08) 데이터
// - 학습 탭: 학습 홈 API(GET /api/learn/today)
// - 프로필 화면: 프로필 API(GET /api/me/profile) + 학습 기록 API(GET /api/me/learning)
// - 응답을 화면이 쓰는 모양(learn/sampleData.js의 sampleData와 같은 키)으로 바꿔 돌려줌
// - API가 없으면(개발 서버) 예시 데이터 사용. 이때만 계정 화면의 학습 상태 미리보기가 적용됨
// - 수료 화면(SCR-05): 프로필 API의 수료 여부·수료일·총 학습일·받은 배지 수
// - 모의 계좌(프로필 화면 카드, 학습 탭 수료 후 카드)는 모의 계좌 API(GET /api/me/mock-account, 수료 사용자만)
// - 학습 탭 수료 후 추천 도전 문제는 도전 목록 API(GET /api/challenge/types)에서 고름 (challenge/challengeItems.js)
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { recommendChallenge } from '../challenge/challengeItems.js'
import { SAMPLE_GRADUATION } from '../graduation/sampleData.js'
import { useLearnPreview } from './learnPreview.jsx'

const WEEK_DAYS = ['월', '화', '수', '목', '금', '토', '일']

const chapterName = (c) => `${c.chapter_no}장 ${c.chapter_title ?? c.title}`
const KIND_LABEL = { today: '오늘의 레슨', extra: '추가 학습' }

const toWeek = (w) => ({
  done: w.done_days,
  goal: w.goal,
  streak: w.streak_weeks,
  days: WEEK_DAYS.map((label, i) => ({ label, done: w.days[i] })),
})

export function toHomeData([d, account, challenge], sample) {
  const t = d.today_lesson
  const x = d.next_extra
  return {
    graduated: d.graduated,
    lessonsLeft: d.lessons_left, // 오늘이나 내일 나올 레슨이 있는지. 있으면 수료 후 카드를 표시하지 않음
    week: toWeek(d.week),
    // 나올 레슨이 없으면 null
    todayLesson: t && {
      chapter: chapterName(t),
      no: t.seq,
      title: t.title,
      words: t.words,
      retryCount: d.retry_count,
      completed: t.completed,
    },
    extra: {
      nextTitle: x ? `${chapterName(x)} · 레슨 ${x.seq} ${x.title}` : '',
      left: d.extra_remaining,
    },
    chapter: d.chapter && {
      name: chapterName(d.chapter),
      correct: d.chapter.correct,
      total: d.chapter.total,
    },
    afterGraduation: {
      challenge,
      account: toAccount(account),
    },
  }
}

// 학습 기록 응답의 레슨 1건 → 레슨 기록 한 줄 (첫 쪽과 [더 보기]에서 같이 사용)
export const toLessonLog = (l) => ({
  date: l.learned_on.slice(5),
  lesson: `${l.chapter_no}장 레슨 ${l.seq}`,
  kind: KIND_LABEL[l.kind],
  score: l.correct,
  total: l.total,
  retry: l.retry_words,
})

// 모의 계좌 응답 → 프로필 카드 데이터
// - null: 아직 지급 종목을 고르지 않음, { error }: 모의 계좌만 불러오지 못함
const toAccount = (a) =>
  a && !a.error
    ? {
        stock: a.stock_name ?? a.stock_code,
        grantedOn: a.granted_on,
        grantAmount: a.grant_amount,
        shares: a.shares,
        returnPct: a.return_rate,
        value: a.value,
        baseDate: a.base_date,
        prices: a.prices,
      }
    : a

// 수료 사용자만 모의 계좌를 불러옴
// - REWARD_NOT_CLAIMED(아직 종목을 안 받음)는 null, 그 밖의 오류는 { error }로 바꿔 카드에만 표시 (화면 전체는 그대로)
const loadAccount = (graduated) =>
  graduated
    ? api.mockAccount().catch((e) => (e.code === 'REWARD_NOT_CLAIMED' ? null : { error: e.message }))
    : Promise.resolve(null)

// 수료 후 추천 도전 문제: 불러오지 못하거나 풀 수 있는 문제가 없으면 null (카드는 도전 탭으로 안내)
const loadRecommendation = (graduated) =>
  graduated ? api.challengeTypes().then(recommendChallenge, () => null) : Promise.resolve(null)

async function loadHome() {
  const d = await api.learnToday()
  const showCards = d.graduated && !d.lessons_left // 수료 후 카드를 표시할 때만 그 내용을 불러옴
  return [d, ...(await Promise.all([loadAccount(showCards), loadRecommendation(showCards)]))]
}

async function loadProfile() {
  const [p, rec] = await Promise.all([api.profile(), api.learning()])
  return [p, rec, await loadAccount(p.graduated)]
}

// 프로필 응답 → 수료 화면(SCR-05-E01) 데이터
const toGraduation = (p) => ({
  graduated: p.graduated,
  completedOn: p.completed_on,
  studyDays: p.study_days,
  badgesEarned: p.badges_earned,
})

// 예시 데이터(개발 서버) → 수료 화면 데이터. 수료 여부는 계정 화면 학습 상태 미리보기를 따름
const sampleGraduation = (sample) => ({
  graduated: sample.graduated,
  ...SAMPLE_GRADUATION,
  badgesEarned: sample.profile.badges.earned,
})

// 프로필 응답 + 학습 기록 응답 + 모의 계좌 응답 → 프로필 화면 데이터
// - 경험치 막대 비율(xpPct): 현재 레벨 안에서 쌓인 경험치 / 한 레벨에 필요한 경험치 (0~99%)
// - 배지: 받은 수 / 전체 수와 전체 목록(받은 날, 받지 못한 배지는 조건)
// - 학습 달력: 학습 기록 응답의 calendar 그대로 (예시 데이터에는 없어 이번 주 7일 표시)
export function toProfileData([p, rec, account], sample) {
  return {
    graduated: p.graduated,
    week: toWeek(p.week),
    profile: {
      level: p.level,
      xp: p.xp,
      xpPct: Math.round((p.level_xp / p.level_xp_total) * 100),
      recentBadge: p.recent_badge?.name ?? null,
      badges: { earned: p.badges_earned, total: p.badges_total, list: rec.badges },
      chapters: p.chapters.map((c) => ({
        no: c.chapter_no,
        name: c.title,
        status: c.status === 'open' ? 'current' : c.status,
        correct: c.correct,
        total: c.total,
        lessonsDone: c.lessons_done,
      })),
      lessonLog: rec.lessons.map(toLessonLog),
      calendar: rec.calendar, // 학습 달력(SCR-08-E03) 이번 달. 다른 달은 LearningCalendar가 다시 조회
      lessonLogMore: rec.has_more,
      account: toAccount(account),
    },
  }
}

// API 응답을 불러와 화면 데이터로 바꾸는 공통 훅
// - enabled: 로그인 사용자일 때만 불러옴 (체험 모드는 예시 데이터)
// - API가 없으면(notImplemented) 예시 데이터, 그 밖의 오류는 error
// - fromSample: 예시 데이터를 화면 데이터 모양으로 바꿈 (기본은 그대로 사용)
// - 반환: { data, loading, error, reload }
function useSampleBacked(enabled, load, toData, fromSample = (s) => s) {
  const { data: sample } = useLearnPreview()
  const [state, setState] = useState({ data: null, dev: false, error: null })
  const [tick, setTick] = useState(0)

  useEffect(() => {
    if (!enabled) return
    let alive = true
    setState({ data: null, dev: false, error: null })
    load()
      .then((d) => alive && setState({ data: d, dev: false, error: null }))
      .catch(
        (e) =>
          alive &&
          setState({
            data: null,
            dev: Boolean(e.notImplemented),
            error: e.notImplemented ? null : e.message,
          }),
      )
    return () => {
      alive = false
    }
  }, [enabled, tick]) // load·toData는 화면마다 고정이라 의존성에서 제외

  const reload = () => setTick((n) => n + 1)
  if (!enabled || state.dev) return { data: fromSample(sample), loading: false, error: null, reload }
  if (state.error) return { data: null, loading: false, error: state.error, reload }
  if (!state.data) return { data: null, loading: true, error: null, reload }
  return { data: toData(state.data, sample), loading: false, error: null, reload }
}

export function useLearnHome(enabled) {
  return useSampleBacked(enabled, loadHome, toHomeData)
}

export function useProfileData(enabled) {
  return useSampleBacked(enabled, loadProfile, toProfileData)
}

export function useGraduation(enabled) {
  return useSampleBacked(enabled, api.profile, toGraduation, sampleGraduation)
}
