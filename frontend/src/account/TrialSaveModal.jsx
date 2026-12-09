// POP-02 체험 기록 저장 확인
// - 로그인·가입 성공 직후, 체험 모드에서 푼 레슨 기록이 있을 때 열림
// - [저장하기]: POST /api/me/import-session (계정에 같은 레슨 기록이 있으면 서버가 계정 기록을 유지)
// - [저장하지 않기]: 서버 세션의 체험 기록을 지우고 닫음 (DELETE /api/learn/trial). 어느 쪽이든 끝나면 onDone(저장 여부) 호출
import { useState } from 'react'
import { api } from '../api.js'
import Modal from '../components/Modal.jsx'

export default function TrialSaveModal({ record, onDone }) {
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function save() {
    setBusy(true)
    setError(null)
    try {
      await api.importSession()
      onDone(true)
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  async function skip() {
    setBusy(true)
    // 지우기가 실패해도 닫음 (로그인 세션의 체험 기록은 다음 로그인 때 옮겨지지 않아 POP-02가 다시 뜨지 않음)
    await api.discardTrial().catch(() => {})
    onDone(false)
  }

  return (
    <Modal title="체험 기록 저장">
      <p>체험한 레슨 기록을 내 계정에 저장할까요?</p>
      <dl className="summary">
        <div>
          <dt>완료 레슨</dt>
          <dd>{record.lesson}</dd>
        </div>
        <div>
          <dt>테스트 결과</dt>
          <dd>
            {record.total}문제 중 {record.correct}개 맞힘
          </dd>
        </div>
        <div>
          <dt>체험한 단어</dt>
          <dd>{record.words.join(', ')}</dd>
        </div>
      </dl>
      <p className="small muted">저장하면 체험한 단어가 단어장에 추가돼요</p>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      <div className="modal-actions">
        <button type="button" onClick={skip} disabled={busy}>
          저장하지 않기
        </button>
        <button type="button" className="primary" onClick={save} disabled={busy}>
          저장하기
        </button>
      </div>
    </Modal>
  )
}
