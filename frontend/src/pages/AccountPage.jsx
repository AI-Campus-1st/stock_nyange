// SCR-09 계정
// - 비로그인: 체험 모드 안내, [로그인] [가입] → POP-01
// - 로그인: 닉네임, [비밀번호 변경](POP-11) [버그 제보](POP-09) [로그아웃] [회원탈퇴](POP-03)
// - 로그인 성공 후: 임시 비밀번호면 POP-08 → 체험 기록이 있으면 POP-02 → 학습 탭
// - 주소에 ?auth=login 또는 ?auth=signup이 있으면 POP-01을 바로 열기 (체험 안내 바 [로그인하고 저장] 등)
// - 계정 API(F-03) 구현 전에는 API가 없으면 개발 모드로 대체 (api.js withDevFallback)
// - 개발 모드 패널: 임시 사용자 지정, 비로그인 화면 전환, 학습 상태·체험 기록 예시 전환, POP-08 미리보기, 수료 화면(SCR-05) 진입,
//   챗봇 예시 답변 사용 여부, 단어장 빈 상태 보기
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import BugReportModal from '../account/BugReportModal.jsx'
import ChangePasswordModal from '../account/ChangePasswordModal.jsx'
import LoginModal from '../account/LoginModal.jsx'
import NewPasswordModal from '../account/NewPasswordModal.jsx'
import TrialSaveModal from '../account/TrialSaveModal.jsx'
import WithdrawModal from '../account/WithdrawModal.jsx'
import { screenIdOf } from '../account/screens.js'
import { getChatSample, setChatSample } from '../chat/sampleChat.js'
import { getWordsEmpty, setWordsEmpty } from '../words/devWords.js'
import { api, withDevFallback } from '../api.js'
import { useAuth } from '../auth.jsx'
import { useLearnPreview } from '../learn/learnPreview.jsx'
import { STAGES } from '../learn/sampleData.js'
import { useToast } from '../toast.jsx'

export default function AccountPage() {
  const { user, isLoggedIn, trialRecord, changeDevUser, setGuestMode, setTrial, logIn, logOut } = useAuth()
  const { stage, setStage } = useLearnPreview()
  const { showToast } = useToast()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()

  // 지금 열린 모달 하나만 기억: { type: 'login' | 'trial' | 'newPassword' | 'withdraw' | 'password' | 'bug', ... }
  const [modal, setModal] = useState(null)
  const [busy, setBusy] = useState(false)
  const [chatSample, setChatSampleState] = useState(getChatSample)
  const [wordsEmpty, setWordsEmptyState] = useState(getWordsEmpty)

  // 주소에 ?auth=가 있고 비로그인이면 POP-01 열기
  // - 계정 화면에 있는 상태에서 체험 안내 바를 눌러도 열리도록 처음 한 번이 아니라 주소가 바뀔 때마다 확인
  // - 연 뒤에는 ?auth=를 지워 새로고침·뒤로 가기 때 다시 열리지 않게 함
  useEffect(() => {
    const auth = searchParams.get('auth')
    if (auth !== 'login' && auth !== 'signup') return
    if (!isLoggedIn) setModal({ type: 'login', tab: auth })
    setSearchParams({}, { replace: true, state: location.state })
  }, [searchParams, setSearchParams, isLoggedIn, location.state])

  const close = () => setModal(null)

  // 로그인 뒤 남은 단계로 진행: 체험 기록이 있으면 POP-02, 없으면 학습 탭(SCR-01)
  function afterLogin(trial) {
    if (trial) setModal({ type: 'trial', record: trial })
    else navigate('/learn')
  }

  function handleLoggedIn({ nickname, mustChangePassword, password }) {
    // logIn 뒤에는 trialRecord가 비므로 미리 꺼내 둠
    const trial = trialRecord
    logIn(nickname)
    if (mustChangePassword) setModal({ type: 'newPassword', tempPassword: password, trial })
    else afterLogin(trial)
  }

  function handleTrialDone() {
    setTrial(false)
    navigate('/learn')
  }

  async function handleLogout() {
    setBusy(true)
    try {
      await withDevFallback(() => api.logout(), {})
    } catch {
      // 서버 로그아웃이 실패해도 이 기기에서는 체험 모드로 전환
    }
    setBusy(false)
    logOut()
    navigate('/learn')
  }

  function handleWithdrawn() {
    logOut()
    navigate('/learn')
    showToast('탈퇴했어요. 그동안 함께해 주셔서 고마워요')
  }

  function submitDevUser(e) {
    e.preventDefault()
    const name = new FormData(e.currentTarget).get('devUser').trim()
    if (name) changeDevUser(name)
  }

  return (
    <section className="page">
      <h1 className="page-title">계정</h1>

      <article className="panel account-head">
        <img src="/icons/mascot_face.webp" alt="" width="56" height="56" />
        {isLoggedIn ? (
          <p>
            <strong>{user.nickname}</strong> 님으로 이용 중이에요
          </p>
        ) : (
          <p>체험 모드예요. 로그인하면 기록이 저장돼요</p>
        )}
      </article>

      {isLoggedIn ? (
        <div className="account-menu">
          <button type="button" onClick={() => setModal({ type: 'password' })}>
            비밀번호 변경
          </button>
          <button type="button" onClick={() => setModal({ type: 'bug' })}>
            버그 제보
          </button>
          <button type="button" onClick={handleLogout} disabled={busy}>
            로그아웃
          </button>
          <button type="button" className="danger" onClick={() => setModal({ type: 'withdraw' })}>
            회원탈퇴
          </button>
        </div>
      ) : (
        <div className="actions">
          <button type="button" className="primary" onClick={() => setModal({ type: 'login', tab: 'login' })}>
            로그인
          </button>
          <button type="button" onClick={() => setModal({ type: 'login', tab: 'signup' })}>
            가입
          </button>
        </div>
      )}

      <article className="panel devpanel">
        <p className="muted small">개발 모드 (세션 로그인 구현 전 임시)</p>
        <form className="actions" onSubmit={submitDevUser}>
          <input name="devUser" defaultValue={user?.nickname ?? ''} key={user?.nickname} maxLength={20} aria-label="개발 모드 닉네임" />
          <button type="submit">사용자 바꾸기</button>
        </form>
        <label className="toggle">
          <input type="checkbox" checked={!isLoggedIn} onChange={(e) => setGuestMode(e.target.checked)} />
          비로그인(체험 모드) 화면 보기
        </label>
        {!isLoggedIn && (
          <label className="toggle">
            <input type="checkbox" checked={Boolean(trialRecord)} onChange={(e) => setTrial(e.target.checked)} />
            체험 기록 있음 (로그인 후 POP-02 확인용 예시)
          </label>
        )}
        {isLoggedIn && (
          <button
            type="button"
            className="button"
            onClick={() => setModal({ type: 'newPassword', tempPassword: 'temp1234', trial: null })}
          >
            새 비밀번호 설정(POP-08) 미리보기 · 임시 비밀번호 temp1234
          </button>
        )}
        {/* LLM 키가 없는 로컬 백엔드에서 챗봇 확인용. 끄면 실제 오류 화면([다시 시도]) 확인 */}
        <label className="toggle">
          <input
            type="checkbox"
            checked={chatSample}
            onChange={(e) => {
              setChatSample(e.target.checked)
              setChatSampleState(e.target.checked)
            }}
          />
          챗봇 예시 답변 사용 (LLM 연결 실패 시)
        </label>
        {/* 단어장 API 구현 전: 배운 단어가 없을 때의 안내 확인용 */}
        <label className="toggle">
          <input
            type="checkbox"
            checked={wordsEmpty}
            onChange={(e) => {
              setWordsEmpty(e.target.checked)
              setWordsEmptyState(e.target.checked)
            }}
          />
          단어장 빈 상태 보기 (예시 단어 숨김)
        </label>
        {/* 학습 API 연동 전: 학습·도전·프로필 탭의 예시 데이터 상태 전환 */}
        <fieldset className="stage-switch">
          <legend className="small">학습 상태 미리보기 (예시 데이터)</legend>
          <div className="chips">
            {STAGES.map((s) => (
              <button key={s.id} type="button" aria-pressed={stage === s.id} onClick={() => setStage(s.id)}>
                {s.label}
              </button>
            ))}
          </div>
          {/* 프로필 탭 챕터 지도의 레슨 목록 구현 전: 레슨 다시 보기 진입 경로 */}
          <Link to="/lesson/1?mode=review" className="button">
            레슨 다시 보기(SCR-02) 미리보기
          </Link>
          {/* 결과 화면(SCR-02) [수료 확인하기]는 학습 API 연동 후 사용: 수료 화면 진입 경로 */}
          {stage === 'graduated' && (
            <Link to="/graduation" className="button">
              수료 화면(SCR-05) 미리보기
            </Link>
          )}
        </fieldset>
      </article>

      {modal?.type === 'login' && <LoginModal initialTab={modal.tab} onClose={close} onDone={handleLoggedIn} />}
      {modal?.type === 'newPassword' && (
        <NewPasswordModal tempPassword={modal.tempPassword} onDone={() => afterLogin(modal.trial)} />
      )}
      {modal?.type === 'trial' && <TrialSaveModal record={modal.record} onDone={handleTrialDone} />}
      {modal?.type === 'withdraw' && <WithdrawModal onClose={close} onDone={handleWithdrawn} />}
      {modal?.type === 'password' && (
        <ChangePasswordModal
          onClose={close}
          onDone={() => {
            close()
            showToast('비밀번호를 바꿨어요')
          }}
        />
      )}
      {modal?.type === 'bug' && (
        <BugReportModal
          // 직전 화면: 헤더 톱니바퀴 버튼이 넘겨준 경로. 주소로 바로 들어왔으면 계정 화면
          screenId={screenIdOf(location.state?.from) ?? 'SCR-09'}
          onClose={close}
          onDone={() => {
            close()
            showToast('제보를 보냈어요. 고마워요')
          }}
        />
      )}
    </section>
  )
}
