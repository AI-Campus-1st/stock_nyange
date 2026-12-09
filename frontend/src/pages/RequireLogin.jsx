// 로그인 사용자 전용 화면 보호
// - 비로그인이면 화면 대신 UI-LOCKED 안내와 [로그인하기] 표시 (계정 화면에서 POP-01을 바로 열기)
import { Link } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import { Locked } from '../components/StatusView.jsx'

export default function RequireLogin({ title, children }) {
  const { isLoggedIn } = useAuth()
  if (isLoggedIn) return children

  return (
    <Locked
      title={title}
      condition="로그인하면 열려요"
      action={
        <Link to="/account?auth=login" className="button primary">
          로그인하기
        </Link>
      }
    />
  )
}
