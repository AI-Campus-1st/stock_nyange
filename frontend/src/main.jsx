import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './fonts/wanted-sans/wanted-sans.css' // 앱 글꼴. 글자 범위별로 나뉘어 화면에 쓰인 글자의 파일만 내려받음
import './styles.css'

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
