// 하단 탭·버튼 아이콘 (선 아이콘, 글자색을 따라감)
const base = {
  width: 24,
  height: 24,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
}

// 오른쪽 꺾쇠: 누르면 이동하는 행, 접고 펼치는 제목 (방향은 CSS로 돌림)
export function IconChevron(props) {
  return (
    <svg {...base} {...props}>
      <path d="M9 5l7 7-7 7" />
    </svg>
  )
}

export function IconHome(props) {
  return (
    <svg {...base} {...props}>
      <path d="M3 11.5L12 4l9 7.5" />
      <path d="M5.5 9.5V20h13V9.5" />
      <path d="M10 20v-5.5h4V20" />
    </svg>
  )
}

export function IconLearn(props) {
  return (
    <svg {...base} {...props}>
      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z" />
      <path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5" />
    </svg>
  )
}

export function IconWords(props) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="4" width="14" height="17" rx="2" />
      <path d="M7 4V2.5M7 9h6M7 13h6M7 17h3" />
      <path d="M17 7h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-2" />
    </svg>
  )
}

export function IconChallenge(props) {
  return (
    <svg {...base} {...props}>
      <path d="M8 21h8M12 17v4" />
      <path d="M7 4h10v5a5 5 0 0 1-10 0z" />
      <path d="M17 6h3v1a3 3 0 0 1-3 3M7 6H4v1a3 3 0 0 0 3 3" />
    </svg>
  )
}

// 비밀번호 보기·숨기기
export function IconEye(props) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  )
}

export function IconEyeOff(props) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="3" />
      <path d="M4 4l16 16" />
    </svg>
  )
}

export function IconProfile(props) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21a8 8 0 0 1 16 0" />
    </svg>
  )
}

export function IconCommunity(props) {
  return (
    <svg {...base} {...props}>
      {/* 말풍선 2개가 겹친 모양: 앞 말풍선(왼쪽 아래) + 뒤 말풍선(오른쪽 위) */}
      <path d="M3 6a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H8l-4 3v-3.3A2 2 0 0 1 3 12z" />
      <path d="M16 8h3a2 2 0 0 1 2 2v6a2 2 0 0 1-1 1.7V21l-4-3h-5a2 2 0 0 1-2-2v-2" />
    </svg>
  )
}

export function IconLock(props) {
  return (
    <svg {...base} width={14} height={14} {...props}>
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </svg>
  )
}

export function IconChat(props) {
  return (
    <svg {...base} {...props}>
      {/* 말풍선: 중심 (12, 12), 반지름 9인 원 + 왼쪽 아래 꼬리. 점 3개도 같은 중심에 맞춤 */}
      <path d="M7.9 20A9 9 0 1 0 4 16.1L2.5 21.5z" />
      <path d="M8 12h.01M12 12h.01M16 12h.01" strokeWidth={2.6} />
    </svg>
  )
}

export function IconSettings(props) {
  return (
    <svg {...base} {...props}>
      {/* 톱니바퀴: 중심 (12, 12), 톱니 8개(바깥 반지름 10, 안쪽 7.4) + 가운데 구멍 */}
      <path d="M10.59 2.1L13.41 2.1L13.84 4.83L15.77 5.63L18 4L20 6L18.37 8.23L19.17 10.16L21.9 10.59L21.9 13.41L19.17 13.84L18.37 15.77L20 18L18 20L15.77 18.37L13.84 19.17L13.41 21.9L10.59 21.9L10.16 19.17L8.23 18.37L6 20L4 18L5.63 15.77L4.83 13.84L2.1 13.41L2.1 10.59L4.83 10.16L5.63 8.23L4 6L6 4L8.23 5.63L10.16 4.83Z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  )
}

export function IconClose(props) {
  return (
    <svg {...base} {...props}>
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  )
}

// 검색 칸 앞 돋보기
export function IconSearch(props) {
  return (
    <svg {...base} {...props}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="M16 16l4.5 4.5" />
    </svg>
  )
}

// 카드 오른쪽 아래 이동 화살표
export function IconArrow(props) {
  return (
    <svg {...base} {...props}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  )
}

// 도전 목록: 자료 세트(글이 있는 문서)
export function IconDoc(props) {
  return (
    <svg {...base} {...props}>
      <path d="M6 3h8l4 4v14H6z" />
      <path d="M9 11h6M9 15h6" />
    </svg>
  )
}

// 도전 목록: 실데이터 유형(꺾은선 차트)
export function IconChart(props) {
  return (
    <svg {...base} {...props}>
      <path d="M4 4v16h16" />
      <path d="M8 15l3.5-4 3 2.5L20 7" />
    </svg>
  )
}
