// 하단 탭 페이지 (SCR-01 학습, SCR-03 단어장, SCR-04 도전, SCR-08 프로필)
// - 앱 틀(F-45) 단계의 빈 화면. 실제 내용은 학습 API(F-34 등, B 담당) 연동 시 채움
import { Link } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import ChapterProgress from '../components/ChapterProgress.jsx'
import { Empty, Locked } from '../components/StatusView.jsx'
import RequireLogin from './RequireLogin.jsx'

export function LearnPage() {
  const { isLoggedIn } = useAuth()

  return (
    <section className="page">
      <h1 className="page-title">학습</h1>
      <article className="panel block block-lime lesson-card">
        <p className="lesson-card-title">{isLoggedIn ? '오늘의 레슨' : '체험 레슨 · 1장'}</p>
        <ChapterProgress />
        <Link to="/lesson/today" className="button primary">
          시작하기
        </Link>
      </article>
      <article className="panel panel-soft">
        <Locked title="추가 학습" condition="오늘의 레슨을 마치면 열려요 (하루 최대 4회)" />
      </article>
    </section>
  )
}

export function WordsPage() {
  return (
    <section className="page">
      <h1 className="page-title">단어장</h1>
      <RequireLogin title="단어장">
        <Empty
          title="아직 배운 단어가 없어요"
          hint="레슨을 마치면 배운 단어가 여기에 모여요"
          action={
            <Link to="/learn" className="button primary">
              레슨 하러 가기
            </Link>
          }
        />
      </RequireLogin>
    </section>
  )
}

export function ChallengePage() {
  return (
    <section className="page">
      <h1 className="page-title">도전</h1>
      <RequireLogin title="도전">
        <Locked title="아직 열린 도전 문제가 없어요" condition="챕터의 레슨을 모두 완료하면 그 챕터의 문제가 열려요" />
      </RequireLogin>
    </section>
  )
}

export function ProfilePage() {
  const { user } = useAuth()

  return (
    <section className="page">
      <h1 className="page-title">프로필</h1>
      <RequireLogin title="프로필">
        <article className="panel profile-head">
          <img src="/icons/mascot_face.webp" alt="" width="64" height="64" />
          <div>
            <strong>{user?.nickname}</strong>
            <p className="muted small">진도·배지·학습 기록은 학습 기능 연동 후 표시돼요</p>
          </div>
        </article>
        <Link to="/store" className="panel block block-lilac panel-link">
          <p className="eyebrow">꾸미기</p>
          <strong className="panel-title">냥이 꾸미기</strong>
          <span className="muted small">코인으로 냥이에게 옷과 소품을 입혀 보세요</span>
        </Link>
        <article className="panel panel-soft">
          <Locked title="모의 계좌·관심 종목" condition="수료 후 열려요" />
        </article>
      </RequireLogin>
    </section>
  )
}

export function NotFoundPage() {
  return (
    <section className="page">
      <Empty
        title="찾는 화면이 없어요"
        action={
          <Link to="/learn" className="button primary">
            학습으로 가기
          </Link>
        }
      />
    </section>
  )
}
