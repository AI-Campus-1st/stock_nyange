'''run_all.py 단계 실행 테스트 (실제 수집 없이 가짜 단계로 확인)'''
import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / 'pipeline' / 'run_all.py'
spec = importlib.util.spec_from_file_location('run_all', MODULE_PATH)
run_all = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_all)


def test_failed_step_does_not_stop_next_steps():
    called = []

    def ok():
        called.append('ok')

    def broken():
        raise RuntimeError('API 오류')

    def exits():
        raise SystemExit('.env에 키가 없음')

    failed = run_all.run_steps([('first', ok), ('broken', broken), ('exits', exits), ('last', ok)])
    assert failed == ['broken', 'exits']
    assert called == ['ok', 'ok']


def test_keyboard_interrupt_stops_run():
    def stop():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_all.run_steps([('stop', stop)])


def test_every_schedule_has_unique_step_names():
    for schedule, steps in run_all.STEPS.items():
        names = [name for name, _ in steps]
        assert len(names) == len(set(names)), schedule
        assert all(callable(step) for _, step in steps)


def test_only_rejects_step_from_other_schedule():
    with pytest.raises(SystemExit):
        run_all.main(['--schedule', 'daily', '--only', 'collect_kind'])
