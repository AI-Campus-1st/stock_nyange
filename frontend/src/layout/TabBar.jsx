// SCR-00-E04 하단 탭: [학습] [단어장] [도전] [프로필]
// - NavLink가 현재 주소와 비교해 현재 탭에 aria-current="page"를 붙임 (CSS로 강조)
// - 비로그인 시 학습 외 탭에 잠금 아이콘과 "로그인하면 열려요" 안내
import { NavLink } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import { IconChallenge, IconLearn, IconLock, IconProfile, IconWords } from '../components/icons.jsx'

export const TABS = [
  { to: '/learn', label: '학습', Icon: IconLearn, guest: true },
  { to: '/words', label: '단어장', Icon: IconWords, guest: false },
  { to: '/challenge', label: '도전', Icon: IconChallenge, guest: false },
  { to: '/profile', label: '프로필', Icon: IconProfile, guest: false },
]

export default function TabBar() {
  const { isLoggedIn } = useAuth()

  return (
    <nav className="tabbar" aria-label="주요 메뉴">
      {TABS.map(({ to, label, Icon, guest }) => {
        const locked = !guest && !isLoggedIn
        return (
          <NavLink key={to} to={to} className="tab" title={locked ? '로그인하면 열려요' : undefined}>
            <span className="tab-icon">
              <Icon />
              {locked && (
                <span className="tab-lock">
                  <IconLock />
                </span>
              )}
            </span>
            <span>{label}</span>
            {locked && <span className="visually-hidden">(로그인하면 열려요)</span>}
          </NavLink>
        )
      })}
    </nav>
  )
}
