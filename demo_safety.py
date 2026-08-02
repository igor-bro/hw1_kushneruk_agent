"""Демонстрація захисних механізмів (Завдання 3).

1) LoopDetector — без LLM
2) max_steps — штучно занижений ліміт на реальному запиті
3) timeout — штучно занижений тайм-аут
4) нормальний прогін з trajectory.json

Запуск:
    python demo_safety.py
"""

from __future__ import annotations

import sys
import time

from agent import build_graph, run_query
from logger import TrajectoryLogger
from safety import LoopDetector, SafetyLimits


def demo_loop_detector() -> None:
    print("=== 1) LoopDetector (без LLM) ===")
    det = LoopDetector(max_repeats=3)
    args = {"from_currency": "USD", "to_currency": "UAH", "amount": 100}
    for i in range(1, 4):
        hit = det.check("get_exchange_rate", args)
        print(f"  виклик #{i}: loop={hit}")
    assert hit is True
    print("  OK — на 3-му однаковому виклику спрацювала детекція.\n")


def demo_max_steps() -> None:
    print("=== 2) max_steps=1 (запит потребує tool → зупинка на 2-му заході в agent) ===")
    logger = TrajectoryLogger()
    safety = SafetyLimits(max_steps=1, timeout_seconds=120, max_repeats=3)
    app = build_graph(safety=safety, logger=logger)
    result = run_query(
        app,
        "Скільки буде 50 євро у гривнях?",
    )
    print(f"  steps={result.get('step_count')}")
    print(f"  stop_reason={result.get('stop_reason')}")
    answer = (result.get("structured") or {}).get("answer", "")[:300]
    print(f"  answer[:300]={answer}")
    assert result.get("stop_reason") and "ліміт кроків" in result["stop_reason"]
    print("  OK — max_steps спрацював, є часткова/стоп відповідь.\n")
    logger.save("trajectory_max_steps.json")


def demo_timeout() -> None:
    print("=== 3) timeout (стартуємо «в минулому») ===")
    logger = TrajectoryLogger()
    safety = SafetyLimits(max_steps=10, timeout_seconds=0.05, max_repeats=3)
    app = build_graph(safety=safety, logger=logger)

    # Імітація: після reset одразу «чекаємо» довше за ліміт
    safety.reset()
    time.sleep(0.08)
    # Не викликаємо safety.reset() у run_query — передамо вже «прострочений» safety
    # run_query за замовчуванням робить reset — тому викличемо invoke напряму.

    from langchain_core.messages import HumanMessage, SystemMessage
    from agent import SYSTEM_PROMPT

    result = app.invoke(
        {
            "messages": [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content="Який платіж по кредиту 100000 під 10% на 12 міс.?"),
            ],
            "step_count": 0,
            "structured": None,
            "stop_reason": None,
        }
    )
    print(f"  steps={result.get('step_count')}")
    print(f"  stop_reason={result.get('stop_reason')}")
    answer = (result.get("structured") or {}).get("answer", "")[:300]
    print(f"  answer[:300]={answer}")
    assert result.get("stop_reason") and "Таймаут" in result["stop_reason"]
    print("  OK — timeout спрацював до виклику LLM.\n")
    logger.meta = {"demo": "timeout"}
    logger.save("trajectory_timeout.json")


def demo_normal_trajectory() -> None:
    print("=== 4) Нормальний прогін + trajectory.json ===")
    logger = TrajectoryLogger()
    safety = SafetyLimits(max_steps=10, timeout_seconds=120, max_repeats=3)
    app = build_graph(safety=safety, logger=logger)
    result = run_query(
        app,
        "Який місячний платіж по кредиту 200000 грн під 18% на 36 місяців?",
    )
    path = logger.save("trajectory.json")
    print(f"  steps={result.get('step_count')}, stop={result.get('stop_reason')}")
    print(f"  logged_steps={len(logger.steps)}, file={path}")
    print("  OK — траєкторію збережено.\n")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    demo_loop_detector()
    demo_max_steps()
    demo_timeout()
    demo_normal_trajectory()
    print("Усі демонстрації захисних механізмів завершено.")
