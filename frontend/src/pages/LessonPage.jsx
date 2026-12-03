// SCR-02 레슨 (흐름 화면: 하단 탭 대신 헤더 [닫기])
// - 앱 틀 단계의 자리 표시. 단어 카드·테스트는 F-34(B 담당) 연동 시 구현
import { Empty } from '../components/StatusView.jsx'

export default function LessonPage() {
  return (
    <section className="page">
      <h1 className="page-title">오늘의 레슨</h1>
      <Empty title="레슨 화면을 준비 중이에요" hint="단어 카드 5장을 본 뒤 테스트 5문제를 풀어요" />
    </section>
  )
}
