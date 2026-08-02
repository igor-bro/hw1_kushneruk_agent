# ReAct-агент для особистих фінансових розрахунків

## 1. Опис проєкту

Побудовано ReAct-агента у **LangGraph** для фінансових запитів: актуальна конвертація валют, кредитний ануїтет, складні відсотки та пошук депозитних пропозицій (демо-каталог). LLM-провайдер — **Mistral** (`ChatMistralAI`). Агент чергує міркування й виклики tools, завершує відповідь у структурованому форматі (`answer`, `confidence`, `sources`) і захищений лімітами `max_steps` / `timeout` / детекцією зациклення. Траєкторія логується у JSON для post-mortem аналізу.

## 2. Доменна задача

- **Домен:** фінанси (особисті розрахунки)
- **Що вирішує агент:** курси й конвертація, платіж за кредитом, оцінка депозиту/інвестиції зі складними %, огляд навчальних депозитних оферт
- **Інструменти (tools):**
  - `get_exchange_rate` — актуальний курс: **НБУ** (пари з UAH) або **Frankfurter/ECB** (без UAH)
  - `calculate_loan_payment` — ануїтетний місячний платіж
  - `estimate_compound_interest` — складні відсотки з капіталізацією
  - `search_deposit_offers` — демо-каталог депозитів (не фінпорада)

## 3. Архітектура

- **LLM:** Mistral (`MISTRAL_MODEL`, за замовчуванням `mistral-small-latest`)
- **Граф:** `START → agent ⇄ tools → formatter → END` (conditional edge за наявністю `tool_calls` / `stop_reason`)
- **Structured output:** вузол `formatter` + `with_structured_output(AgentResponse)`
- **Захист:** `max_steps = 10`, `timeout = 120` с, `LoopDetector` з `max_repeats = 3`
- **Лог:** `TrajectoryLogger` → `trajectory.json` / `trajectory_tests.json`

## 4. Інструкція запуску

1. Клонувати репозиторій:
   `git clone https://github.com/igor-bro/hw1_kushneruk_agent.git`
2. Перейти в директорію: `cd hw1_kushneruk_agent`
3. Створити venv і встановити залежності:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Налаштувати API-ключ:
   ```powershell
   copy .env.example .env
   # вписати MISTRAL_API_KEY=...
   ```
5. Перевірити LLM: `python check_llm.py`
6. Unit-тести tools/safety: `pytest test_tools.py test_safety.py -v`
7. Демо агента: `python agent.py`
8. Демо захисту: `python demo_safety.py`
9. Тест-кейси ДЗ: `python test_runner.py`

## 5. Результати тестування

Підсумкова таблиця за `test_results.json`:

| Test ID | Складність | Кроків | Tool calls | Час, мс | Статус |
|---------|------------|--------|------------|---------|--------|
| TC-001 | simple | 2 | get_exchange_rate × 1 | 5747 | ✅ success |
| TC-002 | simple | 2 | calculate_loan_payment × 1 | 2981 | ✅ success |
| TC-003 | medium | 2 | get_exchange_rate × 2 | 7047 | ✅ success |
| TC-004 | complex | 2 | search_deposit_offers + estimate_compound_interest | 6695 | ✅ success |
| TC-005 | complex | 2 | get_exchange_rate + search_deposit_offers | 7364 | ✅ success |

Усі 5 кейсів — `success`; `hit_max_steps` / `hit_timeout` = false.

## 6. Аналіз результатів

**Чи правильно агент обирав tools?**  
Так. На simple-запитах викликався рівно потрібний tool (`get_exchange_rate` або `calculate_loan_payment`). У TC-003 модель зробила **два паралельні** виклики того самого tool для USD і EUR. У TC-004/TC-005 обрано правильні пари tools без зайвих викликів.

**Де агент помилявся і чому?**  
У основному тестовому прогоні (`test_runner.py`) критичних помилок вибору tools не було: суми кредиту/відсотків збігаються з детермінованими формулами (7230.48; 90834.83). Обмеження видно в демо захисту (`demo_safety.py`): при **timeout до першого tool** formatter все одно генерує текст і може «додумати» кредитну формулу без виклику `calculate_loan_payment` (`trajectory_timeout.json`, sources=`llm_reasoning`). Це очікуваний ризик часткової відповіді після аварійної зупинки.

**Кроки: simple vs complex.**  
У всіх кейсах `steps = 2` (agent→tools→agent→formatter): складність проявилась не в кількості ітерацій ReAct, а в **кількості/різноманітності tool calls** у одному кроці (1 vs 2 tools). Лінійної залежності «складність ⇒ більше кроків agent» на цьому наборі немає — Mistral часто викликає кілька tools паралельно.

**Чи досягав агент max_steps або timeout?**  
У suite з 5 кейсів — ні (ліміти 10 / 120 с далеко). Окремо в `demo_safety.py` max_steps=1 і timeout=0.05 с демонструють зупинку з частковою відповіддю (див. `trajectory_max_steps.json`, `trajectory_timeout.json`).

**Залежність часу виконання від складності.**  
Simple TC-002 (лише локальний розрахунок) ~3 с; запити з мережевими курсами (TC-001/003/005) ~5.7–7.4 с. Час сильніше залежить від **мережі (НБУ/Frankfurter) + 2 виклики LLM (agent+formatter)**, ніж від «логічної» складності формулювання.

**Випадки, коли агент НЕ використав tool, хоч мав би.**  
У `test_results.json` таких немає. Контрприклад лише в штучному timeout-демо: tool не викликався, бо цикл зупинили до LLM/tools.

## 7. Висновки та обмеження

- **Що працює добре:** вибір tools, маршрутизація НБУ vs Frankfurter, паралельні tool calls, structured output, захист і JSON-лог.
- **Що можна покращити:** при `stop_reason` забороняти «математику від себе» у formatter (лише резюме вже зібраних Observation); додати ідемпотентний кеш курсів; розширити депозитний каталог або напів-live джерело.
- **Відомі обмеження:** депозити — навчальний mock; курси залежать від доступності API; відповідь не є інвестиційною порадою; якість tool calling залежить від моделі Mistral.

## 8. Структура файлів

- `tools.py` — Pydantic-схеми та tools (Завдання 1)
- `agent.py` — LangGraph граф + інтеграція safety/logger (Завдання 2–3)
- `safety.py` — max_steps, timeout, LoopDetector (Завдання 3)
- `logger.py` — TrajectoryLogger (Завдання 3)
- `test_runner.py` — тест-кейси (Завдання 4)
- `test_tools.py` / `test_safety.py` — unit-тести
- `demo_tools.py` / `demo_safety.py` — демонстрації
- `check_llm.py` — перевірка Mistral
- `trajectory.json` — лог траєкторії (генерується)
- `test_results.json` — результати тестів (генерується)
- `requirements.txt`, `.env.example`
- `TASK1.md` … `TASK4.md` — короткі звіти по завданнях

## Статус виконання ДЗ

- [x] Завдання 1 — tools + Pydantic + тести
- [x] Завдання 2 — LangGraph ReAct + structured output
- [x] Завдання 3 — safety + trajectory JSON
- [x] Завдання 4 — 5 тест-кейсів + аналіз
