'''환경변수 기반 설정

- 값은 `.env`(커밋 금지) 또는 실행 환경의 환경변수에서 읽음
- DATABASE_URL이 없으면 POSTGRES_* 값으로 PostgreSQL 주소 구성
'''

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_env: str              # development / production
    database_url: str
    auth_mode: str            # dev: 개발용 헤더 인증, session: 세션 인증(F-03 구현 후)
    payment_provider: str     # mock: 개발용 모의 결제
    create_tables: bool       # 개발용 SQLite 등에서 시작 시 테이블 자동 생성
    store_catalog_path: Path


def _database_url() -> str:
    url = os.getenv('DATABASE_URL')
    if url:
        return url
    user = os.getenv('POSTGRES_USER', '')
    password = os.getenv('POSTGRES_PASSWORD', '')
    host = os.getenv('POSTGRES_HOST', 'db')
    port = os.getenv('POSTGRES_PORT', '5432')
    name = os.getenv('POSTGRES_DB', 'finance')
    return f'postgresql+psycopg://{user}:{password}@{host}:{port}/{name}'


@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_env=os.getenv('APP_ENV', 'development'),
        database_url=_database_url(),
        auth_mode=os.getenv('AUTH_MODE', 'dev'),
        payment_provider=os.getenv('PAYMENT_PROVIDER', 'mock'),
        create_tables=os.getenv('CREATE_TABLES', 'false').lower() == 'true',
        store_catalog_path=Path(os.getenv('STORE_CATALOG_PATH', REPO_ROOT / 'shared' / 'store_items.json')),
    )
