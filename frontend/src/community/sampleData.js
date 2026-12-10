// 커뮤니티 탭 애널리스트 의견 예시 데이터 (개발 모드)
// - 개발 DB에 수집된 의견이 없을 때만 사용, 화면에 "예시" 표시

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
