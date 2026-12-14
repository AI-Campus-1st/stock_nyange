# 스톡냥이 관리자 웹 (Streamlit)
# - docker-compose.yml의 admin 서비스(profile admin)에서 빌드. 문항 미리보기가 frontend 코드를 쓰므로 빌드 컨텍스트는 저장소 루트
# - 컨테이너 안에서는 8501 포트, 호스트에는 .env의 ADMIN_BIND:ADMIN_PORT(기본 127.0.0.1:8502)로 연결

# 1단계: 문제은행 문항 미리보기 빌드 (frontend/vite.preview.config.js → /src/admin/question_preview)
FROM node:22-slim AS preview
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build:preview

# 2단계: 관리자 웹
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY admin/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY admin/admin_core ./admin_core
COPY admin/views ./views
COPY admin/app.py admin/create_admin.py ./
COPY --from=preview /src/admin/question_preview ./question_preview

RUN useradd --create-home appuser
USER appuser

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", \
     "--browser.gatherUsageStats=false", "--server.enableXsrfProtection=true"]
