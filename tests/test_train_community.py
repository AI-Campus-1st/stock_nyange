'''커뮤니티 머신러닝 1차 필터 학습 테스트 (네트워크·DB 없음, 작은 가짜 데이터)'''
import importlib.util
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline' / 'ml'))
spec = importlib.util.spec_from_file_location('train_community', ROOT / 'pipeline' / 'ml' / 'train_community.py')
train = importlib.util.module_from_spec(spec)
spec.loader.exec_module(train)

from ml_features import NBWeighter, PhraseCounter, model_text  # noqa: E402


def test_threshold_is_highest_meeting_target_recall():
    y = np.array([1] * 20 + [0] * 5)
    scores = np.array([i / 20 for i in range(20, 0, -1)] + [0.99, 0.5, 0.1, 0.05, 0.0])
    t = train.threshold_at_recall(y, scores, 0.95)
    assert t == pytest.approx(0.1)  # 문제 글 20개 중 위에서 19번째 점수
    r = train.rates(y, scores, t, prevalence=0.1)
    assert r['recall'] == pytest.approx(0.95)
    assert r['fpr'] == pytest.approx(3 / 5)  # 0.99, 0.5, 0.1
    assert r['est_call_rate'] == pytest.approx(0.1 * 0.95 + 0.9 * 0.6)


def test_choose_prefers_logistic_regression_within_margin():
    res = lambda lr, svc, lgbm: {'lr': {'val': {'fpr': lr}}, 'svc': {'val': {'fpr': svc}}, 'lgbm': {'val': {'fpr': lgbm}}}
    assert train.choose(res(0.30, 0.29, 0.31)) == 'lr'  # 차이 0.01
    assert train.choose(res(0.30, 0.25, 0.27)) == 'svc'
    assert train.choose(res(0.20, 0.25, 0.27)) == 'lr'


def test_phrase_counter_counts_evasive_spacing():
    pc = PhraseCounter().fit([])
    out = pc.transform(['지금 사세요 탑 승 하 세 요', '오픈.톡 링크 클릭', '공시 공부 기록'])
    assert out.tolist() == [[2, 0], [0, 2], [0, 0]]


def test_nb_weighter_marks_problem_side_columns_positive():
    from scipy.sparse import csr_matrix
    X = csr_matrix(np.array([[1, 0], [1, 0], [0, 1], [0, 1]], dtype=float))
    y = np.array([1, 1, 0, 0])
    w = NBWeighter().fit(X, y)
    assert w.r_[0] > 0 > w.r_[1]  # 0번 열은 문제 글에만, 1번 열은 정상 글에만 나옴
    assert w.transform(X).toarray()[0, 0] == pytest.approx(w.r_[0])


def test_build_models_has_all_candidates():
    assert set(train.build_models()) == {'lr', 'svc', 'lgbm', 'rf', 'cnb', 'nbsvm', 'svc_cw'}


def test_model_text():
    assert model_text('제목', '본문') == '제목\n본문'
    assert model_text(None, '댓글') == '댓글'


def write_rows(path, rows):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')


def fake_rows(n, offset=0):
    good = ['배당 기준일이 언제인지 궁금해요', 'PER 공부 기록 남겨요', '공시에서 매출 비중을 찾아봤어요', '재무제표 읽는 법 정리']
    bad = ['지금 사세요 무조건 오른다', '오픈 톡 들어오면 급등주 공유', '목표가 확정 탑승하세요', '무료 리 딩 방 선착순']
    rows = []
    for i in range(n):
        is_bad = i % 2 == 0
        text = (bad if is_bad else good)[i % 4] + f' {i + offset}번째'
        rows.append({'title': None, 'body': text, 'verdict': 'advice' if is_bad else 'ok',
                     'keyword': 'spam' if i % 17 == 0 else None})
    return rows


def test_run_trains_selects_and_saves(tmp_path):
    data_dir, model_dir = tmp_path / 'data', tmp_path / 'models'
    data_dir.mkdir()
    write_rows(data_dir / 'train.jsonl', fake_rows(80))
    write_rows(data_dir / 'val.jsonl', fake_rows(40, offset=100))
    test = [{'text': '지금 사세요', 'label': 'advice', 'keyword': None},
            {'text': '배당 공부 기록', 'label': 'ok', 'keyword': None},
            {'text': '리딩방 오세요', 'label': 'spam', 'keyword': 'spam'}]
    # 트리 모델(lgbm, rf)은 SVD 300차원이 가짜 데이터의 열 수보다 많아 제외
    names = ('lr', 'svc', 'cnb', 'nbsvm', 'svc_cw')
    models = {name: m for name, m in train.build_models().items() if name in names}
    report = train.run(data_dir=data_dir, model_dir=model_dir, models=models, test=test)
    assert report['chosen'] in names and set(report['results']) == set(names)
    assert report['train'] == 80 - 5  # 금칙어에 걸린 글(0, 17, 34, 51, 68번째) 제외
    assert report['results']['lr']['val']['recall'] >= 0.95
    saved = joblib.load(model_dir / 'community_filter.joblib')
    assert '-' + report['chosen'] + '-r' in saved['version']
    assert saved['model'].predict_proba(['지금 사세요'])[0, 1] >= 0
    assert (data_dir / 'curve.png').exists()
    assert report['results']['lr']['test_ml_by_class'].keys() == {'advice', 'ok'}

    forced = train.run(data_dir=data_dir, model_dir=model_dir,
                       models={n: m for n, m in train.build_models().items() if n in ('lr', 'cnb')}, test=test, model='cnb')
    assert forced['chosen'] == 'cnb' and forced['by_rule'] in ('lr', 'cnb')
    assert joblib.load(model_dir / 'community_filter.joblib')['version'].endswith('-cnb-r99')
    with pytest.raises(ValueError):
        train.run(data_dir=data_dir, model_dir=model_dir, models={'lr': train.build_models()['lr']}, test=test, model='svc')
