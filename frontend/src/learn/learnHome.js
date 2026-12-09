// 학습 탭(SCR-01) 데이터: 학습 홈 API(GET /api/learn/today)
// - 응답을 학습 탭 카드가 쓰는 모양(learn/sampleData.js의 sampleData와 같은 키)으로 바꿔 돌려줌
// - API가 없으면(개발 서버) 예시 데이터 사용. 이때만 계정 화면의 학습 상태 미리보기가 적용됨
// - 수료 후 카드(이번 주 맞춤 문제 수, 모의 계좌)는 아직 예시 데이터
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useLearnPreview } from "./learnPreview.jsx";

const WEEK_DAYS = ["월", "화", "수", "목", "금", "토", "일"];

const chapterName = (c) => `${c.chapter_no}장 ${c.chapter_title ?? c.title}`;

export function toHomeData(d, sample) {
  const t = d.today_lesson;
  const x = d.next_extra;
  return {
    graduated: d.graduated,
    week: {
      done: d.week.done_days,
      goal: d.week.goal,
      streak: d.week.streak_weeks,
      days: WEEK_DAYS.map((label, i) => ({ label, done: d.week.days[i] })),
    },
    // 모든 레슨을 마쳤으면 null
    todayLesson: t && {
      chapter: chapterName(t),
      no: t.seq,
      title: t.title,
      words: t.words,
      retryCount: d.retry_count,
      completed: t.completed,
    },
    extra: {
      nextTitle: x ? `${chapterName(x)} · 레슨 ${x.seq} ${x.title}` : "",
      left: d.extra_remaining,
    },
    chapter: d.chapter && {
      name: chapterName(d.chapter),
      correct: d.chapter.correct,
      total: d.chapter.total,
    },
    afterGraduation: sample.afterGraduation,
  };
}

// enabled: 로그인 사용자일 때만 불러옴 (체험 모드는 예시 데이터)
// - 반환: { data, loading, error, reload }
export function useLearnHome(enabled) {
  const { data: sample } = useLearnPreview();
  const [state, setState] = useState({ data: null, dev: false, error: null });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    setState({ data: null, dev: false, error: null });
    api
      .learnToday()
      .then((d) => alive && setState({ data: d, dev: false, error: null }))
      .catch(
        (e) =>
          alive &&
          setState({
            data: null,
            dev: Boolean(e.notImplemented),
            error: e.notImplemented ? null : e.message,
          }),
      );
    return () => {
      alive = false;
    };
  }, [enabled, tick]);

  const reload = () => setTick((n) => n + 1);
  if (!enabled || state.dev)
    return { data: sample, loading: false, error: null, reload };
  if (state.error)
    return { data: null, loading: false, error: state.error, reload };
  if (!state.data) return { data: null, loading: true, error: null, reload };
  return {
    data: toHomeData(state.data, sample),
    loading: false,
    error: null,
    reload,
  };
}
