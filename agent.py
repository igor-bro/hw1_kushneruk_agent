"""LangGraph ReAct-агент фінансового асистента (Завдання 2–3).

Цикл: START → agent → tools | formatter → END
Захист: max_steps, timeout, LoopDetector.
Лог: TrajectoryLogger → trajectory.json

Запуск:
    python agent.py           # 3 демо-запити + trajectory.json
    python demo_safety.py     # демонстрація кожного захисного механізму
"""

from __future__ import annotations

import os
import sys
from typing import Annotated, Any, Literal, Optional

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_mistralai import ChatMistralAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from logger import TrajectoryLogger
from safety import SafetyLimits
from tools import ALL_TOOLS

load_dotenv()

SYSTEM_PROMPT = """\
Ти — фінансовий асистент. Відповідай українською мовою.

Правила:
1. Для курсів валют, кредитів, складних відсотків і депозитів ВИКЛИКАЙ відповідні інструменти.
2. Не вигадуй курси й ставки — бери дані лише з tools.
3. Депозитний каталог — навчальний (не персональна фінпорада); зазнач це у відповіді.
4. Якщо даних бракує — зроби розумні уточнення в answer або вкажи обмеження.
5. Після отримання результатів tools сформулюй зрозумілу відповідь користувачу.
"""

# Ліміти за замовчуванням (ДЗ рекомендує 10–15 кроків, 60–120 с)
DEFAULT_MAX_STEPS = 10
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_MAX_REPEATS = 3


class AgentResponse(BaseModel):
    """Структурована фінальна відповідь агента."""

    answer: str = Field(description="Повна відповідь українською для користувача")
    confidence: float = Field(
        description="Впевненість у відповіді від 0.0 до 1.0",
        ge=0.0,
        le=1.0,
    )
    sources: list[str] = Field(
        description="Список використаних джерел/інструментів",
        default_factory=list,
    )


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    step_count: int
    structured: Optional[dict]
    stop_reason: Optional[str]


def build_llm() -> ChatMistralAI:
    api_key = os.getenv("MISTRAL_API_KEY", "").strip()
    if not api_key or api_key.startswith("your-"):
        raise RuntimeError(
            "Немає MISTRAL_API_KEY. Скопіюйте .env.example → .env і вставте ключ."
        )
    model = os.getenv("MISTRAL_MODEL", "mistral-small-latest")
    return ChatMistralAI(model=model, temperature=0.1)


def _tool_calls_as_dicts(message: AIMessage) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for call in message.tool_calls or []:
        if isinstance(call, dict):
            result.append(
                {"name": call.get("name", "?"), "args": call.get("args") or {}}
            )
        else:
            result.append(
                {
                    "name": getattr(call, "name", "?"),
                    "args": getattr(call, "args", {}) or {},
                }
            )
    return result


def _msg_preview(msg: Any, limit: int = 300) -> str:
    content = getattr(msg, "content", "") or ""
    if isinstance(content, list):
        content = " ".join(
            str(part.get("text", part)) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)[:limit]


def build_graph(
    safety: Optional[SafetyLimits] = None,
    logger: Optional[TrajectoryLogger] = None,
    *,
    max_steps: int = DEFAULT_MAX_STEPS,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_repeats: int = DEFAULT_MAX_REPEATS,
):
    """Зібрати StateGraph з захистом і логуванням."""
    safety = safety or SafetyLimits(
        max_steps=max_steps,
        timeout_seconds=timeout_seconds,
        max_repeats=max_repeats,
    )
    logger = logger or TrajectoryLogger()

    llm = build_llm()
    llm_with_tools = llm.bind_tools(ALL_TOOLS)
    formatter_llm = llm.with_structured_output(AgentResponse)
    tool_node = ToolNode(ALL_TOOLS)

    def agent_node(state: AgentState) -> dict:
        """LLM + перевірки max_steps / timeout / loop."""
        step = state.get("step_count", 0)

        # 1) Ліміти до виклику LLM
        limit_reason = safety.check_limits(step)
        if limit_reason:
            logger.log_step(
                step_num=step,
                node="agent",
                input_data="[safety check]",
                output_data=limit_reason,
                tool_calls=[],
                extra={"stopped": True, "reason": limit_reason},
            )
            return {
                "messages": [
                    AIMessage(
                        content=f"[STOPPED] {limit_reason} Часткова відповідь на основі зібраних даних."
                    )
                ],
                "step_count": step,
                "stop_reason": limit_reason,
            }

        messages = list(state["messages"])
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages

        response = llm_with_tools.invoke(messages)
        calls = _tool_calls_as_dicts(response) if isinstance(response, AIMessage) else []

        # 2) Детекція зациклення за новими tool_calls
        if calls:
            loop_reason = safety.check_tool_calls(calls)
            if loop_reason:
                logger.log_step(
                    step_num=step + 1,
                    node="agent",
                    input_data=_msg_preview(messages[-1]),
                    output_data=loop_reason,
                    tool_calls=[c["name"] for c in calls],
                    extra={"stopped": True, "reason": loop_reason},
                )
                return {
                    "messages": [
                        AIMessage(
                            content=f"[STOPPED] {loop_reason} Зупиняю цикл без повторного виклику tools."
                        )
                    ],
                    "step_count": step + 1,
                    "stop_reason": loop_reason,
                }

        logger.log_step(
            step_num=step + 1,
            node="agent",
            input_data=_msg_preview(messages[-1]),
            output_data=_msg_preview(response) or f"tool_calls={[c['name'] for c in calls]}",
            tool_calls=[c["name"] for c in calls],
        )
        return {
            "messages": [response],
            "step_count": step + 1,
            "stop_reason": None,
        }

    def tools_node(state: AgentState) -> dict:
        """Виконання tools + лог Observation."""
        last = state["messages"][-1]
        call_names = [c["name"] for c in _tool_calls_as_dicts(last)] if isinstance(last, AIMessage) else []
        result = tool_node.invoke(state)
        # ToolNode повертає {"messages": [...ToolMessage]}
        out_msgs = result.get("messages", [])
        obs = " | ".join(_msg_preview(m, 200) for m in out_msgs)
        logger.log_step(
            step_num=state.get("step_count", 0),
            node="tools",
            input_data=str(call_names),
            output_data=obs,
            tool_calls=call_names,
        )
        return result

    def should_continue(state: AgentState) -> Literal["tools", "formatter"]:
        if state.get("stop_reason"):
            return "formatter"
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return "formatter"

    def formatter_node(state: AgentState) -> dict:
        history_bits: list[str] = []
        used_tools: list[str] = []
        for msg in state["messages"]:
            role = getattr(msg, "type", msg.__class__.__name__)
            history_bits.append(f"{role}: {_msg_preview(msg, 800)}")
            if isinstance(msg, AIMessage) and msg.tool_calls:
                for call in _tool_calls_as_dicts(msg):
                    used_tools.append(call["name"])

        stop_reason = state.get("stop_reason") or safety.stop_reason
        prefix = f"УВАГА: виконання зупинено ({stop_reason}). Сформуй часткову відповідь.\n" if stop_reason else ""

        prompt = (
            prefix
            + "На основі діалогу агента сформуй структуровану відповідь користувачу.\n"
            "У sources вкажи реально використані інструменти (якщо були).\n\n"
            "Діалог:\n"
            + "\n".join(history_bits[-12:])
        )
        try:
            structured: AgentResponse = formatter_llm.invoke(prompt)
            if used_tools:
                structured = AgentResponse(
                    answer=structured.answer,
                    confidence=structured.confidence,
                    sources=sorted(set(used_tools)),
                )
            elif not structured.sources:
                structured = AgentResponse(
                    answer=structured.answer,
                    confidence=min(structured.confidence, 0.5) if stop_reason else structured.confidence,
                    sources=["llm_reasoning"],
                )
        except Exception as exc:
            last_ai = ""
            for msg in reversed(state["messages"]):
                if isinstance(msg, AIMessage) and not msg.tool_calls:
                    last_ai = str(msg.content)
                    break
            structured = AgentResponse(
                answer=last_ai or f"Не вдалося структурувати відповідь: {exc}",
                confidence=0.3,
                sources=sorted(set(used_tools)) or ["fallback"],
            )

        if stop_reason and "[STOPPED]" not in structured.answer:
            structured = AgentResponse(
                answer=f"{structured.answer}\n\n(Зупинка: {stop_reason})",
                confidence=min(structured.confidence, 0.6),
                sources=structured.sources,
            )

        logger.log_step(
            step_num=state.get("step_count", 0),
            node="formatter",
            input_data="dialog→AgentResponse",
            output_data=structured.answer[:500],
            tool_calls=structured.sources,
            extra={"confidence": structured.confidence, "stop_reason": stop_reason},
        )
        return {
            "structured": structured.model_dump(),
            "stop_reason": stop_reason,
            "messages": [
                AIMessage(
                    content=(
                        f"[STRUCTURED]\n"
                        f"answer: {structured.answer}\n"
                        f"confidence: {structured.confidence}\n"
                        f"sources: {structured.sources}"
                    )
                )
            ],
        }

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("formatter", formatter_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "formatter": "formatter"},
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("formatter", END)

    compiled = graph.compile()
    # Зберігаємо посилання для run_query
    compiled._hw_safety = safety  # type: ignore[attr-defined]
    compiled._hw_logger = logger  # type: ignore[attr-defined]
    return compiled


def run_query(
    app,
    query: str,
    *,
    reset_safety: bool = True,
) -> dict:
    """Запустити один запит; перед прогоном скинути safety/logger."""
    safety: SafetyLimits = getattr(app, "_hw_safety")
    logger: TrajectoryLogger = getattr(app, "_hw_logger")
    if reset_safety:
        safety.reset()
        logger.reset()
        logger.meta = {"query": query}

    result = app.invoke(
        {
            "messages": [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=query),
            ],
            "step_count": 0,
            "structured": None,
            "stop_reason": None,
        }
    )
    result["_logger"] = logger
    result["_safety"] = safety
    return result


def _print_result(title: str, query: str, result: dict) -> None:
    print(f"\n{'=' * 60}")
    print(f"{title}")
    print(f"Query: {query}")
    print(f"Steps (agent calls): {result.get('step_count')}")
    print(f"Stop reason: {result.get('stop_reason')}")
    structured = result.get("structured") or {}
    print(f"Answer: {structured.get('answer', '(немає)')}")
    print(f"Confidence: {structured.get('confidence')}")
    print(f"Sources: {structured.get('sources')}")

    tool_calls: list[str] = []
    for msg in result.get("messages", []):
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for call in _tool_calls_as_dicts(msg):
                tool_calls.append(f"{call['name']}({call['args']})")
    if tool_calls:
        print("Tool calls:")
        for line in tool_calls:
            print(f"  - {line}")


DEMO_QUERIES = [
    (
        "TC-simple",
        "Скільки буде 100 доларів США у гривнях за актуальним курсом?",
    ),
    (
        "TC-medium",
        "Який місячний платіж по кредиту 200000 грн під 18% річних на 36 місяців?",
    ),
    (
        "TC-complex",
        "Покажи депозити в гривні на суму від 2000 грн і строк до 12 місяців, "
        "і порахуй складні відсотки для 50000 грн під 12% на 5 років з щомісячною капіталізацією.",
    ),
]


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    logger = TrajectoryLogger()
    safety = SafetyLimits(
        max_steps=DEFAULT_MAX_STEPS,
        timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
        max_repeats=DEFAULT_MAX_REPEATS,
    )
    print("Компіляція графа...")
    app = build_graph(safety=safety, logger=logger)

    print("\n=== MERMAID структура ===")
    print(app.get_graph().draw_mermaid())

    # Один файл траєкторії — останній (complex) прогін; або накопичуємо всі
    all_steps: list = []
    for title, query in DEMO_QUERIES:
        print(f"\nЗапуск {title}...")
        result = run_query(app, query)
        _print_result(title, query, result)
        for step in logger.steps:
            tagged = dict(step)
            tagged["run"] = title
            all_steps.append(tagged)

    logger.steps = all_steps
    logger.meta = {"runs": [t for t, _ in DEMO_QUERIES]}
    path = logger.save("trajectory.json")
    print(f"\nTrajectory saved: {path} ({len(logger.steps)} steps)")
