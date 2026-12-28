// 개발 서버: /api 요청을 FastAPI(8000)로 전달, 저장소 루트의 shared/ JSON 읽기 허용
// PWA(F-45): Web App Manifest와 서비스 워커를 vite-plugin-pwa로 생성
// - 서비스 워커는 앱 틀·정적 파일(빌드 결과)만 미리 캐시
// - /api 응답은 캐시하지 않음 (학습 기록·채점은 항상 서버 기준)
// - 새 버전 배포 시 서비스 워커 자동 갱신(autoUpdate)
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icons/apple-touch-icon.png', 'icons/mascot_face.webp', 'mascot/mascot_full.webp'],
      manifest: {
        name: '스톡냥이',
        short_name: '스톡냥이',
        description: '주식 초보를 위한 하루 5단어 주식 공부',
        lang: 'ko',
        start_url: '/home',
        scope: '/',
        display: 'standalone',
        // 색 체계는 흰 바탕 + 와인색 (styles.css). 상태 바·시작 화면도 앱 바탕(--canvas)과 같은 흰색
        background_color: '#ffffff',
        theme_color: '#ffffff',
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,webp,png,svg}'],
        // 꾸미기 아이템 그림은 스토어·프로필에서 필요할 때만 내려받음 (첫 설치 용량을 늘리지 않게 제외)
        globIgnores: ['**/mascot/items/**'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//],
        runtimeCaching: [],
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: { '/api': 'http://localhost:8000' },
    fs: { allow: ['..'] },
  },
})
