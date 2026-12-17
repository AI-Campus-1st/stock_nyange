# 스톡냥이 frontend (React 빌드 결과 + nginx)
# - docker-compose.yml의 frontend 서비스(profile app)에서 빌드. 화면 코드가 저장소 루트의 shared/ JSON을 읽으므로 빌드 컨텍스트는 저장소 루트
# - 1단계에서 Vite로 정적 파일(PWA 매니페스트·서비스 워커 포함) 생성, 2단계에서 nginx로 제공
# - /api 요청은 nginx가 backend:8000으로 전달 (frontend/nginx.conf)

# 1단계: React 빌드 (/src/frontend/dist)
FROM node:22-slim AS build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY shared /src/shared
RUN npm run build

# 2단계: nginx
FROM nginx:1.27-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/frontend/dist /usr/share/nginx/html

EXPOSE 80
