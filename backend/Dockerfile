# 스톡냥이 backend (FastAPI)
# - docker-compose.yml의 backend 서비스(profile app)에서 빌드. 빌드 컨텍스트는 저장소 루트 (.dockerignore로 .env·data 제외)
# - backend가 저장소 루트의 shared/(스토어 목록, 커뮤니티 금칙어)를 읽으므로 /app/backend, /app/shared 구조 유지 (app/config.py의 REPO_ROOT)
# - 키(.env)는 이미지에 넣지 않고 compose의 env_file로 실행 때 전달
# - 포트 8000은 compose 내부망에만 노출. 외부 요청은 frontend(nginx)의 /api를 거쳐 들어옴
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 TZ=Asia/Seoul
WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY shared /app/shared

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
