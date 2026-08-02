# Завдання 4 — Тестування та збір результатів (25 балів)

## Що зроблено

- `test_runner.py` — 5 кейсів (simple / medium / complex)
- `test_results.json` — повні результати прогону
- `trajectory_tests.json` — траєкторії всіх тестів
- `README.md` — опис, інструкція, аналіз за шаблоном ДЗ

## Результати прогону

| ID | Complexity | Status | Steps | Tools | ms |
|----|------------|--------|-------|-------|-----|
| TC-001 | simple | success | 2 | get_exchange_rate | 5747 |
| TC-002 | simple | success | 2 | calculate_loan_payment | 2981 |
| TC-003 | medium | success | 2 | get_exchange_rate ×2 | 7047 |
| TC-004 | complex | success | 2 | deposits + compound | 6695 |
| TC-005 | complex | success | 2 | FX Frankfurter + EUR deposits | 7364 |

`hit_max_steps` / `hit_timeout` на suite = false.

## Як відтворити

```powershell
python test_runner.py
```

## Рубрика (самоперевірка)

| Бал | Вимога | Статус |
|-----|--------|--------|
| 10 | 3–5 тест-кейсів різної складності | ✅ 5 |
| 5 | test_results.json | ✅ |
| 5 | README з аналізом | ✅ |
| 5 | структура коду / коментарі | ✅ |
