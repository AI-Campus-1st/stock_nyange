// 수료 여부와 커뮤니티 이용 여부 공유 (React Context)
// - 하단 탭 바의 커뮤니티 잠금, 커뮤니티 화면, 수료 후 화면(관심 종목 관리, 업종 대장주 비교)이 같은 값을 쓰도록 한 곳에 보관
// - 로그인 사용자만 프로필 API(GET /api/me/profile)의 graduated·community_open 조회, 비로그인이면 false
//   - API가 없으면(개발 서버) 계정 화면의 학습 상태 미리보기 값
// - graduated: true / false, 불러오는 중이면 null (잠금 화면이 잠깐 보였다 열리지 않도록 화면에서 로딩 표시)
// - communityOpen: 커뮤니티 이용 가능 (프로필 API의 community_open: 수료 또는 2주 연속 배지). 불러오는 중이면 null
//   - 개발 서버 미리보기에서는 수료 여부와 같은 값
// - 레슨 완료로 수료하거나 2주 연속 배지를 받으면 레슨 화면(LessonPage)이 reload 호출
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import { useLearnPreview } from './learnPreview.jsx'

const GraduatedContext = createContext(null)

export function GraduatedProvider({ children }) {
  const { user, isLoggedIn } = useAuth()
  const { data: preview } = useLearnPreview()
  // dev: API가 없어 미리보기 값을 씀
  const [state, setState] = useState({ graduated: null, communityOpen: null, dev: false })

  const reload = useCallback(() => {
    if (!isLoggedIn) {
      setState({ graduated: false, communityOpen: false, dev: false })
      return
    }
    api
      .profile()
      .then((p) => setState({ graduated: p.graduated, communityOpen: p.community_open, dev: false }))
      .catch((e) => setState({ graduated: false, communityOpen: false, dev: Boolean(e.notImplemented) }))
  }, [isLoggedIn])

  // 로그인 상태나 개발 모드 사용자가 바뀌면 다시 조회
  useEffect(() => {
    setState({ graduated: null, communityOpen: null, dev: false })
    reload()
  }, [reload, user?.nickname])

  const graduated = state.dev ? preview.graduated : state.graduated
  const communityOpen = state.dev ? preview.graduated : state.communityOpen
  const value = useMemo(() => ({ graduated, communityOpen, reload }), [graduated, communityOpen, reload])

  return <GraduatedContext.Provider value={value}>{children}</GraduatedContext.Provider>
}

export function useGraduated() {
  return useContext(GraduatedContext)
}
