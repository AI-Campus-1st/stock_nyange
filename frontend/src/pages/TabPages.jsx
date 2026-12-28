// 학습 탭(SCR-01), 도전 탭(SCR-04), 프로필 화면(SCR-08). 홈 탭(SCR-14)은 HomePage.jsx, 단어장 탭(SCR-03)은 words/WordsPage.jsx
// - 프로필 화면 관심 종목 행을 누르면 POP-10 애널리스트 의견 (analyst/AnalystStockModal.jsx)
// - 배치와 순서는 docs/screen_spec.md 5·7·8·12절 기준
// - 탭 화면의 제목(h1)은 화면에 보이지 않고 화면 낭독기만 읽음 (visually-hidden). 현재 탭은 하단 탭 바에서 강조
// - 학습 탭은 학습 홈 API, 프로필 화면은 프로필·학습 기록·모의 계좌 API(learn/learnHome.js). 도전 탭은 도전 목록 API(GET /api/challenge/types)
//   학습 탭 수료 후 카드의 추천 도전 문제는 도전 목록 API에서 고름 (learn/learnHome.js, challenge/challengeItems.js)
//   계정 화면 개발 모드에서 레슨 전 / 레슨 완료 / 수료 상태를 바꿔 확인 (학습 탭은 학습 홈 API가 없을 때만)
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import AnalystStockModal from '../analyst/AnalystStockModal.jsx'
import { api } from '../api.js'
import { challengeItems } from '../challenge/challengeItems.js'
import { useAuth } from '../auth.jsx'
import { GoalPaws, ProgressBar } from '../components/Progress.jsx'
import { Empty, ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import Meta from '../components/Meta.jsx'
import { IconChart, IconChevron, IconDoc, IconLock } from '../components/icons.jsx'
import { useGlossary } from '../glossary/glossary.js'
import { useOpenChapters } from '../hooks/useOpenChapters.js'
import { won } from '../graduation/RewardPickModal.jsx'
import LearningCalendar from '../learn/LearningCalendar.jsx'
import LeaderboardCard from '../leaderboard/LeaderboardCard.jsx'
import { toLessonLog, useLearnHome, useProfileData } from '../learn/learnHome.js'
import MascotAvatar from '../store/MascotAvatar.jsx'
import SectorPickModal from '../news/SectorPickModal.jsx'
import { trendLine, useWatchSummary } from '../watchlist/watchSummary.js'
import RequireLogin from './RequireLogin.jsx'

// 차트 라이브러리(recharts)는 수료 후 모의 계좌 카드에서만 쓰므로 따로 불러옴 (첫 화면 번들 크기 유지)
const AccountChart = lazy(() => import('../graduation/AccountChart.jsx'))

/* ---------- SCR-01 학습 탭 ---------- */

// SCR-01-E04 주간 목표: 냥이 인사 + "이번 주 학습 목표" + 큰 숫자 N/5일 + 발바닥 도장 5개
function WeeklyGoalCard({ week, lessonDone }) {
  const left = Math.max(0, week.goal - week.done)
  return (
    <article className="panel is-card goal-card learn-goal">
      <div className="goal-greet">
        <img src="/icons/mascot_face.webp" alt="" width="36" height="36" />
        <span className="small">{lessonDone ? '오늘 레슨 끝났다냥' : '오늘도 5단어만 하자냥'}</span>
      </div>
      <div className="goal-top">
        <div>
          <p className="eyebrow">이번 주 학습 목표</p>
          <p className="goal-number">
            {week.done}/{week.goal}일
          </p>
        </div>
        <p className="goal-foot small">
          <span>{week.streak > 0 ? `${week.streak}주 연속 달성 중` : '이번 주부터 시작해요'}</span>
          <span>{left > 0 ? `${left}일 남음` : '이번 주 목표 달성'}</span>
        </p>
      </div>
      <GoalPaws done={week.done} goal={week.goal} />
    </article>
  )
}

// 안내 카드 틀: 색 면 위에 글(왼쪽)과 냥이 상반신(오른쪽 아래)
// - tone: 'block-wine'(와인색 면, 화면의 주 카드) / 'block-tint'(연한 와인색 면)
// - children: 여는 태그와 닫는 태그 사이에 넣은 내용이 그대로 들어오는 자리
function PromoCard({ tone = 'block-wine', className = '', children }) {
  return (
    <article className={`panel promo-card ${tone} ${className}`}>
      {children}
      <img className="promo-cat" src="/mascot/mascot_full.webp" alt="" />
    </article>
  )
}

// 오늘 배울 단어 목록: 단어와 쉬운 풀이 한 줄. 풀이는 용어 사전에서 찾고, 없거나 불러오기 전이면 단어만 표시
function TodayWords({ words }) {
  const index = useGlossary()
  return (
    <ol className="today-words" aria-label="오늘 배울 단어">
      {words.map((w) => (
        <li key={w}>
          <strong>{w}</strong>
          <span className="small">{index?.byTerm.get(w)?.explanation}</span>
        </li>
      ))}
    </ol>
  )
}

// SCR-01-E01 오늘의 레슨: 완료 전에는 큰 제목 + 단어 목록 + 넓은 버튼, 완료 후에는 강조 없는 한 줄
function TodayLessonCard({ lesson, trial }) {
  if (lesson.completed && !trial) {
    return (
      <article className="panel panel-soft lesson-done">
        <span className="check" aria-hidden="true" />
        <strong>오늘의 레슨 완료</strong>
      </article>
    )
  }
  if (trial) {
    return (
      <PromoCard>
        <p className="eyebrow">체험 레슨</p>
        <p className="lesson-card-title">1장 주식 첫 레슨</p>
        <p className="small">1번만 할 수 있어요. 로그인하면 진도와 단어장이 저장돼요</p>
        <Link to="/lesson/today" className="button primary">
          시작하기
        </Link>
      </PromoCard>
    )
  }
  return (
    <article className="lesson-today">
      <div>
        <p className="eyebrow">
          {lesson.chapter}, 레슨 {lesson.no}
        </p>
        <p className="lesson-card-title">오늘 배울 단어 {lesson.words.length}개</p>
      </div>
      <TodayWords words={lesson.words} />
      <p className="small muted">
        카드를 본 뒤 테스트 {lesson.words.length}문제
        {lesson.retryCount > 0 && `, 다시 나오는 단어 ${lesson.retryCount}개`}
      </p>
      <Link to="/lesson/today" className="button primary">
        시작하기
      </Link>
    </article>
  )
}

// SCR-01-E01 체험 완료(비로그인): 체험 레슨은 1번만이므로 시작 대신 로그인 안내
// - record: 마친 체험 기록 (auth.jsx trialRecord: { lesson: 'N장 레슨 N · 제목', correct, total, words })
function TrialDoneCard({ record }) {
  return (
    <PromoCard>
      <p className="eyebrow">체험 완료</p>
      <p className="lesson-card-title">체험을 마쳤어요. 로그인하면 다음 레슨이 열려요</p>
      <p className="small">
        {record.lesson}, 테스트 {record.total}문제 중 {record.correct}문제 맞힘
      </p>
      <Link to="/account?auth=login" className="button primary">
        로그인 / 가입
      </Link>
    </PromoCard>
  )
}

// SCR-01-E02 추가 학습: 오늘의 레슨을 마친 뒤에만 표시 (주 카드)
function ExtraLessonCard({ extra }) {
  return (
    <PromoCard>
      <p className="eyebrow">오늘 추가 학습 {extra.left}/4회 남음</p>
      {extra.left > 0 ? (
        <>
          <p className="lesson-card-title">{extra.nextTitle}</p>
          <Link to="/lesson/extra" className="button primary">
            추가 학습
          </Link>
        </>
      ) : (
        <p className="lesson-card-title">오늘 학습을 모두 마쳤어요. 내일 다시 만나요</p>
      )}
    </PromoCard>
  )
}

// SCR-01-E05 챕터 진도: 그 장 레슨 단어 중 맞힌 단어 수 (단어마다 테스트 1번)
function ChapterProgressCard({ chapter }) {
  return (
    <article className="panel learn-chapter">
      <div className="row-between">
        <strong>{chapter.name}</strong>
        <span className="small">
          맞힌 단어 {chapter.correct} / 전체 {chapter.total}단어
        </span>
      </div>
      <ProgressBar value={chapter.correct} total={chapter.total} label={`${chapter.name} 진도`} />
    </article>
  )
}

// SCR-01-E03 수료 후 카드 (E05 아래, 남은 레슨이 없을 때만)
// - 추천 도전 문제: 아직 풀지 않은 자료 세트·실데이터 유형 중 예상 정답 확률이 목표에 가장 가까운 것, 모두 풀었으면 정답률이 가장 낮은 것
//   - 추천할 문제가 없거나 불러오지 못했으면 도전 탭으로 안내
// - main: 화면의 주 카드인지. 추가 학습 카드(와인색)가 함께 보이면 연한 색으로 표시
function GraduatedCard({ info, main }) {
  const pick = info.challenge
  return (
    <PromoCard tone={main ? 'block-wine' : 'block-tint'} className="learn-graduated">
      <p className="eyebrow">추천 도전 문제</p>
      {pick ? (
        <>
          <p className="lesson-card-title">{pick.title}</p>
          <Meta
            className="small"
            items={[
              `${pick.chapter}장 ${pick.kind}`,
              pick.meta,
              pick.reason === 'new' ? '아직 풀지 않았어요' : `정답률 ${pick.correct_rate}%로 가장 낮아요`,
            ]}
          />
          <Link to={pick.to} className="button primary">
            풀기
          </Link>
        </>
      ) : (
        <>
          <p className="lesson-card-title">배운 단어로 실제 자료 문제 풀기</p>
          <Link to="/challenge" className="button primary">
            도전 탭으로
          </Link>
        </>
      )}
    </PromoCard>
  )
}

// SCR-01-E06 모의 계좌·관심 종목 카드 (수료 후 남은 레슨이 없을 때만, E03 아래)
// - 모의 계좌 버튼: 종목을 받았으면 종목명과 수익률, 아직 안 받았거나 불러오지 못했으면 "모의 계좌"만
// - 두 버튼 모두 프로필 화면(SCR-08)으로 이동
// - 바탕은 흰색, 버튼은 테두리만. 위 추천 카드의 주 버튼과 구분
function GraduatedLinksCard({ info }) {
  const account = info.account?.stock ? info.account : null
  return (
    <article className="panel learn-graduated">
      <p className="eyebrow">내 계좌와 관심 종목</p>
      <div className="actions">
        <Link to="/profile" className="button">
          모의 계좌
          {account && ` ${account.stock} ${account.returnPct > 0 ? '+' : ''}${account.returnPct}%`}
        </Link>
        <Link to="/profile" className="button">
          관심 종목
        </Link>
      </div>
    </article>
  )
}

export function LearnPage() {
  const { isLoggedIn, trialRecord } = useAuth()
  const { data, loading, error, reload } = useLearnHome(isLoggedIn)

  if (loading) return <section className="page"><h1 className="visually-hidden">학습</h1><Loading lines={4} /></section>
  if (error) return <section className="page"><h1 className="visually-hidden">학습</h1><ErrorState message={error} onRetry={reload} /></section>

  // 체험 모드: 오늘의 레슨(체험) 카드만 표시. 기록을 저장하지 않으므로 목표·진도 카드 없음
  // - 체험을 마쳤으면(trialRecord) 첫 방문 카드 대신 체험 완료 카드 (screen_spec SCR-01 상태)
  if (!isLoggedIn) {
    return (
      <section className="page">
        <h1 className="visually-hidden">학습</h1>
        {trialRecord ? <TrialDoneCard record={trialRecord} /> : <TodayLessonCard lesson={data.todayLesson} trial />}
      </section>
    )
  }

  // 순서: E04 주간 목표 → E01 오늘의 레슨 → E02 추가 학습(완료 후에만) → E05 챕터 진도 → (수료 후 남은 레슨이 없을 때만) E03 → E06
  // 레슨은 수료 여부와 관계없이 하나씩 계속 나옴
  // 넓은 화면에서는 왼쪽(레슨·수료 후 카드)과 오른쪽(목표·진도·랭킹) 2열. 좁은 화면의 순서는 CSS order로 맞춤 (.learn-layout)
  return (
    <section className="page page-wide">
      <h1 className="visually-hidden">학습</h1>
      <div className="learn-layout">
        <WeeklyGoalCard week={data.week} lessonDone={Boolean(data.todayLesson?.completed)} />
        <div className="learn-main">
          {data.todayLesson ? (
            <TodayLessonCard lesson={data.todayLesson} />
          ) : (
            <Empty title="지금 나올 레슨이 없어요" hint="틀린 단어와 복습할 단어는 다음에 다시 나와요" />
          )}
          {data.todayLesson?.completed && <ExtraLessonCard extra={data.extra} />}
          {data.graduated && !data.lessonsLeft && (
            <>
              <GraduatedCard info={data.afterGraduation} main={!data.todayLesson?.completed} />
              <GraduatedLinksCard info={data.afterGraduation} />
            </>
          )}
        </div>
        <div className="learn-side">
          {data.chapter && <ChapterProgressCard chapter={data.chapter} />}
          <LeaderboardCard board="learn" className="learn-rank" />
        </div>
      </div>
    </section>
  )
}

/* ---------- SCR-08-E05 배지 ---------- */

// 받은 배지는 받은 날, 받지 못한 배지는 조건 표시 (예시 데이터에는 목록 없음)
// - 처음에는 접힌 상태. 제목 줄 전체가 접기·펼치기 버튼이고, 목록은 펼쳤을 때만 그림
// - 펼치면 묶음(group)별 소제목 + 묶음 안 받은 수 / 전체 수. 묶음 순서는 API 목록에 처음 나온 순서
// - 목록이 없으면(예시 데이터) 버튼 없이 개수만 표시

// [{ group, items }] 형태로 묶음. Map은 넣은 순서를 지키므로 API 목록 순서가 그대로 유지됨
function groupBadges(list) {
  const groups = new Map()
  for (const b of list) {
    const key = b.group ?? '기타'
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(b)
  }
  return [...groups].map(([group, items]) => ({ group, items }))
}

function BadgePanel({ badges }) {
  const [open, setOpen] = useState(false)
  const count = (
    <span className="small">
      받은 배지 {badges.earned}
      {badges.total != null && ` / ${badges.total}`}
    </span>
  )
  if (!badges.list) {
    return (
      <article className="panel">
        <div className="row-between">
          <strong>배지</strong>
          {count}
        </div>
      </article>
    )
  }
  return (
    <article className="panel">
      <button
        type="button"
        className="chapter-toggle"
        aria-expanded={open}
        aria-controls="profile-badge-list"
        onClick={() => setOpen((v) => !v)}
      >
        <strong>배지</strong>
        <span className="chapter-toggle-meta">
          {count}
          <span className={`chevron chapter-chevron${open ? ' is-open' : ''}`} aria-hidden="true">
            <IconChevron />
          </span>
        </span>
      </button>
      {open && (
        <div id="profile-badge-list">
          {groupBadges(badges.list).map(({ group, items }) => (
            <section key={group} className="badge-group" aria-label={`${group} 배지`}>
              <p className="badge-group-title small">
                <strong>{group}</strong>
                <span className="muted">
                  {items.filter((b) => b.earned_on).length} / {items.length}
                </span>
              </p>
              <ul className="badge-grid">
                {items.map((b) => (
                  <li key={b.code} className={b.earned_on ? 'is-earned' : undefined}>
                    {/* 훈장 이미지 (public/badges). 받지 못한 배지는 CSS로 흑백 처리, 파일이 없으면 이미지만 숨김 */}
                    <img
                      className="badge-medal"
                      src={`/badges/badge_${b.code}.webp`}
                      alt=""
                      loading="lazy"
                      onError={(e) => {
                        e.currentTarget.hidden = true
                      }}
                    />
                    <span className="badge-text">
                      <strong className="small">{b.name}</strong>
                      <span className="small muted">{b.earned_on ?? b.condition}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </article>
  )
}

/* ---------- SCR-04 도전 탭 ---------- */

// 순서: E01 안내 → E02 챕터별 목록형 (장 제목을 눌러 접고 펼침, 처음에는 모두 접힘)
// SCR-04-E02 한 장의 상자. 장 제목 줄 전체가 접기·펼치기 버튼이고, 목록은 펼친 장만 그림
function ChallengeChapter({ ch, expanded, onToggle }) {
  const items = challengeItems(ch)
  const bodyId = `challenge-ch-${ch.chapter_no}-body`
  return (
    <section className="panel chapter-card" aria-labelledby={`challenge-ch-${ch.chapter_no}`}>
      <h2 id={`challenge-ch-${ch.chapter_no}`} className="section-title">
        <button type="button" className="chapter-toggle" aria-expanded={expanded} aria-controls={bodyId} onClick={onToggle}>
          <span>
            {ch.chapter_no}장 {ch.title}
          </span>
          <span className="chapter-toggle-meta">
            <span className="small muted">{items.length}개</span>
            <span className={`chevron chapter-chevron${expanded ? ' is-open' : ''}`} aria-hidden="true">
              <IconChevron />
            </span>
          </span>
        </button>
      </h2>
      {expanded && (
        <div id={bodyId}>
          <ul className="list is-cols">
            {items.map((item) => {
              const body = (
                <>
                  {/* 종류 아이콘: 자료 세트는 문서, 실데이터 유형은 차트 */}
                  <span className={item.kind === '자료 세트' ? 'kind-tile' : 'kind-tile is-data'} aria-hidden="true">
                    {item.kind === '자료 세트' ? <IconDoc /> : <IconChart />}
                  </span>
                  <div>
                    <p className="kind-label">{item.kind}</p>
                    <p className="list-title">{item.title}</p>
                    <Meta
                      items={[item.meta, `푼 수 ${item.solved}`, item.correct_rate != null && `정답률 ${item.correct_rate}%`]}
                    />
                  </div>
                  {/* › 는 누를 수 있는 행(자료 세트, 문항이 있는 실데이터 유형)에만 */}
                  {item.to && (
                    <span className="chevron" aria-hidden="true">
                      <IconChevron />
                    </span>
                  )}
                </>
              )
              // 자료 세트는 풀이 화면(SCR-04-E06), 실데이터 유형은 문항 풀이 화면(E04)으로 이동. 문항 준비 중인 유형은 누를 수 없음
              return (
                <li key={item.id}>
                  {item.to ? (
                    <Link to={item.to} className="list-row list-link">
                      {body}
                    </Link>
                  ) : (
                    <div className="list-row">{body}</div>
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </section>
  )
}

function ChallengeBody() {
  const { openChapters, toggleChapter } = useOpenChapters('challenge-open-chapters')
  const [types, setTypes] = useState(null) // GET /api/challenge/types
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let alive = true
    setError(null)
    api
      .challengeTypes()
      .then((d) => alive && setTypes(d))
      .catch((e) => alive && setError(e))
    return () => {
      alive = false
    }
  }, [reload])

  return (
    <>
      <p className="lead">실제 뉴스, 공시, 차트로 배운 단어를 확인해요</p>
      <LeaderboardCard board="challenge" className="is-wide" />
      {error && <ErrorState message={error.message} onRetry={() => setReload((n) => n + 1)} />}
      {!error && !types && <Loading />}
      {types && (
        <div className="chapter-list">
          {types.chapters.map((ch) => (
            <ChallengeChapter
              key={ch.chapter_no}
              ch={ch}
              expanded={openChapters.includes(ch.chapter_no)}
              onToggle={() => toggleChapter(ch.chapter_no)}
            />
          ))}
        </div>
      )}
    </>
  )
}

export function ChallengePage() {
  return (
    <section className="page page-wide">
      <h1 className="visually-hidden">도전</h1>
      <RequireLogin title="도전">
        <ChallengeBody />
      </RequireLogin>
    </section>
  )
}

/* ---------- SCR-08 프로필 화면 ---------- */

const STATUS_LABEL = { done: '완료', current: '진행 중', locked: '잠김' }

// 섹션 순서 (screen_spec 12절). 수료 전: 잠긴 섹션(모의 계좌·관심 종목)은 맨 아래
// 관심 업종(SCR-08-E09)은 수료 전후 모두 냥이 꾸미기 바로 아래
const ORDER_BEFORE = ['store', 'sector', 'status', 'chapters', 'calendar', 'badges', 'log', 'account', 'watchlist']
// 수료 후: 모의 계좌·관심 종목을 냥이 꾸미기 바로 아래로, 나머지는 연하게
const ORDER_AFTER = ['store', 'sector', 'account', 'watchlist', 'status', 'chapters', 'calendar', 'badges', 'log']
const ALWAYS_HIGHLIGHT = ['store', 'sector', 'account', 'watchlist']

// SCR-08-E04 레슨 기록: 첫 쪽(최근 10개)은 학습 기록 API 응답, [더 보기]는 다음 10개를 이어 붙임
// - 한 줄: 학습일, 레슨, 구분, 다시 나온 단어 수(있을 때만), 맞힌 수 / 문제 수
// - hasMore: 더 오래된 기록이 있는지 (예시 데이터에서는 없음)
// - 처음에는 접힌 상태. 제목 줄 전체가 접기·펼치기 버튼이고, 목록은 펼쳤을 때만 그림 (배지 카드와 같은 방식)
//   - 접어도 [더 보기]로 불러온 기록은 유지
function LessonLogPanel({ first, hasMore }) {
  const [open, setOpen] = useState(false)
  const [more, setMore] = useState({ items: [], hasMore, loading: false, error: null })
  const logs = [...first, ...more.items]

  function loadMore() {
    setMore((m) => ({ ...m, loading: true, error: null }))
    api
      .learning({ offset: logs.length, limit: 10 })
      .then((rec) =>
        setMore((m) => ({
          items: [...m.items, ...rec.lessons.map(toLessonLog)],
          hasMore: rec.has_more,
          loading: false,
          error: null,
        })),
      )
      .catch((e) => setMore((m) => ({ ...m, loading: false, error: e.message })))
  }

  return (
    <article className="panel">
      <button
        type="button"
        className="chapter-toggle"
        aria-expanded={open}
        aria-controls="profile-lesson-log"
        onClick={() => setOpen((v) => !v)}
      >
        <strong>레슨 기록</strong>
        <span className={`chevron chapter-chevron${open ? ' is-open' : ''}`} aria-hidden="true">
          <IconChevron />
        </span>
      </button>
      {open && (
        <div id="profile-lesson-log">
          {logs.length === 0 && <p className="small muted">아직 마친 레슨이 없어요</p>}
          <ul className="log">
            {logs.map((l, i) => (
              <li key={i} className="row-between small">
                <Meta className="" items={[l.date, l.lesson, l.kind, l.retry > 0 && `다시 나온 단어 ${l.retry}`]} />
                <span>
                  {l.score} / {l.total ?? 5}
                </span>
              </li>
            ))}
          </ul>
          {more.error && <p className="small">{more.error}</p>}
          {more.hasMore && (
            <button type="button" className="button" onClick={loadMore} disabled={more.loading}>
              {more.loading ? '불러오는 중' : '더 보기'}
            </button>
          )}
        </div>
      )}
    </article>
  )
}

// SCR-08-E06 모의 계좌 (수료 후): 지급 종목, 지급일, 가상 지급 금액, 수량, 평가금액·수익률, 기준일, 종가 추이 차트
// - account null: 아직 지급 종목을 고르지 않음 → SCR-05 수료 화면에서 고르기
function AccountPanel({ account }) {
  if (account === null) {
    return (
      <article className="panel">
        <strong>모의 계좌</strong>
        <p className="small">아직 지급 종목을 고르지 않았어요</p>
        <Link to="/graduation" className="button primary">
          종목 고르기
        </Link>
      </article>
    )
  }
  if (account.error) {
    return (
      <article className="panel">
        <strong>모의 계좌</strong>
        <p className="small">{account.error}</p>
      </article>
    )
  }
  return (
    <article className="panel">
      <div className="row-between">
        <strong>모의 계좌</strong>
        <span className="small">기준일 {account.baseDate}</span>
      </div>
      <Meta
        className="small"
        items={[
          `${account.stock} ${account.shares.toLocaleString('ko-KR', { maximumFractionDigits: 6 })}주`,
          `평가금액 ${won(account.value)}`,
          `${account.returnPct > 0 ? '+' : ''}${account.returnPct}%`,
        ]}
      />
      <Meta items={[`${account.grantedOn} 지급`, `가상 지급 금액 ${won(account.grantAmount)}`]} />
      <Suspense fallback={<Loading lines={2} />}>
        <AccountChart prices={account.prices} stock={account.stock} />
      </Suspense>
      <p className="small muted">과거 데이터 기준이며 미래를 보장하지 않아요</p>
    </article>
  )
}

// SCR-08-E09 관심 업종: 선택한 업종명과 [변경] → POP-12 (닫기 있음)
// - 최근 활동으로 홈 탭에 보여 주는 업종(personal_sector)이 선택한 업종과 다르면 "최근 관심: 업종명" 함께 표시
function SectorCard() {
  const [mine, setMine] = useState({ loading: true, data: null, error: null })
  const [picking, setPicking] = useState(false)

  function load() {
    setMine({ loading: true, data: null, error: null })
    api
      .mySector()
      .then((data) => setMine({ loading: false, data, error: null }))
      .catch((e) => setMine({ loading: false, data: null, error: e.message }))
  }

  useEffect(load, [])

  const d = mine.data
  return (
    <article className="panel">
      <div className="row-between">
        <strong>관심 업종</strong>
        {d && (
          <button type="button" className="small-button" onClick={() => setPicking(true)}>
            변경
          </button>
        )}
      </div>
      {mine.loading && <Loading lines={1} />}
      {mine.error && <ErrorState message={mine.error} onRetry={load} />}
      {d && (
        <p className="small">
          {d.sector_name ?? '아직 고르지 않았어요'}
          {d.personal_sector && d.personal_sector !== d.sector_name && (
            <span className="muted"> (최근 관심: {d.personal_sector})</span>
          )}
        </p>
      )}
      {picking && (
        <SectorPickModal
          current={d.sector_name}
          onClose={() => setPicking(false)}
          onDone={(saved) => {
            setMine({ loading: false, data: saved, error: null })
            setPicking(false)
          }}
        />
      )}
    </article>
  )
}

function ProfileBody() {
  const { data, loading, error, reload } = useProfileData(true)
  if (loading) return <Loading lines={4} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  return <ProfileSections data={data} />
}

function ProfileSections({ data }) {
  const p = data.profile
  const graduated = data.graduated
  const watch = useWatchSummary(graduated)
  const watchStocks = watch.items
  // 냥이 꾸미기 카드의 착용 모습 (SCR-08-E08). 불러오기 전·실패 시에는 아무것도 입지 않은 냥이
  const [equipped, setEquipped] = useState({})
  useEffect(() => {
    api.avatar().then((a) => setEquipped(a.equipped)).catch(() => {})
  }, [])
  // POP-10을 열 관심 종목. null이면 닫힘
  const [openStock, setOpenStock] = useState(null)

  // 섹션 id → 화면 요소. 순서만 바꿔 같은 요소를 다시 사용
  const sections = {
    sector: <SectorCard />,
    store: (
      <Link to="/store" className="panel block-tint panel-link store-card">
        <span className="store-cat" aria-hidden="true">
          <MascotAvatar equipped={equipped} width={92} />
        </span>
        <div>
          <strong className="panel-title">냥이 꾸미기</strong>
          <p className="small">옷과 소품, 배경을 바꿀 수 있어요</p>
        </div>
      </Link>
    ),
    status: (
      <article className="panel">
        <div className="row-between">
          <strong>Lv.{p.level}</strong>
          <span className="small">
            이번 주 {data.week.done}/{data.week.goal}일, {data.week.streak}주 연속
          </span>
        </div>
        {p.xpPct == null ? (
          <p className="small">경험치 {p.xp}</p>
        ) : (
          <ProgressBar value={p.xpPct} total={100} label="다음 레벨까지 경험치" />
        )}
        <p className="small muted">최근 배지: {p.recentBadge ?? '아직 없어요'}</p>
      </article>
    ),
    chapters: (
      <article className="panel">
        <strong>챕터 지도</strong>
        <ol className="chapter-map">
          {p.chapters.map((c) => (
            <li key={c.no} className={`chapter-row is-${c.status}`}>
              <div className="row-between">
                <span className="chapter-name">
                  {c.status === 'locked' && <IconLock />} {c.no}장 {c.name}
                </span>
                <span className="small">
                  {c.status === 'locked' ? '1·2장 레슨을 모두 완료하면 열려요' : `맞힌 단어 ${c.correct} / 전체 ${c.total}단어`}
                </span>
              </div>
              {c.status !== 'locked' && (
                <>
                  <ProgressBar value={c.correct} total={c.total} label={`${c.no}장 진도`} />
                  <p className="small muted">
                    완료 레슨 {c.lessonsDone}개, {STATUS_LABEL[c.status]}
                  </p>
                </>
              )}
            </li>
          ))}
        </ol>
        <div className="panel-foot">
          <Link to="/learn" className="button small-button">
            학습으로
          </Link>
        </div>
      </article>
    ),
    calendar: data.profile.calendar ? (
      <article className="panel">
        <strong>학습 달력</strong>
        <LearningCalendar initial={data.profile.calendar} />
      </article>
    ) : (
      <article className="panel">
        <strong>학습 달력</strong>
        <ol className="week-days" aria-label="이번 주 오늘의 레슨 완료일">
          {data.week.days.map((d) => (
            <li key={d.label} className={d.done ? 'is-done' : undefined}>
              <span className="day-dot" aria-hidden="true" />
              {d.label}
              <span className="visually-hidden">{d.done ? '완료' : '미완료'}</span>
            </li>
          ))}
        </ol>
      </article>
    ),
    badges: <BadgePanel badges={p.badges} />,
    log: <LessonLogPanel first={p.lessonLog} hasMore={p.lessonLogMore} />,
    account: graduated ? (
      <AccountPanel account={p.account} />
    ) : (
      <article className="panel panel-soft">
        <Locked title="모의 계좌" condition="수료 후 열려요" />
      </article>
    ),
    // SCR-08-E07 관심 종목: 종목 행을 누르면 POP-10, [관리]는 SCR-06, [대장주 비교]는 SCR-07(데이터 부족 종목은 비활성)
    // - 목록은 관심 종목 업종 요약 API(watchlist/watchSummary.js). 종목마다 최근 1개월 업종 대비 흐름 한 줄
    //   - API가 없으면(개발 서버) 개발 모드 저장소 목록만 표시 (SCR-06에서 등록·삭제하면 같이 바뀜)
    // - 행 전체 버튼과 [대장주 비교] 버튼을 나란히 둠 (버튼 안에 버튼을 넣을 수 없음)
    watchlist: graduated ? (
      <article className="panel">
        <div className="row-between">
          <strong>관심 종목</strong>
          <span className="small">
            {!watch.loading && `${watchStocks.length} / 30 `}
            <Link to="/watchlist" className="small">
              관리
            </Link>
          </span>
        </div>
        {watch.loading && <Loading lines={2} />}
        {watch.error && <p className="small muted">관심 종목을 불러오지 못했어요. {watch.error}</p>}
        <ul className="watch-list">
          {watchStocks.map((s) => (
            <li key={s.code} className="watch-item">
              <button type="button" className="watch-row" onClick={() => setOpenStock(s)}>
                <strong>{s.name}</strong>
                <span className="small muted">
                  {s.code} {s.sector}
                </span>
                {trendLine(s) && <span className="small">{trendLine(s)}</span>}
              </button>
              {s.data_status === 'insufficient' ? (
                <button type="button" className="small-button" disabled title="데이터가 쌓이면 비교할 수 있어요">
                  대장주 비교
                </button>
              ) : (
                <Link to={`/stocks/${s.code}/peers`} className="button small-button">
                  대장주 비교
                </Link>
              )}
            </li>
          ))}
        </ul>
      </article>
    ) : (
      <article className="panel panel-soft">
        <Locked title="관심 종목" condition="수료 후 열려요" />
      </article>
    ),
  }

  const order = graduated ? ORDER_AFTER : ORDER_BEFORE

  // 넓은 화면에서는 2단으로 나눠 배치. 위에서 아래, 왼쪽 단에서 오른쪽 단 순서 (CSS .sections)
  return (
    <div className="sections">
      {order.map((id) => {
        const dim = graduated && !ALWAYS_HIGHLIGHT.includes(id)
        return (
          <div key={id} className={dim ? 'section is-dim' : 'section'}>
            {sections[id]}
          </div>
        )
      })}
      {openStock && <AnalystStockModal stock={openStock} onClose={() => setOpenStock(null)} />}
    </div>
  )
}

export function ProfilePage() {
  return (
    <section className="page page-wide">
      <h1 className="page-title">프로필</h1>
      <RequireLogin title="프로필">
        <ProfileBody />
      </RequireLogin>
    </section>
  )
}
