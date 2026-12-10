'''public_docs 벡터 검색 인덱스(HNSW) 재생성 (챗봇 검색 재현율 복구)

- 증상: 공시 청크가 약 25만 개로 늘어난 뒤 인덱스 검색이 관련 문서를 찾지 못함
  - 예: "불공정거래 신고 포상금" 질문에서 정확 검색 상위 5개는 보도자료(유사도 0.60 이상), 인덱스 검색 상위 5개는 무관한 공시(0.54 이하)
  - hnsw.ef_search를 1,000으로 올려도 같아, 탐색 폭이 아닌 인덱스 그래프 문제로 판단
- 조치: 같은 정의로 인덱스를 다시 만듦 (정의·열 변경 없음)
  - 로컬 DB 시험: 재생성 후 정확 검색과 상위 5개 일치 25개 중 23개, 약 13분
- CONCURRENTLY: 재생성 중에도 기존 인덱스로 검색 가능. 트랜잭션 안에서 실행할 수 없어 autocommit_block 사용
  - 작업 중 인덱스 크기(약 2.3GB)만큼 디스크 공간이 추가로 필요
  - 이전 실패로 남은 미완성 인덱스(_ccnew)가 있으면 먼저 지움
- 메모리: maintenance_work_mem 1GB, 병렬 빌드 끔 (Docker 공유 메모리 한도로 병렬 빌드가 실패한 사례가 있어). 이 접속에만 적용
- PostgreSQL이 아닌 DB(테스트용 SQLite 등)에서는 아무것도 하지 않음
- 0013(로그인 시도 기록)의 다음 리비전, Issue #317
'''
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None

INDEX = 'idx_public_docs_embedding'
# 다른 마이그레이션처럼 SQL 문자열로 둠 (스키마 문서 대조 테스트가 UPGRADE를 문자열로 읽음)
UPGRADE = f'''
SET maintenance_work_mem = '1GB';
SET max_parallel_maintenance_workers = 0;
DROP INDEX CONCURRENTLY IF EXISTS {INDEX}_ccnew;
REINDEX INDEX CONCURRENTLY {INDEX};
RESET maintenance_work_mem;
RESET max_parallel_maintenance_workers;
'''


def upgrade():
    if op.get_context().dialect.name != 'postgresql':
        return
    # CONCURRENTLY는 여러 문장을 한 번에 보내면 트랜잭션으로 묶여 실패해 한 문장씩 실행
    with op.get_context().autocommit_block():
        for sql in filter(None, (s.strip() for s in UPGRADE.split(';'))):
            op.execute(sql)


def downgrade():
    '''인덱스 정의는 바뀌지 않아 되돌릴 것 없음'''
