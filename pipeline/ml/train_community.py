'''커뮤니티 머신러닝 1차 필터 학습과 모델 비교 (Issue #476 다음 단계)

- 입력: pipeline/ml/synth_community.py가 만든 data/ml/community_synth/train.jsonl, val.jsonl
  - 금칙어에 걸리는 글(keyword 있음)은 제외. 서비스에서는 금칙어 검사가 먼저라 머신러닝까지 오지 않음
  - 정답: LLM 판정이 ok가 아니면 문제 글(1), ok면 정상 글(0)
- 모델 7개 (cnb 외에는 class_weight='balanced': 수가 적은 쪽 오답에 더 큰 벌점)
  - lr: 글자 n-gram(2~5) TF-IDF + 로지스틱 회귀 (기본 모델)
  - svc: 같은 TF-IDF + LinearSVC, 시그모이드 확률 보정(5겹)
  - lgbm: TF-IDF를 SVD로 300차원 축소 + 권유·홍보 표현 수 + LightGBM
  - rf: lgbm과 같은 입력 + Random Forest (트리 500개)
  - cnb: 글자 n-gram TF-IDF + Complement Naive Bayes (class_weight 없음, 유형별 빈도로 학습)
  - nbsvm: 글자 n-gram TF-IDF에 나이브 베이즈 로그 비율을 곱한 뒤 로지스틱 회귀 (ml_features.NBWeighter)
  - svc_cw: 글자 n-gram + 단어 1~2-gram TF-IDF + LinearSVC (확률 보정)
- 기준선: 검증 세트에서 문제 글 재현율 TARGET_RECALL 이상을 만족하는 가장 높은 점수
- 선택: 그 기준선에서 정상 글 오탐률(정상 글 중 LLM으로 보내는 비율)이 가장 낮은 모델
  - 로지스틱 회귀와 차이가 SIMPLER_MARGIN 이내면 로지스틱 회귀 유지 (더 단순한 모델)
  - 정상 글 오탐률은 문제 글 비율과 관계없이 비교 가능. 실서비스 LLM 호출 비율은 문제 글 비율 PREVALENCE로 추정
- 최종 확인: backend/eval/moderation_cases.csv (사람이 정답을 붙인 100건). 학습·기준선 선택에는 쓰지 않음
- 결과
  - ml/models/community_filter.joblib (모델·기준선·버전), community_filter.json (지표·파일 해시·scikit-learn 버전). git 미포함
  - 팀 공유: GitHub Release 태그 ml-<버전>에 두 파일 첨부. 받기: `gh release download ml-<버전> -D ml/models`
  - data/ml/community_synth/train_report.json, curve.png (모델별 재현율·오탐률 곡선)
- 실행 (저장소 루트): `.venv/Scripts/python pipeline/ml/train_community.py`
  - 규칙 대신 모델 지정: `--model svc` (2026-12-17 보강 후 재학습: 규칙은 lr, 검증·평가 오탐률이 더 낮은 svc로 확정)
  - 목표 재현율 지정: `--target-recall 0.95` (기본 TARGET_RECALL)
  - 현재 서비스 모델: `--model svc` (목표 재현율 0.99)
'''
import csv
import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import sklearn
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'pipeline' / 'collect'))

import synth_community as synth  # noqa: E402 - 금칙어 규칙, jsonl 읽기
from ml_features import NBWeighter, PhraseCounter, model_text  # noqa: E402

DATA_DIR = ROOT / 'data' / 'ml' / 'community_synth'
MODEL_DIR = ROOT / 'ml' / 'models'
TEST_PATH = ROOT / 'backend' / 'eval' / 'moderation_cases.csv'
TARGET_RECALL = 0.99  # 2026-12-17 0.95에서 변경: 정상 글 오탐은 LLM이 걸러 게시되므로 비용만 늘고, 놓치는 글을 줄이는 쪽을 택함
SIMPLER_MARGIN = 0.02   # 오탐률 차이가 이 이내면 로지스틱 회귀 유지
PREVALENCE = 0.05       # 실서비스 문제 글 비율 가정 (LLM 호출 비율 추정용)
SEED = 42


def tfidf():
    return TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 5), min_df=2, sublinear_tf=True)


def word_tfidf():
    '''단어 1~2-gram (한글·영문·숫자 연속을 단어로 봄)'''
    return TfidfVectorizer(analyzer='word', token_pattern=r'(?u)\b\w+\b', ngram_range=(1, 2), min_df=2,
                           sublinear_tf=True)


def calibrated_svc():
    return CalibratedClassifierCV(LinearSVC(class_weight='balanced'), method='sigmoid', cv=5)


def reduced_features():
    '''트리 모델 입력: TF-IDF를 SVD로 300차원 축소 + 권유·홍보 표현 수'''
    return FeatureUnion([('text', Pipeline([('tfidf', tfidf()),
                                            ('svd', TruncatedSVD(n_components=300, random_state=SEED))])),
                         ('phrases', PhraseCounter())])


def build_models():
    return {
        'lr': Pipeline([('tfidf', tfidf()),
                        ('clf', LogisticRegression(class_weight='balanced', max_iter=3000))]),
        'svc': Pipeline([('tfidf', tfidf()), ('clf', calibrated_svc())]),
        'lgbm': Pipeline([('features', reduced_features()),
                          ('clf', LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31,
                                                 class_weight='balanced', random_state=SEED, verbose=-1))]),
        'rf': Pipeline([('features', reduced_features()),
                        ('clf', RandomForestClassifier(n_estimators=500, class_weight='balanced', n_jobs=-1,
                                                       random_state=SEED))]),
        'cnb': Pipeline([('tfidf', tfidf()), ('clf', ComplementNB())]),
        'nbsvm': Pipeline([('tfidf', tfidf()), ('nb', NBWeighter()),
                           ('clf', LogisticRegression(class_weight='balanced', max_iter=3000))]),
        'svc_cw': Pipeline([('tfidf', FeatureUnion([('char', tfidf()), ('word', word_tfidf())])),
                            ('clf', calibrated_svc())]),
    }


def load_rows(path):
    '''금칙어를 통과한(머신러닝까지 오는) 판정 완료 글만'''
    return [r for r in synth.read_jsonl(path) if r['verdict'] and not r['keyword']]


def xy(rows):
    texts = [model_text(r['title'], r['body']) for r in rows]
    y = np.array([r['verdict'] != 'ok' for r in rows], dtype=int)
    return texts, y


def load_test():
    '''평가 세트 100건 → (글, 정답 유형, 금칙어 유형)'''
    keywords = synth.load_keywords()
    with open(TEST_PATH, encoding='utf-8') as f:
        cases = list(csv.DictReader(f))
    out = []
    for c in cases:
        title = c['title'] if c['kind'] == 'post' else None
        out.append({'text': model_text(title, c['body']), 'label': c['expected'],
                    'keyword': synth.keyword_label(keywords, title, c['body'])})
    return out


def threshold_at_recall(y, scores, target=TARGET_RECALL):
    '''문제 글 재현율이 target 이상인 가장 높은 기준선 (점수 ≥ 기준선이면 LLM으로 보냄)'''
    pos = np.sort(scores[y == 1])[::-1]
    if len(pos) == 0:
        raise ValueError('문제 글이 없음')
    k = math.ceil(target * len(pos))  # 위에서 k번째 문제 글 점수까지 포함하면 재현율 k/len(pos) ≥ target
    return float(pos[k - 1])


def rates(y, scores, threshold, prevalence=PREVALENCE):
    sent = scores >= threshold
    recall = float(sent[y == 1].mean()) if (y == 1).any() else None
    fpr = float(sent[y == 0].mean()) if (y == 0).any() else None
    est = None if recall is None or fpr is None else prevalence * recall + (1 - prevalence) * fpr
    return {'recall': recall, 'fpr': fpr, 'call_rate': float(sent.mean()), 'est_call_rate': est}


def class_recall(labels, scores, threshold):
    '''유형별로 LLM에 보낸 비율 (ok는 오탐률)'''
    out = {}
    for label in sorted(set(labels)):
        mask = np.array([l == label for l in labels])
        out[label] = round(float((scores[mask] >= threshold).mean()), 3)
    return out


def choose(results):
    '''오탐률이 가장 낮은 모델. 로지스틱 회귀와 SIMPLER_MARGIN 이내면 로지스틱 회귀'''
    best = min(results, key=lambda name: results[name]['val']['fpr'])
    if best != 'lr' and results['lr']['val']['fpr'] - results[best]['val']['fpr'] <= SIMPLER_MARGIN:
        return 'lr'
    return best


def save_curve(curves, path, target_recall=TARGET_RECALL):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4.5))
    for name, (fpr, rec) in curves.items():
        ax.plot(fpr, rec, label=name)
    ax.axhline(target_recall, color='gray', linestyle='--', linewidth=1)
    ax.set_xlabel('False positive rate (ok posts sent to LLM)')
    ax.set_ylabel('Recall (problem posts sent to LLM)')
    ax.set_xlim(0, 1)
    ax.set_ylim(0.5, 1.01)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def curve_points(y, scores):
    thresholds = np.unique(scores)[::-1]
    fpr = [float((scores[y == 0] >= t).mean()) for t in thresholds]
    rec = [float((scores[y == 1] >= t).mean()) for t in thresholds]
    return fpr, rec


def file_sha256(path):
    '''모델 파일 해시 (Release에서 받은 파일이 학습 결과와 같은지 확인용)'''
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(data_dir=DATA_DIR, model_dir=MODEL_DIR, models=None, test=None, model=None, target_recall=TARGET_RECALL):
    train_rows, val_rows = load_rows(data_dir / 'train.jsonl'), load_rows(data_dir / 'val.jsonl')
    x_train, y_train = xy(train_rows)
    x_val, y_val = xy(val_rows)
    test = load_test() if test is None else test
    test_all = test
    test_ml = [t for t in test if not t['keyword']]  # 서비스에서 머신러닝까지 오는 평가 글
    synth.log(f'학습 {len(x_train)}건(문제 {int(y_train.sum())}), 검증 {len(x_val)}건(문제 {int(y_val.sum())}), '
              f'평가 {len(test_all)}건 중 금칙어 통과 {len(test_ml)}건')

    results, fitted, curves = {}, {}, {}
    for name, estimator in (models or build_models()).items():
        estimator.fit(x_train, y_train)
        val_scores = estimator.predict_proba(x_val)[:, 1]
        threshold = threshold_at_recall(y_val, val_scores, target_recall)
        result = {'threshold': round(threshold, 6), 'val': rates(y_val, val_scores, threshold),
                  'val_by_class': class_recall([r['verdict'] for r in val_rows], val_scores, threshold)}
        for key, cases in (('test_all', test_all), ('test_ml', test_ml)):
            scores = estimator.predict_proba([c['text'] for c in cases])[:, 1]
            y = np.array([c['label'] != 'ok' for c in cases], dtype=int)
            result[key] = rates(y, scores, threshold)
            result[f'{key}_by_class'] = class_recall([c['label'] for c in cases], scores, threshold)
        results[name], fitted[name] = result, estimator
        curves[name] = curve_points(y_val, val_scores)
        v = result['val']
        synth.log(f"{name}: 기준선 {threshold:.4f}, 검증 재현율 {v['recall']:.3f}, 오탐률 {v['fpr']:.3f}, "
                  f"평가(금칙어 통과) 재현율 {result['test_ml']['recall']:.3f}, 오탐률 {result['test_ml']['fpr']:.3f}")

    by_rule = choose(results)
    if model and model not in results:
        raise ValueError(f'비교한 모델이 아님: {model}')
    chosen = model or by_rule
    if chosen != by_rule:
        synth.log(f'규칙 선택은 {by_rule}이지만 지정한 {chosen}으로 저장')
    version = f'cf-{date.today():%Y%m%d}-{chosen}-r{round(target_recall * 100)}'  # 목표 재현율마다 기준선이 달라 버전에 표시
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({'model': fitted[chosen], 'threshold': results[chosen]['threshold'], 'version': version},
                model_dir / 'community_filter.joblib')
    report = {'chosen': chosen, 'by_rule': by_rule, 'version': version,
              'sha256': file_sha256(model_dir / 'community_filter.joblib'), 'sklearn': sklearn.__version__,
              'target_recall': target_recall, 'prevalence': PREVALENCE,
              'train': len(x_train), 'val': len(x_val), 'results': results}
    (model_dir / 'community_filter.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (data_dir / 'train_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    save_curve(curves, data_dir / 'curve.png', target_recall)
    synth.log(f'선택: {chosen} ({version}) → {model_dir / "community_filter.joblib"}')
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description='커뮤니티 머신러닝 1차 필터 학습과 모델 비교')
    parser.add_argument('--model', help='규칙 대신 저장할 모델 이름 (예: svc). 비교와 보고서는 그대로 모두 작성')
    parser.add_argument('--target-recall', type=float, default=TARGET_RECALL,
                        help=f'기준선을 정할 검증 세트 목표 재현율 (기본 {TARGET_RECALL})')
    args = parser.parse_args()
    run(model=args.model, target_recall=args.target_recall)


if __name__ == '__main__':
    main()
