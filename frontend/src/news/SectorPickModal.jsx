// POP-12 관심 업종 선택 (F-58). screen_spec 21절
// - 업종 목록(GET /api/sectors)을 칩으로 보여 주고 1개 선택, [선택 완료]로 저장(PUT /api/me/sector)
// - onClose가 없으면 닫기 버튼 없이 표시: 가입 직후와 업종을 고르지 않은 회원 (고를 때까지 다른 화면 이용 불가)
// - 프로필 탭 [변경]으로 열면 onClose가 있어 [닫기] 표시, 닫으면 기존 업종 유지
// - 업종 선택은 뉴스 주제 선택이라 종목명은 표시하지 않음
// - 저장하면 SECTOR_EVENT를 알려 홈 탭 뉴스 카드(useNewsToday)가 업종 카드를 다시 조회
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import Modal from '../components/Modal.jsx'
import { ErrorState, Loading } from '../components/StatusView.jsx'

export const SECTOR_EVENT = 'stocknyange:sector-changed'

// current: 지금 선택한 업종명 (처음 고르면 null). onDone(저장 응답 {sector_name, personal_sector})
export default function SectorPickModal({ current = null, onClose, onDone }) {
  const [sectors, setSectors] = useState({ loading: true, list: [], error: null })
  const [picked, setPicked] = useState(current)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  function load() {
    setSectors({ loading: true, list: [], error: null })
    api
      .sectors()
      .then((list) => setSectors({ loading: false, list, error: null }))
      .catch((e) => setSectors({ loading: false, list: [], error: e.message }))
  }

  useEffect(load, [])

  async function save() {
    setSaving(true)
    setError(null)
    try {
      const saved = await api.setMySector(picked)
      window.dispatchEvent(new Event(SECTOR_EVENT))
      onDone(saved)
    } catch (e) {
      setError(e.message)
      setSaving(false)
    }
  }

  return (
    <Modal title="어떤 업종 소식이 궁금해요?" onClose={onClose} className="sector-modal">
      <p className="small">홈 탭에 이 업종 뉴스를 함께 보여 드려요. 프로필 탭에서 바꿀 수 있어요</p>
      {sectors.loading && <Loading lines={2} />}
      {sectors.error && <ErrorState message={sectors.error} onRetry={load} />}
      {!sectors.loading && !sectors.error && (
        <div className="chips sector-chips" role="group" aria-label="업종 목록">
          {sectors.list.map((name) => (
            <button key={name} type="button" aria-pressed={picked === name} onClick={() => setPicked(name)}>
              {name}
            </button>
          ))}
        </div>
      )}
      {error && (
        <p className="notice warn small" role="alert">
          {error}
        </p>
      )}
      <button type="button" className="primary" disabled={!picked || saving} onClick={save}>
        선택 완료
      </button>
    </Modal>
  )
}
