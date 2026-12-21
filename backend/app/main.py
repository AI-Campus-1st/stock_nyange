'''FastAPI 진입점

- 실행: backend 폴더에서 `uvicorn app.main:app --reload`
- 시작 시 스토어 카탈로그(shared/store_items.json)를 DB에 동기화
'''

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  (테이블 메타데이터 등록)
from app.analyst import router as analyst_router
from app.accounts import router as accounts_router
from app.auth import register_origin_check
from app.bug_reports import router as bug_reports_router
from app.challenge import router as challenge_router
from app.community import router as community_router
from app.leaderboard import router as leaderboard_router
from app.news import router as news_router
from app.sectors import router as sectors_router
from app.chat.router import router as chat_router
from app.config import get_settings
from app.data_status import router as data_status_router
from app.db import Base, get_db, get_engine
from app.errors import register_error_handlers
from app.glossary import router as glossary_router
from app.interest import router as interest_router
from app.learn import router as learn_router
from app.lessons import router as lessons_router
from app.words import router as words_router
from app.profile import router as profile_router
from app.peers import router as peers_router
from app.rewards import router as rewards_router
from app.store import catalog
from app.store.router import router as store_router
from app.trial import router as trial_router
from app.watchlist import router as watchlist_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    engine = get_engine()
    if get_settings().create_tables:
        Base.metadata.create_all(engine)
    db = next(get_db())
    try:
        catalog.sync_store_items(db)
    finally:
        db.close()
    yield


app = FastAPI(title='스톡냥이 API', lifespan=lifespan)
register_error_handlers(app)
register_origin_check(app)
app.include_router(store_router)
app.include_router(chat_router)
app.include_router(data_status_router)
app.include_router(analyst_router)
app.include_router(interest_router)
app.include_router(learn_router)
app.include_router(lessons_router)
app.include_router(words_router)
app.include_router(profile_router)
app.include_router(rewards_router)
app.include_router(glossary_router)
app.include_router(peers_router)
app.include_router(watchlist_router)
app.include_router(bug_reports_router)
app.include_router(accounts_router)
app.include_router(trial_router)
app.include_router(challenge_router)
app.include_router(community_router)
app.include_router(leaderboard_router)
app.include_router(news_router)
app.include_router(sectors_router)


@app.get('/api/health')
def health():
    return {'status': 'ok'}
