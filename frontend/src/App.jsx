// 앱 틀(F-45): 주소별 화면 연결 (react-router-dom)
// - 탭 화면은 AppLayout(하단 탭 포함), 레슨 같은 흐름 화면은 AppLayout variant="flow"(탭 대신 [닫기])
// - "/"로 들어오면 첫 화면인 학습 탭으로 이동
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth.jsx'
import AppLayout from './layout/AppLayout.jsx'
import ChallengeSetPage from './challenge/ChallengeSetPage.jsx'
import CommunityPage from './community/CommunityPage.jsx'
import GraduationPage from './graduation/GraduationPage.jsx'
import AccountPage from './pages/AccountPage.jsx'
import LessonPage from './pages/LessonPage.jsx'
import { ChallengePage, LearnPage, NotFoundPage, ProfilePage } from './pages/TabPages.jsx'
import StoreScreen from './store/StoreScreen.jsx'
import WatchlistPage from './watchlist/WatchlistPage.jsx'
import WordsPage from './words/WordsPage.jsx'
import { LearnPreviewProvider } from './learn/learnPreview.jsx'
import { ToastProvider } from './toast.jsx'
import { WalletProvider } from './wallet.jsx'

// Provider 순서: 보유 코인(WalletProvider)이 로그인 상태(useAuth)를 읽으므로 AuthProvider 안쪽에 둠
export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
      <WalletProvider>
      <LearnPreviewProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout variant="tabs" />}>
            <Route index element={<Navigate to="/learn" replace />} />
            <Route path="learn" element={<LearnPage />} />
            <Route path="words" element={<WordsPage />} />
            <Route path="challenge" element={<ChallengePage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="community" element={<CommunityPage />} />
            <Route path="account" element={<AccountPage />} />
            <Route path="store" element={<StoreScreen />} />
            <Route path="watchlist" element={<WatchlistPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
          <Route element={<AppLayout variant="flow" />}>
            <Route path="lesson/:lessonId" element={<LessonPage />} />
            <Route path="graduation" element={<GraduationPage />} />
            <Route path="challenge/sets/:setId" element={<ChallengeSetPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
      </LearnPreviewProvider>
      </WalletProvider>
      </ToastProvider>
    </AuthProvider>
  )
}
