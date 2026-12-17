'''환경변수 기반 설정

- 값은 `.env`(커밋 금지) 또는 실행 환경의 환경변수에서 읽음
- DATABASE_URL이 없으면 POSTGRES_* 값으로 PostgreSQL 주소 구성
'''

import ipaddress
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_env: str              # development / production
    database_url: str
    auth_mode: str            # dev: 개발용 헤더 인증(헤더가 없으면 세션 쿠키), session: 세션 쿠키 인증만
    allowed_origins: frozenset[str]  # 변경 요청(POST 등)을 허용할 화면 주소 (요청 위조 방어, app/auth.py)
    trusted_proxies: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]  # X-Forwarded-For를 믿을 프록시 (app/accounts.py)
    payment_provider: str     # mock: 개발용 모의 결제
    create_tables: bool       # 개발용 SQLite 등에서 시작 시 테이블 자동 생성
    store_catalog_path: Path
    openai_api_key: str       # 챗봇 답변·질문 임베딩 (비어 있으면 챗봇은 503)
    llm_chat_model: str       # 챗봇 답변 모델 (예: gpt-6-luna)
    embed_model: str          # 질문 임베딩 모델. public_docs 적재 모델과 같아야 함
    llm_daily_limit: int      # 회원별 하루 챗봇 요청 수
    llm_timeout_seconds: float
    moderation_timeout_seconds: float  # 커뮤니티 글·댓글 판별 (넘으면 pending으로 게시, 다음 DB 스캔에서 재판별)
    rag_min_score: float      # 근거로 인정하는 최소 코사인 유사도 (0~1)
    community_ml_model_path: Path     # 커뮤니티 머신러닝 1차 필터 모델 (app/ml_filter.py, 없으면 모두 LLM 판별)
    community_ml_random_rate: float   # 기준선 아래 글 중 LLM 판별로 보낼 무작위 비율 (0~1)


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


def _allowed_origins() -> frozenset[str]:
    '''ALLOWED_ORIGINS(쉼표 구분). 비우면 개발 환경에서만 Vite 개발 서버 주소 허용'''
    raw = os.getenv('ALLOWED_ORIGINS', '')
    if not raw and os.getenv('APP_ENV', 'development') != 'production':
        raw = 'http://localhost:5173,http://127.0.0.1:5173'
    return frozenset(o.strip().rstrip('/') for o in raw.split(',') if o.strip())


def _trusted_proxies() -> tuple:
    '''TRUSTED_PROXIES(쉼표 구분 IP 또는 CIDR, 예: 172.18.0.0/16). 비우면 프록시를 믿지 않음

    - 형식이 틀리면 시작 시 ValueError (잘못된 값으로 조용히 동작하지 않도록)
    '''
    raw = os.getenv('TRUSTED_PROXIES', '')
    return tuple(ipaddress.ip_network(p.strip(), strict=False) for p in raw.split(',') if p.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_env=os.getenv('APP_ENV', 'development'),
        database_url=_database_url(),
        auth_mode=os.getenv('AUTH_MODE', 'dev'),
        allowed_origins=_allowed_origins(),
        trusted_proxies=_trusted_proxies(),
        payment_provider=os.getenv('PAYMENT_PROVIDER', 'mock'),
        create_tables=os.getenv('CREATE_TABLES', 'false').lower() == 'true',
        store_catalog_path=Path(os.getenv('STORE_CATALOG_PATH', REPO_ROOT / 'shared' / 'store_items.json')),
        openai_api_key=os.getenv('OPENAI_API_KEY', ''),
        llm_chat_model=os.getenv('LLM_CHAT_MODEL', ''),
        embed_model=os.getenv('RAG_EMBED_MODEL', 'text-embedding-3-small'),
        llm_daily_limit=int(os.getenv('LLM_DAILY_REQUEST_LIMIT', '20')),
        llm_timeout_seconds=float(os.getenv('LLM_TIMEOUT_SECONDS', '30')),
        moderation_timeout_seconds=float(os.getenv('LLM_MODERATION_TIMEOUT_SECONDS', '5')),
        rag_min_score=float(os.getenv('RAG_MIN_SCORE', '0.35')),
        community_ml_model_path=Path(os.getenv('COMMUNITY_ML_MODEL_PATH')  # 비워 두면 기본 경로
                                     or REPO_ROOT / 'ml' / 'models' / 'community_filter.joblib'),
        community_ml_random_rate=float(os.getenv('COMMUNITY_ML_RANDOM_RATE', '0.05')),
    )
