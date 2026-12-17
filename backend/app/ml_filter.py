'''커뮤니티 머신러닝 1차 필터 (F-49, docs/tech_spec.md 6-8)

- 금칙어를 통과한 글·댓글에 문제 글 점수(0~1)를 매겨 LLM 판별로 보낼지 정함. 게시 상태는 바꾸지 않음
  - 기준선 이상: LLM 판별 (route llm)
  - 기준선 아래: 무작위 COMMUNITY_ML_RANDOM_RATE(기본 5%)만 LLM 판별 (route random), 나머지는 바로 게시 (route skip)
  - 모델 파일이 없거나 계산 오류: 모두 LLM 판별 (route error)
- 모델 파일: COMMUNITY_ML_MODEL_PATH (기본 ml/models/community_filter.joblib, git 미포함)
  - 학습·저장은 pipeline/ml/train_community.py. 공유는 GitHub Release 첨부 파일 (태그 ml-<버전>)
  - 파일 내용: {'model': scikit-learn 파이프라인, 'threshold': 기준선, 'version': 모델 버전}
  - 처음 쓸 때 한 번 불러와 프로세스가 끝날 때까지 재사용. 파일을 바꾸면 backend 재시작
  - 불러오기 실패도 한 번만 시도하고 기억 (요청마다 파일을 다시 읽지 않음)
- 모델 입력: 글은 제목 + 줄바꿈 + 본문, 댓글은 본문 (pipeline/ml/ml_features.model_text와 같은 규칙, 종목명 제외)
'''

import logging
import random
from dataclasses import dataclass
from functools import lru_cache

from app.config import get_settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class MLResult:
    route: str                  # llm / random / skip / error
    score: float | None = None
    threshold: float | None = None
    model_version: str | None = None
    error: str | None = None

    @property
    def needs_llm(self) -> bool:
        return self.route != 'skip'


class MLUnavailable(Exception):
    pass


@lru_cache
def load_model() -> dict | MLUnavailable:
    '''모델 파일을 한 번만 불러옴. 실패하면 원인을 담은 MLUnavailable을 돌려줌 (예외를 캐시하려고 반환)'''
    path = get_settings().community_ml_model_path
    try:
        import joblib  # scikit-learn과 함께 설치. 없으면 실패로 처리
        artifact = joblib.load(path)
        model, threshold, version = artifact['model'], float(artifact['threshold']), str(artifact['version'])
    except Exception as exc:  # 파일 없음, 라이브러리 없음·버전 불일치, 형식 오류
        log.warning('커뮤니티 머신러닝 모델을 불러오지 못함 (%s): %s', path, exc)
        return MLUnavailable(f'{type(exc).__name__}: {exc}')
    log.info('커뮤니티 머신러닝 모델 %s, 기준선 %.4f', version, threshold)
    return {'model': model, 'threshold': threshold, 'version': version}


def model_text(body: str, title: str | None = None) -> str:
    return f'{title}\n{body}' if title else body


def screen(body: str, title: str | None = None, rand=None) -> MLResult:
    '''글(title 있음) 또는 댓글 1건의 경로 결정. 실패해도 예외 대신 route error'''
    loaded = load_model()
    if isinstance(loaded, MLUnavailable):
        return MLResult('error', error=str(loaded))
    try:
        score = float(loaded['model'].predict_proba([model_text(body, title)])[0, 1])
    except Exception as exc:
        log.warning('커뮤니티 머신러닝 점수 계산 실패: %s', exc)
        return MLResult('error', threshold=loaded['threshold'], model_version=loaded['version'],
                        error=f'{type(exc).__name__}: {exc}')
    if score >= loaded['threshold']:
        route = 'llm'
    else:
        draw = (rand or random.random)()  # 호출할 때 찾아 테스트에서 바꿀 수 있게 함
        route = 'random' if draw < get_settings().community_ml_random_rate else 'skip'
    return MLResult(route, round(score, 4), loaded['threshold'], loaded['version'])
