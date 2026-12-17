'''테스트 공통 설정: 메모리 SQLite로 앱을 띄우고 요청마다 같은 DB를 사용'''

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.db import Base, get_db
from app.main import app
from app.ml_filter import MLUnavailable, load_model
from app.moderation import get_moderation_llm
from app.payments import MockPaymentProvider, get_payment_provider
from app.store import catalog


@pytest.fixture(autouse=True)
def no_ml_model(monkeypatch):
    '''로컬 ml/models 파일과 관계없이 머신러닝 1차 필터 없음(모두 LLM 판별)으로 시작. 필터 테스트는 가짜 모델로 교체'''
    load_model.cache_clear()
    monkeypatch.setattr('app.ml_filter.load_model', lambda: MLUnavailable('test'))
    yield
    load_model.cache_clear()


@pytest.fixture
def db_session():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    catalog.sync_store_items(db)
    yield factory
    db.close()
    engine.dispose()


@pytest.fixture
def client(db_session):
    def _get_db():
        db = db_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_payment_provider] = MockPaymentProvider
    app.dependency_overrides[get_moderation_llm] = lambda: None  # 실제 LLM 호출 금지. 판별 테스트는 가짜 LLM으로 교체
    with_header = TestClient(app, headers={'X-Dev-User': 'tester'})
    yield with_header
    app.dependency_overrides.clear()


def user_id_of(client, db_session) -> int:
    '''헤더 사용자(tester)를 만들고 user_id 반환'''
    client.get('/api/me/wallet')
    from sqlalchemy import select
    from app.models import User
    with db_session() as db:
        return db.scalar(select(User.user_id).where(User.nickname == 'tester'))
