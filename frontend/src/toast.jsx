// 토스트: 화면 아래에 잠깐 떴다가 사라지는 짧은 안내 (React Context로 앱 전체에서 사용)
// - showToast('문구') 호출 시 3초 동안 표시, 새 문구가 오면 바로 교체
// - role="status": 화면 낭독기가 문구를 읽어 줌
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const ToastContext = createContext(null)
const DURATION_MS = 3000

export function ToastProvider({ children }) {
  // id: 같은 문구를 연달아 띄워도 타이머가 새로 시작되도록 구분하는 번호
  const [toast, setToast] = useState(null)

  const showToast = useCallback((message) => {
    setToast({ message, id: Date.now() })
  }, [])

  useEffect(() => {
    if (!toast) return undefined
    const timer = setTimeout(() => setToast(null), DURATION_MS)
    return () => clearTimeout(timer)
  }, [toast])

  const value = useMemo(() => ({ showToast }), [showToast])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-area" role="status" aria-live="polite">
        {toast && (
          <p key={toast.id} className="toast">
            {toast.message}
          </p>
        )}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  return useContext(ToastContext)
}
