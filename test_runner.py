"""Тест-кейси агента та збір результатів (Завдання 4).

Запуск:
    python test_runner.py

Результат: test_results.json (+ оновлює trajectory_tests.json).
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from langchain_core.messages import AIMessage

from agent import build_graph, run_query, _tool_calls_as_dicts
from logger import TrajectoryLogger
from safety import SafetyLimits


TEST_CASES: list[dict[str, Any]] = [
    {
        "id": "TC-001",
        "query": "Скільки буде 100 доларів США у гривнях за актуальним курсом?",
        "expected": "Конвертація 100 USD→UAH через get_exchange_rate (НБУ), сума близько курсу×100",
        "complexity": "simple",
        "expected_tools": ["get_exchange_rate"],
    },
    {
        "id": "TC-002",
        "query": "Який місячний платіж по кредиту 200000 грн під 18% річних на 36 місяців?",
        "expected": "Ануїтет ≈ 7230.48 грн/міс. через calculate_loan_payment",
        "complexity": "simple",
        "expected_tools": ["calculate_loan_payment"],
    },
    {
        "id": "TC-003",
        "query": "Порівняй 100 USD у гривнях і 100 EUR у гривнях за актуальним курсом.",
        "expected": "Два (або більше) виклики get_exchange_rate: USD→UAH та EUR→UAH + порівняння",
        "complexity": "medium",
        "expected_tools": ["get_exchange_rate"],
    },
    {
        "id": "TC-004",
        "query": (
            "Покажи депозити в гривні на суму від 2000 грн зі строком до 12 місяців "
            "і порахуй складні відсотки для 50000 грн під 12% на 5 років "
            "з щомісячною капіталізацією."
        ),
        "expected": "search_deposit_offers + estimate_compound_interest, кінцева сума ≈ 90834.83",
        "complexity": "complex",
        "expected_tools": ["search_deposit_offers", "estimate_compound_interest"],
    },
    {
        "id": "TC-005",
        "query": (
            "Спочатку конвертуй 1000 USD в EUR за актуальним курсом (не через гривню), "
            "потім знайди депозити в EUR на строк до 12 місяців."
        ),
        "expected": "get_exchange_rate (Frankfurter USD→EUR) + search_deposit_offers(currency=EUR)",
        "complexity": "complex",
        "expected_tools": ["get_exchange_rate", "search_deposit_offers"],
    },
]


def _collect_tool_calls(result: dict) -> list[str]:
    names: list[str] = []
    for msg in result.get("messages", []):
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for call in _tool_calls_as_dicts(msg):
                names.append(call["name"])
    return names


def _status_for(tc: dict, tool_calls: list[str], stop_reason: str | None, error: str | None) -> str:
    if error:
        return "error"
    if stop_reason:
        return "stopped"
    expected = set(tc.get("expected_tools") or [])
    actual = set(tool_calls)
    if expected and expected.issubset(actual):
        return "success"
    if tool_calls:
        return "partial"
    return "partial"


def run_all(output_path: str = "test_results.json") -> list[dict]:
    logger = TrajectoryLogger()
    safety = SafetyLimits(max_steps=10, timeout_seconds=120, max_repeats=3)
    app = build_graph(safety=safety, logger=logger)

    results: list[dict] = []
    all_traj: list[dict] = []

    for tc in TEST_CASES:
        print(f"Running {tc['id']}: {tc['query'][:60]}...")
        start = time.monotonic()
        error = None
        try:
            result = run_query(app, tc["query"])
            structured = result.get("structured") or {}
            actual = structured.get("answer") or ""
            steps = result.get("step_count", -1)
            stop_reason = result.get("stop_reason")
            tool_calls = _collect_tool_calls(result)
            hit_max = bool(stop_reason and "ліміт кроків" in stop_reason)
            hit_timeout = bool(stop_reason and "Таймаут" in stop_reason)
        except Exception as exc:
            result = {}
            actual = f"Error: {exc}"
            steps = -1
            stop_reason = None
            tool_calls = []
            hit_max = False
            hit_timeout = False
            error = str(exc)

        elapsed_ms = int((time.monotonic() - start) * 1000)
        status = _status_for(tc, tool_calls, stop_reason, error)

        row = {
            "test_id": tc["id"],
            "query": tc["query"],
            "expected": tc["expected"],
            "actual": actual[:800],
            "status": status,
            "steps": steps,
            "tool_calls": tool_calls,
            "elapsed_ms": elapsed_ms,
            "complexity": tc["complexity"],
            "stop_reason": stop_reason,
            "hit_max_steps": hit_max,
            "hit_timeout": hit_timeout,
            "confidence": (result.get("structured") or {}).get("confidence"),
            "sources": (result.get("structured") or {}).get("sources"),
        }
        results.append(row)
        print(
            f"  → {status} | steps={steps} | tools={tool_calls} | {elapsed_ms}ms"
        )

        for step in logger.steps:
            tagged = dict(step)
            tagged["run"] = tc["id"]
            all_traj.append(tagged)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    logger.steps = all_traj
    logger.meta = {"suite": "task4", "tests": [tc["id"] for tc in TEST_CASES]}
    logger.save("trajectory_tests.json")

    print(f"\nResults saved: {output_path} ({len(results)} cases)")
    return results


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    run_all()
