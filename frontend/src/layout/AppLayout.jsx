// SCR-00 공통 레이아웃
// - 헤더(서비스명, 보유 코인, 프로필 버튼, 계정 설정 톱니바퀴 버튼), 체험 모드 안내 바, 본문, 푸터(데이터 기준 시점, 면책 문구), 플로팅 챗봇 버튼
// - variant="tabs": 하단 탭 바·챗봇 버튼 표시 / variant="flow": 레슨처럼 한 흐름을 끝까지 진행하는 화면, 탭 바·챗봇 버튼 없이 [닫기]
// - 오프라인이면 헤더·탭은 유지하고 본문에 UI-OFFLINE 안내
// - 새 비밀번호 설정(POP-08)이 필요하면 계정 화면으로 이동 (다른 API가 403 PASSWORD_CHANGE_REQUIRED라 다른 화면은 쓸 수 없음)
// - 관심 업종을 고르지 않은 회원은 닫기 없는 POP-12를 화면 위에 표시 (가입·로그인 직후)
//   - 계정 화면에서는 표시하지 않음: 로그인 직후 체험 기록 저장(POP-02)을 먼저 마치고 홈 탭으로 이동한 뒤 표시
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import { IconClose, IconLock, IconProfile, IconSettings } from '../components/icons.jsx'
import { Offline } from '../components/StatusView.jsx'
import useDataStatus from '../hooks/useDataStatus.js'
import useOnline from '../hooks/useOnline.js'
import ChatbotButton from './ChatbotButton.jsx'
import CoinChip from './CoinChip.jsx'
import SectorPickModal from '../news/SectorPickModal.jsx'
import TabBar from './TabBar.jsx'

export const DISCLAIMER = '주식 공부를 돕는 서비스이며 매수·매도나 종목을 권하지 않아요. 최종 판단은 본인에게 있어요.'

export default function AppLayout({ variant = 'tabs' }) {
  const { isLoggedIn, mustChangePassword, sectorRequired, sectorChosen } = useAuth()
  const online = useOnline()
  const dataStatus = useDataStatus()
  const navigate = useNavigate()
  const location = useLocation()

  // 앱 안에서 이동해 왔으면 이전 화면으로, 주소로 바로 들어왔으면 홈 탭으로
  // (react-router가 history.state.idx에 앱 안 이동 횟수를 기록)
  function close() {
    if (window.history.state?.idx > 0) navigate(-1)
    else navigate('/home', { replace: true })
  }

  if (mustChangePassword && location.pathname !== '/account') return <Navigate to="/account" replace />

  return (
    <div className={`shell shell-${variant}`}>
      <header className="header">
        {variant === 'flow' ? (
          <button type="button" className="icon-button" onClick={close} aria-label="닫기">
            <IconClose />
          </button>
        ) : (
          <Link to="/home" className="brand">
            <img src="/icons/mascot_face.webp" alt="" width="32" height="32" />
            <strong>스톡냥이</strong>
          </Link>
        )}
        {/* 오른쪽 묶음: 보유 코인(SCR-00-E08) + 프로필 버튼(SCR-00-E09) + 계정 버튼(SCR-00-E03) */}
        <div className="header-right">
          <CoinChip variant={variant} />
          {/* 프로필: 레슨 같은 흐름 화면에서는 이탈 방지를 위해 숨김. 비로그인이면 잠금 표시 (누르면 로그인 안내) */}
          {variant === 'tabs' && (
            <NavLink
              to="/profile"
              className="icon-button profile-button"
              aria-label={isLoggedIn ? '프로필' : '프로필 (로그인하면 열려요)'}
              title={isLoggedIn ? undefined : '로그인하면 열려요'}
            >
              <IconProfile />
              {!isLoggedIn && (
                <span className="tab-lock">
                  <IconLock />
                </span>
              )}
            </NavLink>
          )}
          {/* state.from: 직전 화면 경로. 버그 제보(POP-09)에 화면 ID로 첨부 */}
          <Link to="/account" state={{ from: location.pathname }} className="icon-button account-button" aria-label="계정 설정">
            <IconSettings />
          </Link>
        </div>
      </header>

      {!isLoggedIn && (
        <div className="trial-bar" role="status">
          <span>체험 모드: 창을 닫으면 기록이 사라져요</span>
          {/* 계정 화면으로 이동하며 POP-01 로그인·가입 모달을 바로 열기 */}
          <Link to="/account?auth=login" className="trial-login">
            로그인하고 저장
          </Link>
        </div>
      )}

      <main className="content">{online ? <Outlet /> : <Offline />}</main>

      <footer className="footer small muted">
        {/* SCR-00-E05 데이터 기준 시점. 수집이 늦어지면 UI-STALE: 기준일 강조 + "갱신 지연" */}
        {dataStatus?.base_date && (
          <p className={dataStatus.stale ? 'data-as-of stale' : 'data-as-of'}>
            <span className="nowrap">데이터 기준: {dataStatus.base_date}</span>
            {dataStatus.stale && <span className="stale-badge">갱신 지연</span>}
          </p>
        )}
        <p>{DISCLAIMER}</p>
      </footer>

      {sectorRequired && location.pathname !== '/account' && <SectorPickModal onDone={sectorChosen} />}

      {/* 레슨 같은 흐름 화면에서는 챗봇 버튼을 숨김 (탭 화면에서만 표시) */}
      {variant === 'tabs' && (
        <>
          <ChatbotButton />
          <TabBar />
        </>
      )}
    </div>
  )
}
