// 학습 상태 미리보기 (개발 모드, 학습 API 연동 전 임시)
// - 계정 화면 개발 모드에서 고른 상태(레슨 전 / 레슨 완료 / 수료)를 탭 화면이 같이 읽도록 Context로 공유
// - 고른 상태는 sessionStorage에 보관해 새로고침 후에도 유지, 창을 닫으면 기본값(레슨 전)
// - 운영 빌드에서는 저장된 값과 관계없이 기본값(레슨 전). 체험 모드 예시 데이터가 바뀌지 않게 함
import { createContext, useContext, useMemo, useState } from 'react'
import { sampleData, STAGES } from './sampleData.js'

const LearnPreviewContext = createContext(null)
const STAGE_KEY = 'stocknyange.devLearnStage'

function readStage() {
  if (!import.meta.env.DEV) return 'before'
  try {
    const saved = sessionStorage.getItem(STAGE_KEY)
    return STAGES.some((s) => s.id === saved) ? saved : 'before'
  } catch {
    return 'before'
  }
}

export function LearnPreviewProvider({ children }) {
  const [stage, setStageState] = useState(readStage())

  const value = useMemo(
    () => ({
      stage,
      data: sampleData(stage),
      setStage(next) {
        try {
          sessionStorage.setItem(STAGE_KEY, next)
        } catch {
          // 저장소를 쓸 수 없는 환경이면 새로고침 시 기본값으로 복귀
        }
        setStageState(next)
      },
    }),
    [stage],
  )

  return <LearnPreviewContext.Provider value={value}>{children}</LearnPreviewContext.Provider>
}

export function useLearnPreview() {
  return useContext(LearnPreviewContext)
}
