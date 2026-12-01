// 개발 서버: /api 요청을 FastAPI(8000)로 전달, 저장소 루트의 shared/ JSON 읽기 허용
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://localhost:8000' },
    fs: { allow: ['..'] },
  },
})
