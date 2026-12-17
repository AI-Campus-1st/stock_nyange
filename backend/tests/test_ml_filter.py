'''커뮤니티 머신러닝 1차 필터 테스트 (F-49, app/ml_filter.py): 경로 결정, 판별 기록, 실패 시 LLM 판별'''

from types import SimpleNamespace

import joblib
import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sqlalchemy import select

from app import ml_filter
from app.ml_filter import MLUnavailable, load_model as real_load_model
from app.models import CommunityModeration
from app.moderation import rules
from tests.test_community import OTHER, FakeModerator, age, board, use, write  # noqa: F401 (board는 fixture)

THRESHOLD = 0.5


class FakeModel:
    '''문장에 '사세요'가 있으면 0.9, '오류'가 있으면 예외, 그 밖은 0.1. 받은 입력을 기록'''

    def __init__(self):
        self.inputs = []

    def predict_proba(self, texts):
        self.inputs.extend(texts)
        if '오류' in texts[0]:
            raise ValueError('broken')
        score = 0.9 if '사세요' in texts[0] else 0.1
        return np.array([[1 - score, score]])


@pytest.fixture
def fake_model(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr('app.ml_filter.load_model',
                        lambda: {'model': model, 'threshold': THRESHOLD, 'version': 'cf-test'})
    return model


def draws(monkeypatch, *values):
    '''무작위 확인 추첨값을 차례로 지정 (기본 비율 0.05보다 작으면 LLM 판별)'''
    seq = list(values)
    monkeypatch.setattr('app.ml_filter.random.random', lambda: seq.pop(0))


def ml_rows(db_session):
    with db_session() as db:
        return [(m.method, m.verdict, m.ml_route, m.ml_score, m.ml_threshold, m.ml_model_version, m.prompt_version)
                for m in db.scalars(select(CommunityModeration).order_by(CommunityModeration.moderation_id))]


def test_routes_and_records(board, db_session, fake_model, monkeypatch):
    '''기준선 아래는 LLM 없이 게시, 기준선 이상·무작위 확인은 LLM 판별, 금칙어는 머신러닝을 거치지 않음'''
    llm = FakeModerator('advice', 'spam')
    use(llm)
    draws(monkeypatch, 0.9, 0.01)
    version = rules().prompt_version

    skipped = write(board, 'PER 질문', '업종 평균은?').json()  # 0.1, 추첨 0.9 → LLM 없이 게시
    assert skipped['status'] == 'visible' and llm.calls == []
    assert fake_model.inputs == ['PER 질문\n업종 평균은?']  # 글은 제목 + 줄바꿈 + 본문

    age(db_session)
    sent = write(board, '추천', '지금 사세요').json()  # 0.9 → LLM 판별 (투자 권유는 게시)
    assert sent['status'] == 'visible' and len(llm.calls) == 1

    age(db_session)
    url = f"/api/community/posts/{skipped['post_id']}"
    sampled = board.post(f'{url}/comments', json={'body': '좋은 글이네요'}, headers=OTHER).json()  # 0.1, 추첨 0.01
    assert len(llm.calls) == 2 and fake_model.inputs[-1] == '좋은 글이네요'  # 댓글은 본문만
    assert sampled['status'] == 'visible'  # 홍보(held)는 작성자 본인에게 게시된 것처럼 보임

    age(db_session)
    assert write(board, '공부방', '무료 리딩방 오세요').status_code == 201  # 홍보 금칙어 → 머신러닝·LLM 없이 보류
    assert len(fake_model.inputs) == 3 and len(llm.calls) == 2

    assert ml_rows(db_session) == [
        ('ml', 'ok', 'skip', 0.1, THRESHOLD, 'cf-test', version),  # prompt_version을 남겨 DB 스캔이 다시 판별하지 않음
        ('llm', 'advice', 'llm', 0.9, THRESHOLD, 'cf-test', version),
        ('llm', 'spam', 'random', 0.1, THRESHOLD, 'cf-test', version),
        ('keyword', 'spam', None, None, None, None, None)]
    with db_session() as db:
        reason = db.scalars(select(CommunityModeration.reason).order_by(CommunityModeration.moderation_id)).first()
    assert reason == '머신러닝 점수 0.1000 < 기준선 0.5000'


def test_failure_sends_to_llm(board, db_session, monkeypatch):
    '''모델이 없거나 점수 계산이 실패하면 LLM 판별, LLM도 실패하면 pending'''
    use(FakeModerator('ok', 'fail', 'ok'))
    assert write(board, '질문', 'PER이 뭐예요?').json()['status'] == 'visible'  # 기본: 모델 없음 (conftest)
    age(db_session)
    assert write(board, '질문', '배당은?').json()['status'] == 'pending'

    model = FakeModel()
    monkeypatch.setattr('app.ml_filter.load_model', lambda: {'model': model, 'threshold': THRESHOLD, 'version': 'cf-test'})
    age(db_session)
    assert write(board, '질문', '오류 나는 글').json()['status'] == 'visible'
    assert [r[:6] for r in ml_rows(db_session)] == [
        ('llm', 'ok', 'error', None, None, None),
        ('keyword', 'pending', 'error', None, None, None),
        ('llm', 'ok', 'error', None, THRESHOLD, 'cf-test')]


def test_load_model(tmp_path, monkeypatch):
    '''저장된 파이프라인을 한 번만 불러오고, 파일이 없으면 MLUnavailable을 기억'''
    path = tmp_path / 'community_filter.joblib'
    monkeypatch.setattr(ml_filter, 'get_settings', lambda: SimpleNamespace(community_ml_model_path=path,
                                                                            community_ml_random_rate=0.05))
    real_load_model.cache_clear()
    assert isinstance(real_load_model(), MLUnavailable)  # 파일 없음

    pipe = Pipeline([('tfidf', TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 3))),
                     ('clf', LogisticRegression())]).fit(['지금 사세요 무조건', '공시 읽는 법', '목표가 보장 사세요', '배당 기준일'],
                                                          [1, 0, 1, 0])
    joblib.dump({'model': pipe, 'threshold': 0.4, 'version': 'cf-tmp'}, path)
    assert isinstance(real_load_model(), MLUnavailable)  # 실패도 캐시: 재시작 전까지 다시 읽지 않음
    real_load_model.cache_clear()
    loaded = real_load_model()
    assert loaded['version'] == 'cf-tmp' and loaded['threshold'] == 0.4
    assert real_load_model() is loaded
    monkeypatch.setattr('app.ml_filter.load_model', real_load_model)
    result = ml_filter.screen('무조건 사세요', title='추천', rand=lambda: 0.9)
    assert result.model_version == 'cf-tmp' and 0 <= result.score <= 1 and result.route in ('llm', 'skip')
    real_load_model.cache_clear()
