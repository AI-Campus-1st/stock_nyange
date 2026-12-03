// 챕터 진도 표시 (1장 주식, 2장 금융, 3장 공시)
// - 챕터마다 상태: done(완료) / current(진행 중) / locked(잠김)
// - 진도 API(F-34·F-38, B 담당) 연동 전에는 신규 사용자 기본값(1장 진행 중, 2·3장 잠김) 사용
// - 챕터별 레슨 수가 미정(screen_spec 17절)이라 레슨 개수는 표시하지 않음
import { IconLock } from './icons.jsx'

export const CHAPTERS = [
  { no: 1, name: '주식' },
  { no: 2, name: '금융' },
  { no: 3, name: '공시' },
]

export const DEFAULT_PROGRESS = { 1: 'current', 2: 'locked', 3: 'locked' }

const STATUS_LABEL = { done: '완료', current: '진행 중', locked: '잠김' }

export default function ChapterProgress({ progress = DEFAULT_PROGRESS }) {
  const current = CHAPTERS.find((c) => progress[c.no] === 'current')

  return (
    <div className="chapter-progress">
      {current && (
        <p className="chapter-current">
          {current.no}장 {current.name} 학습 중
        </p>
      )}
      <ol className="chapter-steps" aria-label="챕터 진도">
        {CHAPTERS.map((c) => {
          const status = progress[c.no] ?? 'locked'
          return (
            <li key={c.no} className={`chapter-step is-${status}`}>
              <span className="chapter-bar" aria-hidden="true" />
              <span className="chapter-label">
                {status === 'locked' && <IconLock />}
                {c.no}장 {c.name}
              </span>
              <span className="visually-hidden">{STATUS_LABEL[status]}</span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
