# Завдання 3 — Захисні механізми та логування (25 балів)

## Що реалізовано

| Компонент | Файл | Опис |
|-----------|------|------|
| `SafetyLimits` | `safety.py` | `max_steps`, `timeout` (`time.monotonic`) |
| `LoopDetector` | `safety.py` | 3+ однакові tool+args поспіль |
| `TrajectoryLogger` | `logger.py` | кроки → JSON |
| Інтеграція | `agent.py` | перевірки в `agent_node`, лог у всіх вузлах |
| Демо | `demo_safety.py` | показ кожного механізму |

Ліміти за замовчуванням: `max_steps=10`, `timeout=120s`, `max_repeats=3`.

## Демонстрація (`python demo_safety.py`)

### 1) LoopDetector
```
виклик #1: loop=False
виклик #2: loop=False
виклик #3: loop=True
```

### 2) max_steps=1
- Запит потребує tool → 1-й agent викликає tool → tools → 2-й agent стопається.
- `stop_reason`: «Досягнуто ліміт кроків (1)»
- Formatter все одно збирає **часткову** відповідь з уже отриманого Observation (курс EUR→UAH).

### 3) timeout=0.05s
- Після `sleep(0.08)` перевірка на вході в agent спрацьовує **до** LLM.
- `stop_reason`: «Таймаут (0.05s)…»

### 4) Нормальний прогін
- Кредитний запит: `steps=2`, `stop=None`
- Збережено `trajectory.json`

## Артефакти JSON

- `trajectory.json` — нормальний прогін (основний артефакт для здачі)
- `trajectory_max_steps.json`, `trajectory_timeout.json` — додаткові демо

Поля кроку: `step`, `node`, `input`, `output`, `tool_calls`, `timestamp`, `elapsed_ms`.

## Тести

```powershell
pytest test_safety.py test_tools.py -q
# 18 passed
python demo_safety.py
```

## Рубрика (самоперевірка)

| Бал | Вимога | Статус |
|-----|--------|--------|
| 8 | max_steps + демонстрація | ✅ |
| 7 | timeout + демонстрація | ✅ |
| 5 | детекція зациклення | ✅ |
| 5 | JSON траєкторія | ✅ `trajectory.json` |
