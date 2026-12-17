// 계정 입력 규칙과 오류 문구 (screen_spec 14절 POP-01·POP-08·POP-11)
// - 화면에서 먼저 검사해 바로 안내하고, 서버도 같은 규칙으로 다시 검사 (화면 검사는 편의용)

// 닉네임: 한글(완성형)·영문·숫자·밑줄(_) 2~20자. 밑줄만으로는 불가, 공백·다른 특수문자 불가
// - 정규식 ^...$: 문자열 처음부터 끝까지 전부 [] 안의 문자여야 함, {2,20}: 2~20번 반복
// - (?=.*[...]): 글자를 소비하지 않고 밑줄 아닌 글자가 1자 이상 있는지만 확인 (전방 탐색)
const NICKNAME_RE = /^(?=.*[가-힣A-Za-z0-9])[가-힣A-Za-z0-9_]{2,20}$/

export const PASSWORD_MIN = 8
export const PASSWORD_MAX = 64
export const NICKNAME_MAX = 20

export const MSG = {
  nicknameRule: '닉네임은 한글·영문·숫자·밑줄(_) 2~20자로 정해 주세요',
  passwordRule: '비밀번호는 8~64자로 정해 주세요',
  passwordMismatch: '비밀번호 확인이 일치하지 않아요',
  sameAsTemp: '임시 비밀번호와 다른 비밀번호로 정해 주세요',
  sameAsCurrent: '현재 비밀번호와 다른 비밀번호로 정해 주세요',
}

export function isValidNickname(nickname) {
  return NICKNAME_RE.test(nickname)
}

export function isValidPassword(password) {
  return password.length >= PASSWORD_MIN && password.length <= PASSWORD_MAX
}

// 새 비밀번호 + 확인 검사 (가입·POP-08·POP-11 공통). 문제가 없으면 null
// - previous: 바꾸기 전 비밀번호(임시 또는 현재). 같은 값이면 previousMsg 반환
export function checkNewPassword(password, confirm, previous, previousMsg) {
  if (!isValidPassword(password)) return MSG.passwordRule
  if (password !== confirm) return MSG.passwordMismatch
  if (previous != null && password === previous) return previousMsg
  return null
}
