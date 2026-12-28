// SCR-14 홈 탭 (첫 화면): 오늘의 뉴스 카드(E01)와 관심 업종 카드(E02). screen_spec 21절
// - 카드 조회와 상세 팝업(POP-13)은 news/NewsCards.jsx가 처리
import { useAuth } from '../auth.jsx'
import NewsCards from '../news/NewsCards.jsx'

export default function HomePage() {
  const { isLoggedIn } = useAuth()
  return (
    <section className="page page-wide">
      <h1 className="visually-hidden">홈</h1>
      <NewsCards isLoggedIn={isLoggedIn} />
    </section>
  )
}
