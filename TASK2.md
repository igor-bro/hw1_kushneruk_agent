# Завдання 2 — LangGraph з циклом LLM–tools–LLM (30 балів)

## Що реалізовано

Файл: `agent.py`

| Елемент | Реалізація |
|---------|------------|
| State | `AgentState`: `messages` (add_messages), `step_count`, `structured` |
| Вузол `agent` | `ChatMistralAI` + `bind_tools(ALL_TOOLS)` |
| Вузол `tools` | `ToolNode(ALL_TOOLS)` |
| Router | `should_continue` → `tools` або `formatter` |
| Structured output | вузол `formatter` + `with_structured_output(AgentResponse)` |
| Провайдер | Mistral (`MISTRAL_MODEL`, за замовчуванням `mistral-small-latest`) |

### Граф (Mermaid)

```
START → agent  -.-> tools → agent
              -.-> formatter → END
```

`AgentResponse`: `answer: str`, `confidence: float`, `sources: list[str]`.

## Демонстрація (прогін `python agent.py`)

### 1) Simple — курс валют
- **Query:** 100 USD → UAH  
- **Tool:** `get_exchange_rate`  
- **Steps:** 2  
- **Result:** ≈ 4463.95 UAH (НБУ), confidence 1.0  

### 2) Medium — кредит
- **Query:** 200000 грн, 18%, 36 міс.  
- **Tool:** `calculate_loan_payment`  
- **Steps:** 2  
- **Result:** ануїтет ≈ 7230.48 грн/міс.  

### 3) Complex — депозити + складні %
- **Tools:** `search_deposit_offers` + `estimate_compound_interest` (паралельно)  
- **Steps:** 2  
- **Result:** 3 депозити UAH + кінцева сума ≈ 90834.83 грн  

## Як запустити

```powershell
cd hw1_kushneruk_agent
.\.venv\Scripts\activate
python agent.py
```

Потрібен валідний `MISTRAL_API_KEY` у `.env`.

## Рубрика (самоперевірка)

| Бал | Вимога | Статус |
|-----|--------|--------|
| 10 | StateGraph agent + tools + conditional edge | ✅ |
| 10 | LLM обирає tools і відповідає за результатами | ✅ 3 демо |
| 5 | structured outputs | ✅ `AgentResponse` |
| 5 | обраний провайдер (Mistral) | ✅ |
