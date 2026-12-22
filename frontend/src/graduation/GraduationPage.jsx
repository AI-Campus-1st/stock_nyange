// SCR-05 수료 (F-39, screen_spec 9절)
// - 1~3장 레슨을 모두 마친 직후 1회 표시. 이후 수료 정보와 모의 계좌는 [프로필] 탭(SCR-08)에서 확인
// - 수료 여부와 E01 수료 배지(수료일, 총 학습일, 받은 배지 수)는 프로필 API(learn/learnHome.js의 useGraduation)
//   - API가 없으면(개발 서버) 예시 데이터와 계정 화면의 학습 상태 미리보기
// - E02 보상 안내: 아직 종목을 받지 않았으면 POP-04를 바로 열기. 받은 뒤에는 지급 종목·가상 지급 금액 요약 + [모의 계좌 보기]
//   - 받았는지 여부: GET /api/me/mock-account 응답(받음) / REWARD_NOT_CLAIMED 오류(아직 안 받음)
//   - 보상 API 병합 전(개발 서버에 API 없음)에는 "아직 안 받음"으로 시작. 개발 모드 지급 결과는 이 화면을 떠나면 사라짐
// - E03 다음 단계: [관심 종목 등록하기] → SCR-06, [도전 보기] → SCR-04
// - 탭 화면(AppLayout variant="tabs"): 하단 탭 바·챗봇 버튼 표시 (screen_spec 4절)
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { ErrorState, Loading, Locked } from '../components/StatusView.jsx'
import { useGraduation } from '../learn/learnHome.js'
import RequireLogin from '../pages/RequireLogin.jsx'
import RewardPickModal, { won } from './RewardPickModal.jsx'

function GraduationBody({ info }) {
  // account: 받은 보상(모의 계좌). null이면 아직 안 받음
  const [state, setState] = useState({ loading: true, account: null, error: null })
  const [picking, setPicking] = useState(false)

  function load() {
    setState({ loading: true, account: null, error: null })
    api
      .mockAccount()
      .then((account) => setState({ loading: false, account, error: null }))
      .catch((e) => {
        if (e.code === 'REWARD_NOT_CLAIMED' || e.notImplemented) {
          setState({ loading: false, account: null, error: null })
          setPicking(true) // 첫 진입: 종목 선택 모달 바로 열기
        } else {
          setState({ loading: false, account: null, error: e.message })
        }
      })
  }

  useEffect(load, [])

  function handleClaimed(account) {
    setPicking(false)
    if (account) setState({ loading: false, account, error: null })
    else load() // 이미 받은 상태였으면 서버의 모의 계좌를 다시 불러옴
  }

  const account = state.account

  return (
    <>
      {/* E01 수료 배지 */}
      <article className="panel block block-lime graduation-card">
        <img src="/icons/mascot_face.webp" alt="" width="72" height="72" />
        <p className="eyebrow">1~3장 레슨 모두 완료</p>
        <h1 className="page-title">수료했어요</h1>
        <dl className="graduation-stats">
          <div>
            <dt>수료일</dt>
            <dd>{info.completedOn}</dd>
          </div>
          <div>
            <dt>총 학습일</dt>
            <dd>{info.studyDays}일</dd>
          </div>
          <div>
            <dt>받은 배지</dt>
            <dd>{info.badgesEarned}개</dd>
          </div>
        </dl>
      </article>

      {/* E02 보상 안내 */}
      <article className="panel">
        <strong>수료 보상</strong>
        {state.loading && <Loading lines={2} />}
        {state.error && <ErrorState message={state.error} onRetry={load} />}
        {!state.loading && !state.error && !account && (
          <>
            <p className="small">모의 계좌에 넣을 종목을 하나 고르면 가상 금액으로 지급돼요</p>
            <button type="button" className="primary" onClick={() => setPicking(true)}>
              종목 고르기
            </button>
          </>
        )}
        {account && (
          <>
            <dl className="summary reward-summary">
              <div>
                <dt>지급 종목</dt>
                <dd>{account.stock_name ?? account.stock_code}</dd>
              </div>
              <div>
                <dt>가상 지급 금액</dt>
                <dd>{won(account.grant_amount)}</dd>
              </div>
              <div>
                <dt>지급일</dt>
                <dd>{account.granted_on}</dd>
              </div>
            </dl>
            <Link to="/profile" className="button primary">
              모의 계좌 보기
            </Link>
          </>
        )}
      </article>

      {/* E03 다음 단계 */}
      <article className="panel">
        <strong>다음 단계</strong>
        <div className="actions">
          <Link to="/watchlist" className="button">
            관심 종목 등록하기
          </Link>
          <Link to="/challenge" className="button">
            도전 보기
          </Link>
        </div>
      </article>

      {picking && <RewardPickModal onClose={() => setPicking(false)} onClaimed={handleClaimed} />}
    </>
  )
}

// 로그인 사용자만 수료 여부를 불러와 수료 전이면 잠금 안내
function GraduationGate() {
  const { data, loading, error, reload } = useGraduation(true)
  if (loading) return <Loading lines={4} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  return data.graduated ? (
    <GraduationBody info={data} />
  ) : (
    <Locked
      title="수료"
      condition="1~3장 레슨을 모두 마치면 열려요"
      action={
        <Link to="/learn" className="button primary">
          학습으로
        </Link>
      }
    />
  )
}

export default function GraduationPage() {
  return (
    <section className="page">
      <RequireLogin title="수료">
        <GraduationGate />
      </RequireLogin>
    </section>
  )
}
