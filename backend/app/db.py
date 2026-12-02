'''DB 연결과 세션

- 요청마다 세션 하나를 열고 응답 후 닫음 (`get_db` 의존성)
- 테이블 정의의 기준은 `docs/schema.sql`. ORM 모델은 같은 구조를 유지
'''

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_session_factory: sessionmaker | None = None


def make_engine(url: str) -> Engine:
    '''SQLite는 스레드 검사를 끄고, 그 외는 연결 확인 옵션 사용'''
    if url.startswith('sqlite'):
        return create_engine(url, connect_args={'check_same_thread': False})
    return create_engine(url, pool_pre_ping=True)


def get_engine() -> Engine:
    global _engine, _session_factory
    if _engine is None:
        _engine = make_engine(get_settings().database_url)
        _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_db() -> Iterator[Session]:
    get_engine()
    db = _session_factory()
    try:
        yield db
    finally:
        db.close()
