// CMP-03 문항 카드 (screen_spec 4절). 지금은 단어 문항(뜻 고르기·빈칸 채우기·결과 고르기)의 제시 자료만 그림
// - E01 문항 머리: 문항 번호, 유형 태그, 다시 나온 문항이면 "다시" 태그
// - E02 제시 자료: 예시 문장(밑줄·빈칸), 출처·기준일. 응답 전에는 매체와 날짜만 보여 줌
//   (출처 제목·원문에 정답 단어가 들어 있을 수 있어 정답 공개 후 표시)
//   뜻 고르기는 문장 위에 "밑줄 친 단어의 뜻을 골라 주세요" 안내 (툴팁 없는 일반 글자)
// - E03 보기와 [확인]. skippable이면 [건너뛰기]와 안내 (단어 테스트만)
//   흐름 화면에서는 [건너뛰기]·[확인]·[다음 문제] 줄을 화면 아래에 고정 (CSS .question-actions, .flow-actions)
// - E04 정답·해설: 응답 또는 [건너뛰기] 직후. 정답은 서버 채점 응답으로만 알 수 있음
//   결과 문구 왼쪽에 마스코트 얼굴 (맞힘은 웃는 얼굴, 틀림은 슬픈 얼굴, 건너뛰기는 없음)
// - E05 이의 신고: "문제가 이상해요" → ReportModal. reportable이 false면 숨김 (오늘의 문제 비로그인)
// - 도전 자료 세트 문항(qtype 'set'): 자료는 세트 화면 위쪽에 따로 고정되어 있어 이 카드에는 질문문과 보기만
//   정답 공개 후 정답 근거(자료 속 문장)를 함께 표시
// - 실데이터 문항: 차트·표 자료는 풀이 화면(challenge/DataQuestionPages.jsx)이 카드 위에 따로 그림. 카드에는 질문문과 보기만
//   유형 태그는 question.label(서버가 준 유형 이름)
// - 용어 풀이 툴팁(CMP-02): 질문문, 예시 문장, 보기, 해설, 정답 근거 안의 사전 용어
//   - 풀이 중에는 문항이 묻는 단어(question.term)에 툴팁을 붙이지 않음 (뜻이 보이면 정답이 드러남)
//   - 정답 공개 후에는 예시 문장의 밑줄 단어를 포함한 모든 용어에 툴팁
//   - tipsAfterAnswer면 풀이 중에는 툴팁을 하나도 붙이지 않고 정답 공개 후에만 붙임 (오늘의 문제)
import { useState } from 'react'
import GlossaryText from '../components/GlossaryText.jsx'
import ReportModal from './ReportModal.jsx'
import Sentence from './Sentence.jsx'

const QTYPE_LABEL = { meaning: '뜻 고르기', blank: '빈칸 채우기', result: '결과 고르기', set: '자료 세트' }
const RESULT_TEXT = { correct: '맞혔어요', wrong: '틀렸어요', skipped: '건너뛰었어요' }
const MEANING_GUIDE = '밑줄 친 단어의 뜻을 골라 주세요' // 뜻 고르기 문항 안내 문구
// 정답 결과 상자의 마스코트 얼굴: 맞힘은 웃는 얼굴, 틀림은 슬픈 얼굴. 건너뛰기는 얼굴 없음
const RESULT_FACE = { correct: '/mascot/mascot_happy.webp', wrong: '/mascot/mascot_sad.webp' }

// showNumber: 문항 번호 표시 여부. 레슨처럼 위 진행 표시에 "문제 N/5"가 이미 있으면 false
// saved: 이미 푼 문항으로 돌아왔을 때의 {picked, result}. onAnswered로 부모에 알려 둔 값을 다시 받아 그대로 표시
export default function QuestionCard({
  question,
  number,
  total,
  showNumber = true,
  skippable,
  reportable = true,
  tipsAfterAnswer = false,
  saved,
  onSubmit,
  onAnswered,
  onNext,
  nextLabel,
}) {
  const [picked, setPicked] = useState(saved?.picked ?? null) // 고른 보기 번호 ('1'부터, 문자열)
  const [result, setResult] = useState(saved?.result ?? null) // 채점 응답 {result, answer, explanation, evidence, source_url}
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)
  const [reporting, setReporting] = useState(false)

  const m = question.materials ?? {}
  const answered = result !== null
  const tips = answered || !tipsAfterAnswer // 용어 풀이 툴팁을 붙일지
  const exclude = answered ? undefined : question.term // 풀이 중 툴팁에서 뺄 정답 단어 (자료 세트 문항은 없음)

  async function send(answer) {
    setSending(true)
    setError(null)
    try {
      const graded = await onSubmit(answer)
      setResult(graded)
      onAnswered?.({ picked: answer, result: graded })
    } catch (e) {
      setError(e.message)
    } finally {
      setSending(false)
    }
  }

  // 보기 버튼의 표시 상태: 정답 공개 후 정답은 초록, 내가 고른 오답은 주황
  function choiceClass(no) {
    if (!answered) return picked === no ? 'choice is-picked' : 'choice'
    if (no === result.answer) return 'choice is-answer'
    if (no === picked) return 'choice is-wrong'
    return 'choice'
  }

  // 응답 전 출처: 매체·날짜만 (제목·링크 숨김)
  const source = answered
    ? { ...m, source_url: result.source_url ?? m.source_url }
    : { publisher: m.publisher, published_at: m.published_at }

  return (
    <article className="panel question-card" aria-label={`문제 ${number}`}>
      <p className="question-head small">
        {showNumber && (
          <strong>
            문제 {number}/{total}
          </strong>
        )}
        <span className="tag">{question.label ?? QTYPE_LABEL[question.qtype] ?? question.qtype}</span>
        {question.retry && <span className="tag tag-retry">다시</span>}
      </p>

      {/* 결과 고르기는 질문문 + 문장, 뜻·빈칸은 질문문 없이 문장만 (docs/quiz/quiz.md 문항 양식). 도전 문항은 질문문만 */}
      {/* 뜻 고르기는 문장 위에 고정 안내 문구. 사전 용어 툴팁(점선)이 붙지 않게 GlossaryText 없이 글자 그대로 표시 */}
      {question.qtype === 'meaning' && <p className="question-prompt">{MEANING_GUIDE}</p>}
      {question.qtype !== 'meaning' && question.qtype !== 'blank' && (
        <p className="question-prompt">
          {tips ? <GlossaryText text={question.prompt} exclude={exclude} /> : question.prompt}
        </p>
      )}
      {m.sentence && (
        <Sentence
          sentence={m.sentence}
          underline={m.underline}
          source={source}
          tips={tips}
          exclude={exclude}
          underlineTip={answered}
        />
      )}

      <ol className="choices">
        {question.choices.map((text, i) => {
          const no = String(i + 1)
          return (
            <li key={no}>
              <button
                type="button"
                className={choiceClass(no)}
                aria-pressed={picked === no}
                disabled={answered || sending}
                onClick={() => setPicked(no)}
              >
                <span className="choice-no">{no}</span>
                <span>
                  {tips ? <GlossaryText text={text} exclude={exclude} nested /> : text}
                </span>
              </button>
            </li>
          )
        })}
      </ol>

      {!answered && (
        <div className="question-actions">
          {skippable && <p className="small muted">모르면 찍지 말고 '건너뛰기'를 눌러 주세요</p>}
          <div className="row-between">
            {skippable && (
              <button type="button" className="link" disabled={sending} onClick={() => send(null)}>
                건너뛰기
              </button>
            )}
            <button type="button" className="primary" disabled={!picked || sending} onClick={() => send(picked)}>
              확인
            </button>
          </div>
        </div>
      )}
      {error && (
        <p className="notice warn small" role="alert">
          {error}
        </p>
      )}

      {answered && (
        <div className={`notice ${result.result === 'correct' ? 'ok' : 'warn'} answer-box`} role="status">
          <div className="answer-head">
            {RESULT_FACE[result.result] && (
              <img src={RESULT_FACE[result.result]} alt="" width="64" height="64" />
            )}
            <strong>
              {RESULT_TEXT[result.result]}. 정답은 {result.answer}번이에요
            </strong>
          </div>
          {/* 해설은 줄바꿈(\n)으로 보기별 설명이 나뉘어 있어 줄 단위로 표시 */}
          {result.explanation.split('\n').map((line, i) => (
            <p key={i} className="small">
              <GlossaryText text={line} />
            </p>
          ))}
          {result.evidence?.passage_quote && (
            <p className="small evidence">
              근거: <GlossaryText text={result.evidence.passage_quote} />
            </p>
          )}
        </div>
      )}

      {answered && (
        <div className="row-between flow-actions">
          {reportable ? (
            <button type="button" className="link small" onClick={() => setReporting(true)}>
              문제가 이상해요
            </button>
          ) : (
            <span />
          )}
          <button type="button" className="primary" onClick={onNext}>
            {nextLabel}
          </button>
        </div>
      )}

      {reporting && <ReportModal questionId={question.question_id} onClose={() => setReporting(false)} />}
    </article>
  )
}
