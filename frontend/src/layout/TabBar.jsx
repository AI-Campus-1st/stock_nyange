// SCR-00-E04 하단 탭: [학습] [단어장] [홈] [도전] [커뮤니티]
// - [홈]은 가운데에 배치하고 검은 원으로 다른 탭보다 크게 표시 (main: true → CSS .tab-home)
// - NavLink가 현재 주소와 비교해 현재 탭에 aria-current="page"를 붙임 (CSS로 강조)
// - 비로그인 시 홈·학습 외 탭에 잠금 아이콘과 "로그인하면 열려요" 안내
// - [커뮤니티](심화)는 수료했거나 2주 연속 배지를 받은 회원만 이용. 아니면 잠금 아이콘과 "2주 연속 학습하면 열려요"
// - 커뮤니티 이용 여부는 learn/graduated.jsx의 communityOpen (불러오는 중이면 잠금으로 표시)
import { NavLink } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import { IconChallenge, IconCommunity, IconHome, IconLearn, IconLock, IconWords } from '../components/icons.jsx'
import { useGraduated } from '../learn/graduated.jsx'

// access: 'all'(누구나) / 'login'(로그인) / 'community'(수료 또는 2주 연속 배지)
export const TABS = [
  { to: '/learn', label: '학습', Icon: IconLearn, access: 'all' },
  { to: '/words', label: '단어장', Icon: IconWords, access: 'login' },
  { to: '/home', label: '홈', Icon: IconHome, access: 'all', main: true },
  { to: '/challenge', label: '도전', Icon: IconChallenge, access: 'login' },
  { to: '/community', label: '커뮤니티', Icon: IconCommunity, access: 'community' },
]

// 잠금 안내 문구. 열려 있으면 null
function lockMessage(access, isLoggedIn, communityOpen) {
  if (access === 'all') return null
  if (!isLoggedIn) return '로그인하면 열려요'
  if (access === 'community' && !communityOpen) return '2주 연속 학습하면 열려요'
  return null
}

export default function TabBar() {
  const { isLoggedIn } = useAuth()
  const { communityOpen } = useGraduated()

  return (
    <nav className="tabbar" aria-label="주요 메뉴">
      {TABS.map(({ to, label, Icon, access, main }) => {
        const lock = lockMessage(access, isLoggedIn, communityOpen)
        return (
          <NavLink key={to} to={to} className={main ? 'tab tab-home' : 'tab'} title={lock ?? undefined}>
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
