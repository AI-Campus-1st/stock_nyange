// SCR-03-E04 단어 상세 (모달)
// - 단어 카드 다시 보기(풀이·예시·관련 단어), 테스트 기록(풀이일, 정답 / 오답 / 건너뜀)
// - 다시 나올 예정(retry)이면 "다음 테스트에 나와요", 배우기 전(new)이면 배울 레슨 안내
// - 단어 카드 다시 보기는 추가 학습 횟수와 단어 상태에 반영하지 않음 (조회만)
// - 단어장 API가 없는 개발 환경에서는 예시 단어(sampleWords.js) + 레슨 예시 단어의 예시 문장으로 대체
import { useEffect, useState } from 'react'
import { api, withDevFallback } from '../api.js'
import Modal from '../components/Modal.jsx'
import { ErrorState, Loading } from '../components/StatusView.jsx'
import WordCard from '../lesson/WordCard.jsx'
import { SAMPLE_WORDS as LESSON_WORDS } from '../lesson/sampleLesson.js'
import { STATUS_LABEL } from './status.js'

const RESULT_LABEL = { correct: '정답', wrong: '오답', skipped: '건너뜀' }

// 개발 모드: 목록의 예시 단어에 레슨 예시 단어의 예시 문장·관련 단어를 붙임
function devDetail(word) {
  const lesson = LESSON_WORDS.find((w) => w.term === word.term)
  return { ...word, example: lesson?.example ?? null, related: lesson?.related ?? [] }
}

export default function WordDetailModal({ word, onClose }) {
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let alive = true
    withDevFallback(() => api.wordDetail(word.term, word.category), devDetail(word))
      .then((d) => alive && setDetail(d))
      .catch((e) => alive && setError(e.message))
    return () => {
      alive = false
    }
  }, [word])

  return (
    <Modal title={word.term} onClose={onClose} className="word-detail">
      {error && <ErrorState message={error} />}
      {!error && !detail && <Loading lines={2} />}
      {detail && (
        <>
          <p className="small">
            <span className={`tag status-${detail.status}`}>{STATUS_LABEL[detail.status]}</span>
            {detail.status === 'retry' && <strong>다음 테스트에 나와요</strong>}
            {detail.status === 'new' && `${detail.chapter_no}장 레슨 ${detail.lesson_seq}에서 배워요`}
          </p>
          <WordCard word={detail} hideTerm />
          <section aria-labelledby="word-history-title">
            <h3 id="word-history-title" className="section-title">
              테스트 기록
            </h3>
            {detail.history.length === 0 ? (
              <p className="small muted">아직 테스트하지 않았어요</p>
            ) : (
              <ul className="word-history">
                {detail.history.map((h, i) => (
                  <li key={i} className="small">
                    <span>{h.solved_on}</span>
                    <span className={`tag result-${h.result}`}>{RESULT_LABEL[h.result]}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </Modal>
  )
}
