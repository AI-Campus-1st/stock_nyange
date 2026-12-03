// SCR-09 계정
// - 비로그인: [로그인] [가입] 자리 (POP-01은 F-03 계정 API 연동 시 연결)
// - 로그인: 닉네임, [로그아웃] [회원탈퇴] [버그 제보] 자리
// - 개발 모드: 세션 로그인 구현 전 임시 사용자 지정과 비로그인 화면 전환
import { useAuth } from '../auth.jsx'

const PENDING = '계정 기능 연동 후 사용할 수 있어요'

export default function AccountPage() {
  const { user, isLoggedIn, changeDevUser, setGuestMode } = useAuth()

  function submitDevUser(e) {
    e.preventDefault()
    const name = new FormData(e.currentTarget).get('devUser').trim()
    if (name) changeDevUser(name)
  }

  return (
    <section className="page">
      <h1 className="page-title">계정</h1>

      {isLoggedIn ? (
        <article className="panel">
          <p>
            <strong>{user.nickname}</strong> 님으로 이용 중이에요
          </p>
          <div className="actions">
            <button type="button" disabled title={PENDING}>
              로그아웃
            </button>
            <button type="button" disabled title={PENDING}>
              회원탈퇴
            </button>
            <button type="button" disabled title={PENDING}>
              버그 제보
            </button>
          </div>
        </article>
      ) : (
        <article className="panel">
          <p>로그인하면 학습 기록이 저장되고 모든 탭을 쓸 수 있어요</p>
          <div className="actions">
            <button type="button" className="primary" disabled title={PENDING}>
              로그인
            </button>
            <button type="button" disabled title={PENDING}>
              가입
            </button>
          </div>
          <p className="muted small">{PENDING}</p>
        </article>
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
      </article>
    </section>
  )
}
