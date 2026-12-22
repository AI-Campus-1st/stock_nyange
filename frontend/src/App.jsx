// 앱 틀(F-45): 주소별 화면 연결 (react-router-dom)
// - 탭 화면은 AppLayout(하단 탭 포함), 레슨 같은 흐름 화면은 AppLayout variant="flow"(탭 대신 [닫기])
// - "/"나 없는 주소로 들어오면 첫 화면인 홈 탭(/home)으로 이동
import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth.jsx'
import AppLayout from './layout/AppLayout.jsx'
import ChallengeSetPage from './challenge/ChallengeSetPage.jsx'
import { RealDataPage } from './challenge/DataQuestionPages.jsx'
import CommunityPage from './community/CommunityPage.jsx'
import PostPage from './community/PostPage.jsx'
import GraduationPage from './graduation/GraduationPage.jsx'
import { Loading } from './components/StatusView.jsx'
import AccountPage from './pages/AccountPage.jsx'
import HomePage from './pages/HomePage.jsx'
import LessonPage from './pages/LessonPage.jsx'
import NewsQuizPage from './news/NewsQuizPage.jsx'
import { ChallengePage, LearnPage, ProfilePage } from './pages/TabPages.jsx'
import StoreScreen from './store/StoreScreen.jsx'
import WatchlistPage from './watchlist/WatchlistPage.jsx'
import WordsPage from './words/WordsPage.jsx'
import { GraduatedProvider } from './learn/graduated.jsx'
import { LearnPreviewProvider } from './learn/learnPreview.jsx'
import { ToastProvider } from './toast.jsx'
import { WalletProvider } from './wallet.jsx'

// 업종 대장주 비교: 차트 라이브러리(Recharts)가 커서 이 화면에 들어올 때만 내려받음 (React.lazy 지연 로딩)
const PeersPage = lazy(() => import('./peers/PeersPage.jsx'))

// Provider 순서: 보유 코인(WalletProvider)이 로그인 상태(useAuth)를 읽으므로 AuthProvider 안쪽에 둠
// 수료 여부(GraduatedProvider)는 로그인 상태와 학습 상태 미리보기를 읽으므로 LearnPreviewProvider 안쪽에 둠
export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
      <WalletProvider>
      <LearnPreviewProvider>
      <GraduatedProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout variant="tabs" />}>
            <Route index element={<Navigate to="/home" replace />} />
            <Route path="home" element={<HomePage />} />
            <Route path="learn" element={<LearnPage />} />
            <Route path="words" element={<WordsPage />} />
            <Route path="challenge" element={<ChallengePage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="community" element={<CommunityPage />} />
            <Route path="community/posts/:postId" element={<PostPage />} />
            <Route path="account" element={<AccountPage />} />
            <Route path="store" element={<StoreScreen />} />
            <Route path="watchlist" element={<WatchlistPage />} />
            <Route path="graduation" element={<GraduationPage />} />
            <Route path="stocks/:code/peers" element={
                <Suspense fallback={<Loading />}>
                  <PeersPage />
                </Suspense>
              } />
            <Route path="*" element={<Navigate to="/home" replace />} />
          </Route>
          {/* 흐름 화면은 레슨(SCR-02), 도전 문제 풀이(SCR-04-E04·E06), 오늘의 문제 풀이(SCR-13) */}
          <Route element={<AppLayout variant="flow" />}>
            <Route path="lesson/:lessonId" element={<LessonPage />} />
            <Route path="challenge/sets/:setId" element={<ChallengeSetPage />} />
            <Route path="challenge/types/:qtype" element={<RealDataPage />} />
            <Route path="news/:briefId/quiz" element={<NewsQuizPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
      </GraduatedProvider>
      </LearnPreviewProvider>
      </WalletProvider>
      </ToastProvider>
    </AuthProvider>
  )
}
