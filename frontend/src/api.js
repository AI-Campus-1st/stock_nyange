// Backend API 호출
// - 로그인은 세션 쿠키(sn_session, HttpOnly)로 유지. 같은 주소(/api)로 보내는 요청에는 브라우저가 쿠키를 자동으로 붙임
// - 오류 응답 {"error": {"code", "message"}}를 Error로 바꿔 화면에서 message 표시
// - 로그인이 풀렸거나(401 UNAUTHORIZED) 새 비밀번호 설정이 필요하면(403 PASSWORD_CHANGE_REQUIRED)
//   AUTH_EVENT를 알려 로그인 상태(auth.jsx)가 계정 정보를 다시 조회

export const AUTH_EVENT = 'stocknyange:auth-changed'
const AUTH_CODES = new Set(['UNAUTHORIZED', 'PASSWORD_CHANGE_REQUIRED'])

async function request(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const error = new Error(body?.error?.message || '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요')
    error.code = body?.error?.code
    error.status = res.status
    if (AUTH_CODES.has(error.code)) window.dispatchEvent(new Event(AUTH_EVENT))
    // 개발 서버에서만: 아직 없는 API(404·405)이거나 백엔드가 꺼져 있어 프록시가 실패한 경우(5xx, 본문 없음) 표시
    // - 서비스 오류 형식({"error": {...}})으로 온 응답은 해당하지 않음
    error.notImplemented =
      import.meta.env.DEV && !body?.error && (res.status === 404 || res.status === 405 || (res.status >= 500 && body == null))
    throw error
  }
  return body
}

// 아직 없는 API의 개발 모드 대체
// - API 호출이 notImplemented로 실패하면 devResult를 성공 응답처럼 돌려줌
// - 그 밖의 오류(닉네임 중복, 비밀번호 틀림 등 서버 판단)는 그대로 화면에 전달
export async function withDevFallback(call, devResult) {
  try {
    return await call()
  } catch (e) {
    if (e.notImplemented) return { ...devResult, devFallback: true }
    throw e
  }
}

export const api = {
  dataStatus: () => request('/api/data-status'),
  wallet: () => request('/api/me/wallet'),
  items: () => request('/api/store/items'),
  purchase: (itemId) => request(`/api/store/items/${encodeURIComponent(itemId)}/purchase`, { method: 'POST' }),
  avatar: () => request('/api/me/avatar'),
  equip: (slot, itemId) =>
    request(`/api/me/avatar/${encodeURIComponent(slot)}`, { method: 'PUT', body: JSON.stringify({ item_id: itemId }) }),
  unequip: (slot) => request(`/api/me/avatar/${encodeURIComponent(slot)}`, { method: 'DELETE' }),
  packages: () => request('/api/coins/packages'),
  createOrder: (packageId) =>
    request('/api/coins/orders', { method: 'POST', body: JSON.stringify({ package_id: packageId }) }),
  confirmOrder: (orderId, paymentKey, amountKrw) =>
    request(`/api/coins/orders/${encodeURIComponent(orderId)}/confirm`, {
      method: 'POST',
      body: JSON.stringify({ payment_key: paymentKey, amount_krw: amountKrw }),
    }),

  // 애널리스트 의견 (F-54)
  analystSectors: () => request('/api/analyst/sectors'),
  analystStock: (code) => request(`/api/analyst/stocks/${encodeURIComponent(code)}`),

  // 학습 탭 (SCR-01): 오늘의 레슨, 추가 학습, 주간 목표, 챕터 진도
  learnToday: () => request('/api/learn/today'),
  // 학습 탭 맞힌 레슨 (SCR-01-E07): 장별 레슨과 맞힌 레슨
  learnChapters: () => request('/api/learn/chapters'),
  // 프로필 화면 (SCR-08, F-34·F-38). learning params: { month: 'YYYY-MM', offset, limit }
  profile: () => request('/api/me/profile'),
  learning: (params = {}) => request(`/api/me/learning?${new URLSearchParams(params)}`),
  // 레슨·단어 테스트 (F-34, F-37). 응답 형식은 docs/tech_spec.md 8-3 예시
  // - lessonKey: 레슨 번호, 또는 'today'(오늘의 레슨) / 'next'(추가 학습)
  startLesson: (lessonKey, kind) =>
    request(`/api/learn/lessons/${encodeURIComponent(lessonKey)}/start`, {
      method: 'POST',
      body: JSON.stringify({ kind }),
    }),
  lessonReview: (lessonId, round) =>
    request(`/api/learn/lessons/${encodeURIComponent(lessonId)}${round ? `?round=${encodeURIComponent(round)}` : ''}`),
  // answer: 고른 보기 번호('1'부터). [건너뛰기]는 null
  answerQuestion: (lessonId, questionId, answer) =>
    request('/api/learn/answers', {
      method: 'POST',
      body: JSON.stringify({ lesson_id: lessonId, question_id: questionId, answer }),
    }),
  completeLesson: (lessonId) =>
    request(`/api/learn/lessons/${encodeURIComponent(lessonId)}/complete`, { method: 'POST' }),
  // 문항 이의 신고 (CMP-03-E05). reason: wrong_answer / ambiguous_choices / data_mismatch / other
  reportQuestion: (questionId, reason, comment) =>
    request(`/api/questions/${encodeURIComponent(questionId)}/report`, {
      method: 'POST',
      body: JSON.stringify({ reason, comment }),
    }),

  // 수료 보상과 모의 계좌 (F-39, 수료 사용자만)
  rewardOptions: () => request('/api/rewards/options'),
  claimReward: (stockCode) =>
    request('/api/rewards/claim', { method: 'POST', body: JSON.stringify({ stock_code: stockCode }) }),
  mockAccount: () => request('/api/me/mock-account'),

  // 계정 (tech_spec 8-3)
  signup: (nickname, password) =>
    request('/api/auth/signup', { method: 'POST', body: JSON.stringify({ nickname, password }) }),
  login: (nickname, password) =>
    request('/api/auth/login', { method: 'POST', body: JSON.stringify({ nickname, password }) }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  account: () => request('/api/me/account'),
  trial: () => request('/api/learn/trial'),
  discardTrial: () => request('/api/learn/trial', { method: 'DELETE' }),
  changePassword: (currentPassword, newPassword) =>
    request('/api/me/password', {
      method: 'PUT',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  importSession: () => request('/api/me/import-session', { method: 'POST' }),
  withdraw: (reasons, comment) => request('/api/me', { method: 'DELETE', body: JSON.stringify({ reasons, comment }) }),
  bugReport: (category, content, screenId, appVersion) =>
    request('/api/bug-reports', {
      method: 'POST',
      body: JSON.stringify({ category, content, screen_id: screenId, app_version: appVersion }),
    }),
  // 관심 종목 (SCR-06, F-02)
  searchStocks: (q) => request(`/api/stocks/search?${new URLSearchParams({ q })}`),
  watchlist: () => request('/api/me/watchlist'),
  addWatchlist: (stockCode) => request('/api/me/watchlist', { method: 'POST', body: JSON.stringify({ stock_code: stockCode }) }),
  removeWatchlist: (stockCode) => request(`/api/me/watchlist/${stockCode}`, { method: 'DELETE' }),
  watchlistSectorTrends: () => request('/api/me/watchlist/sector-trends'),
  glossary: () => request('/api/glossary'),
  stockPeers: (stockCode) => request(`/api/stocks/${encodeURIComponent(stockCode)}/peers`),
  // 단어장 (SCR-03, F-43). params: { status, chapter, q, sort }, 빈 값은 보내지 않음
  wordsSummary: () => request('/api/me/words/summary'),
  words: (params) => {
    const query = new URLSearchParams(Object.entries(params).filter(([k, v]) => v && !(k === 'status' && v === 'all')))
    return request(`/api/me/words?${query}`)
  },
  wordDetail: (term, category) =>
    request(`/api/me/words/${encodeURIComponent(term)}?${new URLSearchParams({ category })}`),
  // 도전 자료 세트 (SCR-04-E06, F-44). 답안 answer는 보기 번호 문자열('1'부터)
  // 커뮤니티 게시판 (F-46, F-47). 목록은 next_cursor를 cursor로 보내 다음 20개
  communityPosts: ({ stock, sort, cursor }) =>
    request(`/api/community/posts?${new URLSearchParams({ sort, ...(stock && { stock }), ...(cursor && { cursor }) })}`),
  myCommunityPosts: (cursor) => request(`/api/me/community/posts${cursor ? `?${new URLSearchParams({ cursor })}` : ''}`),
  communityPost: (postId) => request(`/api/community/posts/${postId}`),
  createPost: (post) => request('/api/community/posts', { method: 'POST', body: JSON.stringify(post) }),
  updatePost: (postId, post) => request(`/api/community/posts/${postId}`, { method: 'PATCH', body: JSON.stringify(post) }),
  deletePost: (postId) => request(`/api/community/posts/${postId}`, { method: 'DELETE' }),
  addComment: (postId, body) =>
    request(`/api/community/posts/${postId}/comments`, { method: 'POST', body: JSON.stringify({ body }) }),
  updateComment: (commentId, body) =>
    request(`/api/community/comments/${commentId}`, { method: 'PATCH', body: JSON.stringify({ body }) }),
  deleteComment: (commentId) => request(`/api/community/comments/${commentId}`, { method: 'DELETE' }),
  toggleLike: (postId) => request(`/api/community/posts/${postId}/like`, { method: 'POST' }),
  // target: { post_id } 또는 { comment_id }
  reportCommunity: (target, reason) =>
    request('/api/community/reports', { method: 'POST', body: JSON.stringify({ ...target, reason }) }),

  challengeTypes: () => request('/api/challenge/types'),
  leaderboard: (board) => request(`/api/leaderboard/${board}`), // learn / challenge
  challengeSet: (setId) => request(`/api/challenge/sets/${setId}`),
  challengeQuestion: (qtype) => request(`/api/challenge/questions?type=${encodeURIComponent(qtype)}`),
  challengeAnswer: (questionId, answer) =>
    request('/api/challenge/answers', { method: 'POST', body: JSON.stringify({ question_id: questionId, answer }) }),
  // 챗봇 (CMP-01, F-13~F-19, F-25)
  // webSearch: 근거 없음 답변의 [일반 정보 찾아보기] 버튼 요청 (#257)
  chatAsk: (question, webSearch = false) =>
    request('/api/chat', { method: 'POST', body: JSON.stringify({ question, web_search: webSearch }) }),
  chatHistory: () => request('/api/chat/history'),

  // 오늘의 뉴스 (F-57): 홈 탭 카드, 상세 팝업(POP-13), 오늘의 문제 채점(SCR-13)
  newsToday: () => request('/api/news/today'),
  newsDetail: (briefId) => request(`/api/news/${encodeURIComponent(briefId)}`),
  newsAnswer: (questionId, answer) =>
    request('/api/news/answers', { method: 'POST', body: JSON.stringify({ question_id: questionId, answer }) }),
  // 관심 업종 (F-58): 업종 목록, 선택한 업종 조회·변경 (POP-12, SCR-08-E09)
  sectors: () => request('/api/sectors'),
  mySector: () => request('/api/me/sector'),
  setMySector: (sectorName) =>
    request('/api/me/sector', { method: 'PUT', body: JSON.stringify({ sector_name: sectorName }) }),
}
