// 관리자 웹 문제은행의 문항 미리보기 (Streamlit 커스텀 컴포넌트, admin/views/question_bank_view.py)
// - 회원 앱의 문항 화면 컴포넌트를 그대로 사용: 문항 카드(QuestionCard), 자료 세트 자료(SetPassage), 실데이터 차트·표(QuestionMaterials),
//   선수 용어 칩·단어 카드(PrereqTerms), 용어 풀이 툴팁(GlossaryText)
// - 자료는 관리자 웹이 DB에서 읽어 넘김 (admin_core/question_bank.py preview_of). 회원 API는 부르지 않음
//   - args.preview: {kind: word | set | data, question, answer, set?}. question은 회원 API 응답과 같은 모양
//   - args.glossary: 용어 사전 (GET /api/glossary items와 같은 모양)
//   - 채점은 넘겨받은 정답으로 이 화면에서 함 (풀이 기록을 남기지 않음). 정답 공개 후 [다시 풀기]로 처음부터
// - Streamlit 컴포넌트 통신 (postMessage, apiVersion 1)
//   - 받음: streamlit:render (args)
//   - 보냄: streamlit:componentReady(처음 1번), streamlit:setFrameHeight(내용 높이가 바뀔 때마다)
import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { SetPassage } from '../challenge/ChallengeSetPage.jsx'
import { QuestionMaterials } from '../challenge/DataQuestionPages.jsx'
import { PrereqChips, TermModal } from '../challenge/PrereqTerms.jsx'
import { setGlossary } from '../glossary/glossary.js'
import QuestionCard from '../lesson/QuestionCard.jsx'
import '../styles.css'
import './preview.css'

const MIN_HEIGHT = 560 // 단어 카드·신고 모달(화면 고정 위치)이 잘리지 않을 최소 높이

function send(type, extra = {}) {
  window.parent.postMessage({ isStreamlitMessage: true, type, ...extra }, '*')
}

function Preview({ data }) {
  const [round, setRound] = useState(0) // [다시 풀기]마다 1씩 늘려 카드를 새로 시작
  const [open, setOpen] = useState(true) // 자료 세트 본문 펼침
  const [term, setTerm] = useState(null) // 단어 카드를 연 선수 용어
  const { kind, question: q, answer: a } = data

  // 회원 앱 채점 응답과 같은 모양. 건너뛰기(null)는 단어 문항만
  const grade = async (picked) => ({
    ...a,
    question_id: q.question_id,
    result: picked === null ? 'skipped' : picked === a.answer ? 'correct' : 'wrong',
  })
  // 화면별로 카드에 넘기는 값 (LessonPage, ChallengeSetPage, DataQuestionPages와 같음)
  const card = { word: q, set: { ...q, qtype: 'set' }, data: { ...q, label: q.type_name } }[kind]

  return (
    <div className={kind === 'word' ? 'page' : 'set-flow'}>
      {kind === 'set' && <SetPassage set={data.set} open={open} onToggle={() => setOpen((v) => !v)} />}
      {kind === 'data' && <QuestionMaterials q={q} />}
      {kind !== 'word' && <PrereqChips prereq={q.prereq} onPick={setTerm} />}
      <QuestionCard
        key={`${q.question_id}-${round}`}
        question={card}
        showNumber={false}
        skippable={kind === 'word'}
        onSubmit={grade}
        onNext={() => setRound((n) => n + 1)}
        nextLabel="다시 풀기"
      />
      {term && <TermModal term={term} onClose={() => setTerm(null)} />}
    </div>
  )
}

function App() {
  const [data, setData] = useState(null)

  useEffect(() => {
    function onMessage(event) {
      if (event.data?.type !== 'streamlit:render') return
      const { preview, glossary } = event.data.args
      setGlossary(glossary ?? [])
      setData(preview)
    }
    window.addEventListener('message', onMessage)
    send('streamlit:componentReady', { apiVersion: 1 })
    const observer = new ResizeObserver(() =>
      send('streamlit:setFrameHeight', { height: Math.max(MIN_HEIGHT, document.body.scrollHeight) }),
    )
    observer.observe(document.body)
    return () => {
      window.removeEventListener('message', onMessage)
      observer.disconnect()
    }
  }, [])

  if (!data) return null
  // 회원 앱 본문 영역(.content)을 휴대폰 화면 폭으로. key: 다른 문항이면 화면 상태를 새로 시작
  return (
    <main className="content" style={{ maxWidth: 420, margin: '0 auto' }}>
      <Preview key={data.question.question_id} data={data} />
    </main>
  )
}

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
