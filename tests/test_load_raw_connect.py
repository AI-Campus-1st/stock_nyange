'''load_raw.py 접속 호스트 결정 테스트 (DB 접속 없이 db_host만 확인)'''
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'collect' / 'load_raw.py'
spec = importlib.util.spec_from_file_location('load_raw', MODULE_PATH)
lr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lr)


def test_localhost_and_empty_use_ipv4():
    assert lr.db_host('localhost') == '127.0.0.1'
    assert lr.db_host(None) == '127.0.0.1'
    assert lr.db_host('') == '127.0.0.1'


def test_compose_name_falls_back_when_unresolvable(monkeypatch):
    monkeypatch.setattr(lr, 'resolvable', lambda host: False)
    assert lr.db_host('db') == '127.0.0.1'


def test_compose_name_kept_inside_compose(monkeypatch):
    monkeypatch.setattr(lr, 'resolvable', lambda host: True)
    assert lr.db_host('db') == 'db'


def test_other_host_kept():
    assert lr.db_host('10.0.0.5') == '10.0.0.5'
