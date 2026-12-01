// Backend API 호출
// - 세션 로그인(F-03) 구현 전까지 개발 모드 헤더(X-Dev-User)로 사용자 지정
// - 오류 응답 {"error": {"code", "message"}}를 Error로 바꿔 화면에서 message 표시

const DEV_USER_KEY = 'stocknyange.devUser'
const DEFAULT_DEV_USER = 'nyang_dev'

export function getDevUser() {
  try {
    return localStorage.getItem(DEV_USER_KEY) || DEFAULT_DEV_USER
  } catch {
    return DEFAULT_DEV_USER
  }
}

export function setDevUser(name) {
  try {
    localStorage.setItem(DEV_USER_KEY, name)
  } catch {
    // 저장소를 쓸 수 없는 환경이면 기본 사용자 유지
  }
}

async function request(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { 'Content-Type': 'application/json', 'X-Dev-User': getDevUser(), ...(options.headers || {}) },
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const error = new Error(body?.error?.message || '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요')
    error.code = body?.error?.code
    throw error
  }
  return body
}

export const api = {
  wallet: () => request('/api/me/wallet'),
  history: (limit = 50) => request(`/api/me/coin-history?limit=${limit}`),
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
}
