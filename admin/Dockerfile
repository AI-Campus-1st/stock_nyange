# 스톡냥이 관리자 웹 (Streamlit)
# - docker-compose.yml의 admin 서비스(profile admin)에서 빌드
# - 컨테이너 안에서는 8501 포트, 호스트에는 .env의 ADMIN_BIND:ADMIN_PORT(기본 127.0.0.1:8502)로 연결
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY admin_core ./admin_core
COPY views ./views
COPY app.py create_admin.py ./

RUN useradd --create-home appuser
USER appuser

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", \
     "--browser.gatherUsageStats=false", "--server.enableXsrfProtection=true"]
