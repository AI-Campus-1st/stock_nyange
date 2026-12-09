// 커뮤니티 탭 예시 데이터 (개발 모드)
// - 커뮤니티 글 API(F-46) 연동 전 화면 배치 확인용. 글 내용과 숫자는 모두 예시
// - 작성 시각은 지금 기준 상대 시각으로 만들어 인기순(최근 1개월) 규칙을 확인할 수 있게 함
//   (40일 전 글은 좋아요가 가장 많아도 인기순에서 빠지고 최신순에만 보임)
// - 애널리스트 예시: 개발 DB에 수집된 의견이 없을 때만 사용, 화면에 "예시" 표시

const HOUR = 60 * 60 * 1000

function hoursAgo(h) {
  return new Date(Date.now() - h * HOUR).toISOString()
}

export const SAMPLE_POSTS = [
  {
    post_id: 1,
    title: '공시에서 유상증자 목적 보는 법 정리해 봤어요',
    body: '레슨 3장에서 배운 대로 주요사항보고서의 자금 조달 목적 항목부터 봤어요. 시설자금, 운영자금, 채무상환자금으로 나뉘는데 각각 의미가 달라서 표로 정리해 봤습니다.',
    stock: null,
    nickname: '공시읽는냥',
    created_at: hoursAgo(26),
    like_count: 42,
    comment_count: 8,
  },
  {
    post_id: 2,
    title: 'PER이 낮으면 무조건 싼 건가요?',
    body: '단어장에서 PER을 맞혔는데 막상 종목에 적용하려니 헷갈려요. 업종마다 평균이 다르다는 게 무슨 뜻인지 궁금합니다.',
    stock: { code: '005930', name: '삼성전자' },
    nickname: '초보냥',
    created_at: hoursAgo(5),
    like_count: 17,
    comment_count: 12,
  },
  {
    post_id: 3,
    title: '수료하고 처음 관심 종목 등록했어요',
    body: '대장주 비교 화면에서 같은 업종 종목이랑 영업이익률을 비교해 보니까 레슨에서 배운 내용이 이제야 연결되는 느낌이에요.',
    stock: null,
    nickname: '수료냥',
    created_at: hoursAgo(0.3),
    like_count: 3,
    comment_count: 1,
  },
  {
    post_id: 4,
    title: '감사의견 거절이면 왜 상장폐지 사유가 되나요',
    body: '공시 챕터 복습하다가 궁금해졌어요. 감사의견 종류별로 어떤 의미인지 같이 정리해 보면 좋겠어요.',
    stock: null,
    nickname: '복습냥',
    created_at: hoursAgo(24 * 12),
    like_count: 17,
    comment_count: 5,
  },
  {
    post_id: 5,
    title: '거래량 급증한 날 공시 찾아보는 연습',
    body: '도전 탭 차트 문제 풀고 나서 실제로 거래량이 많았던 날 공시를 찾아봤어요. 같은 시기에 나온 공시가 두 건이라 원인을 하나로 단정하기 어렵더라고요.',
    stock: { code: '000660', name: 'SK하이닉스' },
    nickname: '차트냥',
    created_at: hoursAgo(24 * 40),
    like_count: 88,
    comment_count: 21,
  },
]

// GET /api/analyst/sectors 응답과 같은 모양 (summary.headline은 한 줄 요약, 백엔드 반영 전)
export const SAMPLE_ANALYST = {
  as_of: new Date().toISOString().slice(0, 10),
  summary: {
    headline: '미래에셋증권은 반도체·방산 등을 비중확대로 봤어요',
    text: '최근 1개월 동안 미래에셋증권은 반도체와 방산을 중심으로 비중확대 의견을 냈어요.\n미래에셋증권은 반도체, 방산을 비중확대로 봤어요.\n미래에셋증권은 통신서비스를 중립으로 봤어요.',
    generated_on: new Date().toISOString().slice(0, 10),
  },
  sectors: [
    {
      sector: '반도체',
      opinions: [{ broker: '미래에셋증권', opinion: '비중확대', published_at: '2026-12-02' }],
      counts: { 비중확대: 1, 중립: 0, 비중축소: 0 },
    },
    {
      sector: '방산',
      opinions: [{ broker: '미래에셋증권', opinion: '비중확대', published_at: '2026-11-25' }],
      counts: { 비중확대: 1, 중립: 0, 비중축소: 0 },
    },
    {
      sector: '통신서비스',
      opinions: [{ broker: '미래에셋증권', opinion: '중립', published_at: '2026-11-20' }],
      counts: { 비중확대: 0, 중립: 1, 비중축소: 0 },
    },
  ],
}
