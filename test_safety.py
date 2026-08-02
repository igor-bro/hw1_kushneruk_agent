"""Тести захисних механізмів (без LLM)."""

from __future__ import annotations

import time

from safety import LoopDetector, SafetyLimits


def test_loop_detector_triggers_on_third_repeat():
    det = LoopDetector(max_repeats=3)
    args = {"x": 1}
    assert det.check("t", args) is False
    assert det.check("t", args) is False
    assert det.check("t", args) is True


def test_loop_detector_resets_on_different_call():
    det = LoopDetector(max_repeats=3)
    assert det.check("t", {"a": 1}) is False
    assert det.check("t", {"a": 1}) is False
    assert det.check("t", {"a": 2}) is False  # інший args — серія скинулась
    assert det.check("t", {"a": 2}) is False
    assert det.check("t", {"a": 2}) is True


def test_safety_max_steps():
    s = SafetyLimits(max_steps=2, timeout_seconds=60)
    assert s.check_limits(0) is None
    assert s.check_limits(1) is None
    reason = s.check_limits(2)
    assert reason is not None and "ліміт кроків" in reason


def test_safety_timeout():
    s = SafetyLimits(max_steps=10, timeout_seconds=0.05)
    s.reset()
    time.sleep(0.06)
    reason = s.check_limits(0)
    assert reason is not None and "Таймаут" in reason
