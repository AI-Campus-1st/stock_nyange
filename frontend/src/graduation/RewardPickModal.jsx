// POP-04 수료 보상 종목 선택 (F-39, screen_spec 21절)
// - E01 안내 + 가상 지급 금액, E02 지급 종목 목록(종목명·업종·선정 기준, 업종명순, 추천 표시 없음), E03 [이 종목 받기]
// - 목록: GET /api/rewards/options, 지급: POST /api/rewards/claim (1인 1회, 받은 뒤 변경 불가)
// - 보상 API 병합 전(개발 서버에 API 없음)에는 예시 목록과 예시 지급 결과로 대체 (withDevFallback)
import { useEffect, useState } from 'react'
import { api, withDevFallback } from '../api.js'
import { tidyHeadline } from '../components/headline.js'
import Modal from '../components/Modal.jsx'
import { Empty, ErrorState, Loading } from '../components/StatusView.jsx'
import { SAMPLE_REWARD_OPTIONS } from './sampleData.js'

// 오늘 날짜를 YYYY-MM-DD로 (sv-SE 형식이 이 모양). 개발 모드 예시 지급일에만 사용
function todayText() {
  return new Date().toLocaleDateString('sv-SE')
}

export function won(amount) {
  return `${amount.toLocaleString('ko-KR')}원`
}

export default function RewardPickModal({ onClose, onClaimed }) {
  const [list, setList] = useState({ loading: true, data: null, error: null })
  const [picked, setPicked] = useState(null) // 고른 종목 코드
  const [sending, setSending] = useState(false)
  const [claimError, setClaimError] = useState(null)

  function load() {
    setList({ loading: true, data: null, error: null })
    withDevFallback(api.rewardOptions, SAMPLE_REWARD_OPTIONS)
      .then((data) => setList({ loading: false, data, error: null }))
      .catch((e) => setList({ loading: false, data: null, error: e.message }))
  }

  // []: 모달이 처음 열릴 때 한 번만 실행
  useEffect(load, [])

  async function claim() {
    const option = list.data.options.find((o) => o.stock_code === picked)
    setSending(true)
    setClaimError(null)
    try {
      // 개발 모드 대체 결과: 종가가 없으므로 지급 종목·금액·지급일만 채움
      const account = await withDevFallback(() => api.claimReward(picked), {
        stock_code: option.stock_code,
        stock_name: option.stock_name,
        granted_on: todayText(),
        grant_amount: list.data.grant_amount,
      })
      onClaimed(account)
    } catch (e) {
      // 이미 받았으면 SCR-05가 모의 계좌를 다시 불러와 요약을 보여 주도록 넘김
      if (e.code === 'REWARD_ALREADY_CLAIMED') onClaimed(null)
      else setClaimError(e.message)
    } finally {
      setSending(false)
    }
  }

  const data = list.data

  return (
    <Modal title="수료 보상 종목 고르기" onClose={onClose} className="reward-modal">
      <p>
        수료 축하해요. 모의 계좌에 넣을 종목을 하나 골라 주세요.
        {data && (
          <>
            {' '}
            가상 지급 금액은 <strong>{won(data.grant_amount)}</strong>이에요
          </>
        )}
      </p>

      {list.loading && <Loading />}
      {list.error && <ErrorState message={list.error} onRetry={load} />}
      {data && data.options.length === 0 && <Empty title="지급할 종목을 준비 중이에요" hint="잠시 후 다시 열어 주세요" />}

      {data && data.options.length > 0 && (
        <>
          {/* 라디오 버튼 묶음: 같은 name을 가진 input 중 하나만 선택됨 */}
          <ul className="pick-list" role="radiogroup" aria-label="지급 종목">
            {data.options.map((o) => (
              <li key={o.stock_code}>
                <label className={`pick-row${picked === o.stock_code ? ' is-picked' : ''}`}>
                  <input
                    type="radio"
                    name="rewardStock"
                    value={o.stock_code}
                    checked={picked === o.stock_code}
                    onChange={() => setPicked(o.stock_code)}
                  />
                  <span className="pick-text">
                    <strong>{o.stock_name ?? o.stock_code}</strong>
                    <span className="small">{o.sector ?? '업종 정보 없음'}</span>
                    <span className="small muted">{tidyHeadline(o.selection_rule ?? '')}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <p className="small muted">한 번 받으면 종목을 바꿀 수 없어요</p>
          {claimError && (
            <p className="notice warn small" role="alert">
              {claimError}
            </p>
          )}
          <div className="modal-actions">
            <button type="button" className="primary" disabled={!picked || sending} onClick={claim}>
              {sending ? '받는 중이에요' : '이 종목 받기'}
            </button>
          </div>
        </>
      )}
    </Modal>
  )
}
