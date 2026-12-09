// SCR-00-E04 하단 탭: [학습] [단어장] [도전] [프로필] [커뮤니티]
// - NavLink가 현재 주소와 비교해 현재 탭에 aria-current="page"를 붙임 (CSS로 강조)
// - 비로그인 시 학습 외 탭에 잠금 아이콘과 "로그인하면 열려요" 안내
// - [커뮤니티](심화)는 수료 사용자만 이용. 로그인했어도 수료 전이면 잠금 아이콘과 "수료 후 열려요"
// - 학습 API 연동 전에는 수료 여부를 학습 상태 미리보기(예시 데이터)에서 읽음
import { NavLink } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import { IconChallenge, IconCommunity, IconLearn, IconLock, IconProfile, IconWords } from '../components/icons.jsx'
import { useLearnPreview } from '../learn/learnPreview.jsx'

// access: 'all'(누구나) / 'login'(로그인) / 'graduated'(수료)
export const TABS = [
  { to: '/learn', label: '학습', Icon: IconLearn, access: 'all' },
  { to: '/words', label: '단어장', Icon: IconWords, access: 'login' },
  { to: '/challenge', label: '도전', Icon: IconChallenge, access: 'login' },
  { to: '/profile', label: '프로필', Icon: IconProfile, access: 'login' },
  { to: '/community', label: '커뮤니티', Icon: IconCommunity, access: 'graduated' },
]

// 잠금 안내 문구. 열려 있으면 null
function lockMessage(access, isLoggedIn, graduated) {
  if (access === 'all') return null
  if (!isLoggedIn) return '로그인하면 열려요'
  if (access === 'graduated' && !graduated) return '수료 후 열려요'
  return null
}

export default function TabBar() {
  const { isLoggedIn } = useAuth()
  const { data } = useLearnPreview()

  return (
    <nav className="tabbar" aria-label="주요 메뉴">
      {TABS.map(({ to, label, Icon, access }) => {
        const lock = lockMessage(access, isLoggedIn, data.graduated)
        return (
          <NavLink key={to} to={to} className="tab" title={lock ?? undefined}>
            <span className="tab-icon">
              <Icon />
              {lock && (
                <span className="tab-lock">
                  <IconLock />
                </span>
              )}
            </span>
            <span>{label}</span>
            {lock && <span className="visually-hidden">({lock})</span>}
          </NavLink>
        )
      })}
    </nav>
  )
}
