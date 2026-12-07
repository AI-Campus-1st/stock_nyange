// SCR-02 레슨 (흐름 화면: 하단 탭 대신 헤더 [닫기])
// - 앱 틀 단계의 자리 표시. 단어 카드·테스트는 F-34(B 담당) 연동 시 구현
// - 개발용 결과 미리보기: 레슨 결과(SCR-02-E04)의 받은 코인 내역을 한 줄씩 보여 주고,
//   합계가 나타날 때 헤더 보유 코인(SCR-00-E08) 숫자를 올림. 서버에 저장하지 않음
import { useEffect, useState } from 'react'
import { useAuth } from '../auth.jsx'
import { Empty } from '../components/StatusView.jsx'
import { SAMPLE_LESSON_RESULT } from '../learn/sampleData.js'
import { useWallet } from '../wallet.jsx'

const ROW_GAP_MS = 400

function ResultPreview({ result }) {
  const { previewGain } = useWallet()
  // 화면에 나타난 줄 수: 0 → 내역 줄 수 → 내역 줄 수 + 1(합계)
  const [visible, setVisible] = useState(0)
  const total = result.coins.reduce((sum, c) => sum + c.amount, 0)

  // setTimeout으로 줄마다 ROW_GAP_MS 간격을 두고 visible을 1씩 늘림. 합계 줄에서 헤더 코인 증가
  // 화면을 벗어나면 정리 함수가 남은 타이머를 모두 취소
  useEffect(() => {
    const steps = result.coins.length + 1
    const ids = []
    for (let i = 1; i <= steps; i += 1) {
      ids.push(
        window.setTimeout(() => {
          setVisible(i)
          if (i === steps) previewGain(total)
        }, i * ROW_GAP_MS),
      )
    }
    return () => ids.forEach((id) => window.clearTimeout(id))
  }, [result, total, previewGain])

  return (
    <article className="panel result-card">
      <p className="result-score">
        {result.correct} / {result.total} 맞혔어요
      </p>
      <p className="small muted">경험치 +{result.xp}</p>
      <div className="coin-rows">
        <p className="eyebrow">받은 코인</p>
        {result.coins.map((c, i) => (
          <p key={c.label} className={visible > i ? 'coin-row is-shown' : 'coin-row'}>
            <span>{c.label}</span>
            <strong>+{c.amount}</strong>
          </p>
        ))}
        <p className={visible > result.coins.length ? 'coin-row coin-total is-shown' : 'coin-row coin-total'}>
          <span>합계</span>
          <strong>+{total}</strong>
        </p>
      </div>
    </article>
  )
}

export default function LessonPage() {
  const { isLoggedIn } = useAuth()
  // 미리보기를 다시 볼 때마다 key를 바꿔 ResultPreview를 새로 그림 (애니메이션 처음부터)
  const [previewKey, setPreviewKey] = useState(0)

  return (
    <section className="page">
      <h1 className="page-title">오늘의 레슨</h1>
      <Empty title="레슨 화면을 준비 중이에요" hint="단어 카드 5장을 본 뒤 테스트 5문제를 풀어요" />

      {isLoggedIn && (
        <article className="panel devpanel">
          <p className="muted small">개발 모드: 레슨 결과 미리보기 (예시 값, 서버 저장 없음)</p>
          <button type="button" onClick={() => setPreviewKey((k) => k + 1)}>
            {previewKey ? '다시 보기' : '결과 미리보기'}
          </button>
        </article>
      )}
      {isLoggedIn && previewKey > 0 && <ResultPreview key={previewKey} result={SAMPLE_LESSON_RESULT} />}
    </section>
  )
}
