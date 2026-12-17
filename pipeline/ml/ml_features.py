'''커뮤니티 머신러닝 1차 필터 입력 만들기 (학습 pipeline/ml/train_community.py와 서비스 점수 계산이 같은 규칙을 씀)

- 입력 글: 글이면 제목 + 줄바꿈 + 본문, 댓글이면 본문 (종목명은 넣지 않음)
- PhraseCounter: 투자 권유·홍보 표현 수 (shared/community_ml_phrases.json)
  - 공백·점·특수문자를 지운 글에서 공백을 지운 표현을 찾음 ("탑 승 하 세 요"도 "탑승하세요"로 셈)
  - 금칙어가 아님. 머신러닝 입력 특징으로만 사용
'''
import json
import re
from pathlib import Path

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

PHRASES_PATH = Path(__file__).resolve().parents[2] / 'shared' / 'community_ml_phrases.json'
NOISE = re.compile(r'[\s.·*#_\-~!?,]+')  # 표현 사이에 끼워 넣는 공백·특수문자


def model_text(title, body):
    '''모델 입력 문자열 (글은 제목 + 본문, 댓글은 본문)'''
    return f'{title}\n{body}' if title else body


def compact(text):
    return NOISE.sub('', text).lower()


class NBWeighter(BaseEstimator, TransformerMixin):
    '''NB-SVM용 가중치: 열마다 나이브 베이즈 로그 비율 r을 곱함 (Wang & Manning 2012)

    - r = log((p / |p|) / (q / |q|)), p·q는 문제 글·정상 글에서 그 열 값의 합 + alpha
    - r > 0이면 문제 글 쪽에 치우친 조각, r < 0이면 정상 글 쪽
    '''

    def __init__(self, alpha=1.0):
        self.alpha = alpha

    def fit(self, X, y):
        y = np.asarray(y)
        p = self.alpha + np.asarray(X[y == 1].sum(axis=0)).ravel()
        q = self.alpha + np.asarray(X[y == 0].sum(axis=0)).ravel()
        self.r_ = np.log((p / p.sum()) / (q / q.sum()))
        return self

    def transform(self, X):
        return X.multiply(self.r_).tocsr()


class PhraseCounter(BaseEstimator, TransformerMixin):
    '''글마다 [권유 표현 수, 홍보 표현 수] (학습할 값이 없는 변환)'''

    def __init__(self, phrases_path=None):
        self.phrases_path = phrases_path

    def fit(self, texts, y=None):
        data = json.loads(Path(self.phrases_path or PHRASES_PATH).read_text(encoding='utf-8'))
        self.groups_ = [[compact(p) for p in data[k]] for k in ('advice', 'spam')]
        return self

    def transform(self, texts):
        rows = []
        for text in texts:
            c = compact(text)
            rows.append([sum(c.count(p) for p in group) for group in self.groups_])
        return np.array(rows, dtype=float)
