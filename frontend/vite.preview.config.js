// 관리자 웹 문항 미리보기 빌드 (npm run build:preview)
// - 입력: preview/index.html → src/preview/main.jsx (회원 앱 문항 컴포넌트를 그대로 사용)
// - 출력: admin/question_preview/ (관리자 웹이 Streamlit 커스텀 컴포넌트로 제공). 빌드 결과라 저장소에 올리지 않음
//   - Streamlit 컴포넌트는 폴더의 index.html을 열므로 root를 preview/로 둠
// - base './': Streamlit이 컴포넌트를 하위 경로에서 제공하므로 상대 경로로 파일을 불러옴
// - PWA(서비스 워커)와 public/ 정적 파일은 넣지 않음
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  root: fileURLToPath(new URL('./preview', import.meta.url)),
  plugins: [react()],
  base: './',
  publicDir: false,
  build: {
    outDir: fileURLToPath(new URL('../admin/question_preview', import.meta.url)),
    emptyOutDir: true,
  },
})
