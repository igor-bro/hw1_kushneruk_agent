"""Логування траєкторії виконання агента у JSON (Завдання 3)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Optional


class TrajectoryLogger:
    """Append-only журнал кроків: node, input/output, tool_calls, час."""

    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self.start_time = time.monotonic()
        self.meta: dict[str, Any] = {}

    def reset(self) -> None:
        self.steps.clear()
        self.start_time = time.monotonic()
        self.meta = {}

    def log_step(
        self,
        step_num: int,
        node: str,
        input_data: str,
        output_data: str,
        tool_calls: Optional[list] = None,
        extra: Optional[dict] = None,
    ) -> None:
        entry: dict[str, Any] = {
            "step": step_num,
            "node": node,
            "input": str(input_data)[:500],
            "output": str(output_data)[:500],
            "tool_calls": tool_calls or [],
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "elapsed_ms": int((time.monotonic() - self.start_time) * 1000),
        }
        if extra:
            entry["extra"] = extra
        self.steps.append(entry)

    def save(self, filepath: str = "trajectory.json") -> str:
        payload = {
            "total_steps": len(self.steps),
            "total_time_ms": int((time.monotonic() - self.start_time) * 1000),
            "meta": self.meta,
            "trajectory": self.steps,
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return filepath
