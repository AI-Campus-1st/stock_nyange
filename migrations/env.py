'''Alembic 실행 환경

- DB 주소: 환경변수 DATABASE_URL, 없으면 .env의 POSTGRES_* 값으로 구성 (backend/app/config.py와 같은 규칙)
- POSTGRES_HOST가 Compose 내부 이름 `db`인데 호스트(팀원 PC)에서 실행해 이름을 찾지 못하면 127.0.0.1로 접속
  - `localhost`도 127.0.0.1로 바꿈. Windows에서 localhost는 IPv6(::1)를 먼저 시도하는데, compose가 DB 포트를 127.0.0.1에만 열어 두어 접속이 오래 멈춤
- 스키마는 SQL로 관리하므로 autogenerate(모델 비교 자동 생성)는 쓰지 않고 마이그레이션을 직접 작성
- 저장소 루트의 alembic.ini는 Windows에서 시스템 인코딩(cp949)으로 읽히므로 영문(ASCII)만 사용
'''
import os
import socket
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')  # 이미 설정된 환경변수가 우선

config = context.config


def resolvable(host):
    try:
        socket.gethostbyname(host)
        return True
    except OSError:
        return False


def database_url():
    url = os.getenv('DATABASE_URL')
    if url:
        return url
    host = os.getenv('POSTGRES_HOST') or 'localhost'
    if host == 'localhost' or (host == 'db' and not resolvable(host)):
        host = '127.0.0.1'
    user = os.getenv('POSTGRES_USER', '')
    password = os.getenv('POSTGRES_PASSWORD', '')
    port = os.getenv('POSTGRES_PORT') or '5432'
    name = os.getenv('POSTGRES_DB') or 'finance'
    return f'postgresql+psycopg://{user}:{password}@{host}:{port}/{name}'


def run_offline():
    '''DB에 접속하지 않고 실행할 SQL만 출력 (`alembic upgrade head --sql`)'''
    context.configure(url=database_url(), literal_binds=True, dialect_opts={'paramstyle': 'named'})
    with context.begin_transaction():
        context.run_migrations()


def run_online():
    # 접속이 안 될 때 무한 대기하지 않도록 10초 제한
    engine = create_engine(database_url(), poolclass=pool.NullPool, connect_args={'connect_timeout': 10})
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
