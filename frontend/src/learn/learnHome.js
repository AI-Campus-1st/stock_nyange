// 학습 탭(SCR-01)과 프로필 탭(SCR-08) 데이터
// - 학습 탭: 학습 홈 API(GET /api/learn/today)
// - 프로필 탭: 프로필 API(GET /api/me/profile) + 학습 기록 API(GET /api/me/learning)
// - 응답을 화면이 쓰는 모양(learn/sampleData.js의 sampleData와 같은 키)으로 바꿔 돌려줌
// - API가 없으면(개발 서버) 예시 데이터 사용. 이때만 계정 화면의 학습 상태 미리보기가 적용됨
// - 프로필 탭 모의 계좌는 모의 계좌 API(GET /api/me/mock-account, 수료 사용자만)
// - 학습 탭 수료 후 카드와 이번 주 맞춤 문제 수는 아직 예시 데이터
import { useEffect, useState } from 'react'
import { api } from '../api.js'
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

export function toHomeData(d, sample) {
  const t = d.today_lesson
  const x = d.next_extra
  return {
    graduated: d.graduated,
    week: toWeek(d.week),
    // 모든 레슨을 마쳤으면 null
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
    afterGraduation: sample.afterGraduation,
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

// 수료 사용자는 모의 계좌도 불러옴
// - REWARD_NOT_CLAIMED(아직 종목을 안 받음)는 null, 그 밖의 오류는 모의 계좌 카드에만 표시하고 프로필은 그대로 보여 줌
async function loadProfile() {
  const [p, rec] = await Promise.all([api.profile(), api.learning()])
  const account = p.graduated
    ? await api.mockAccount().catch((e) => (e.code === 'REWARD_NOT_CLAIMED' ? null : { error: e.message }))
    : null
  return [p, rec, account]
}

// 프로필 응답 + 학습 기록 응답 + 모의 계좌 응답 → 프로필 탭 데이터
// - 경험치 막대 비율(xpPct): 현재 레벨 안에서 쌓인 경험치 / 한 레벨에 필요한 경험치 (0~99%)
// - 배지: 받은 수 / 전체 수와 전체 목록(받은 날, 받지 못한 배지는 조건)
export function toProfileData([p, rec, account], sample) {
  return {
    graduated: p.graduated,
    week: toWeek(p.week),
    afterGraduation: sample.afterGraduation,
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
      lessonLogMore: rec.has_more,
      account: toAccount(account),
      watchlist: sample.profile.watchlist,
    },
  }
}

// API 응답을 불러와 화면 데이터로 바꾸는 공통 훅
// - enabled: 로그인 사용자일 때만 불러옴 (체험 모드는 예시 데이터)
// - API가 없으면(notImplemented) 예시 데이터, 그 밖의 오류는 error
// - 반환: { data, loading, error, reload }
function useSampleBacked(enabled, load, toData) {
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
  if (!enabled || state.dev) return { data: sample, loading: false, error: null, reload }
  if (state.error) return { data: null, loading: false, error: state.error, reload }
  if (!state.data) return { data: null, loading: true, error: null, reload }
  return { data: toData(state.data, sample), loading: false, error: null, reload }
}

export function useLearnHome(enabled) {
  return useSampleBacked(enabled, api.learnToday, toHomeData)
}

export function useProfileData(enabled) {
  return useSampleBacked(enabled, loadProfile, toProfileData)
}
