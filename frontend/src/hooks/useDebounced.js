// 입력이 멈추고 delay(ms)가 지난 뒤의 값만 돌려줌 (글자마다 서버에 요청하지 않도록)
// - 값이 바뀌면 타이머를 새로 시작하고, 그 전에 또 바뀌면 정리 함수가 이전 타이머를 취소
import { useEffect, useState } from 'react'

export default function useDebounced(value, delay) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(id)
  }, [value, delay])
  return debounced
}
