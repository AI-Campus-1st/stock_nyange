# 스톡냥이 데이터 파이프라인 (수집·적재·가공 배치)
# - docker-compose.yml의 pipeline 서비스(profile batch)에서 빌드. 빌드 컨텍스트는 저장소 루트 (.dockerignore로 data·.env 제외)
# - 수집 데이터(data/)와 키(.env)는 이미지에 넣지 않고 실행 때 연결 (compose volumes)
# - 서버(EC2)에서 cron으로 실행: pipeline/crontab.example
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 TZ=Asia/Seoul
WORKDIR /app

COPY pipeline/requirements.txt pipeline/requirements-nodeps.txt pipeline/
RUN pip install --no-cache-dir -r pipeline/requirements.txt \n    && pip install --no-cache-dir --no-deps -r pipeline/requirements-nodeps.txt

COPY pipeline ./pipeline
COPY shared ./shared

# 호스트의 data 폴더에 쓸 수 있도록 서버 기본 계정과 같은 UID 1000 사용
RUN useradd --create-home --uid 1000 appuser
USER appuser

CMD ["python", "pipeline/run_all.py", "--schedule", "daily"]
