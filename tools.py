"""Інструменти фінансового асистента (Завдання 1).

Кожен tool має:
- Pydantic v2 BaseModel з Field(description=...) для LLM;
- field_validator для перевірки вхідних даних;
- детальний docstring (LLM читає його для tool selection).

Курси валют:
- НБУ — пари за участю UAH;
- Frankfurter (ECB) — пари без UAH (USD, EUR, GBP, PLN тощо).
"""

from __future__ import annotations

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, Field, field_validator

# ── Константи ───────────────────────────────────────────────────

NBU_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?json"
FRANKFURTER_URL = "https://api.frankfurter.dev/v1/latest"
HTTP_TIMEOUT = 15.0

# Валюти, які Frankfurter зазвичай підтримує (ECB); UAH там немає.
FRANKFURTER_CURRENCIES = frozenset(
    {
        "AUD",
        "BGN",
        "BRL",
        "CAD",
        "CHF",
        "CNY",
        "CZK",
        "DKK",
        "EUR",
        "GBP",
        "HKD",
        "HUF",
        "IDR",
        "ILS",
        "INR",
        "ISK",
        "JPY",
        "KRW",
        "MXN",
        "MYR",
        "NOK",
        "NZD",
        "PHP",
        "PLN",
        "RON",
        "SEK",
        "SGD",
        "THB",
        "TRY",
        "USD",
        "ZAR",
    }
)

# Демо-каталог депозитів (стабільно для тестів; не фінансова порада).
DEPOSIT_CATALOG: list[dict] = [
    {
        "bank": "ПриватБанк",
        "product": "Строковий «Стандарт»",
        "currency": "UAH",
        "annual_rate_pct": 14.5,
        "term_months": 12,
        "min_amount": 1000.0,
    },
    {
        "bank": "Ощадбанк",
        "product": "Депозит «Мій захист»",
        "currency": "UAH",
        "annual_rate_pct": 13.8,
        "term_months": 6,
        "min_amount": 500.0,
    },
    {
        "bank": "Укргазбанк",
        "product": "Депозит у доларах",
        "currency": "USD",
        "annual_rate_pct": 2.1,
        "term_months": 12,
        "min_amount": 100.0,
    },
    {
        "bank": "Райффайзен Банк",
        "product": "Euro Deposit",
        "currency": "EUR",
        "annual_rate_pct": 1.5,
        "term_months": 12,
        "min_amount": 100.0,
    },
    {
        "bank": "ПУМБ",
        "product": "Накопичувальний",
        "currency": "UAH",
        "annual_rate_pct": 12.0,
        "term_months": 3,
        "min_amount": 1000.0,
    },
]


def _normalize_currency(code: str) -> str:
    return code.strip().upper()


# ── 1. Курси валют (НБУ + Frankfurter) ───────────────────────────


class ExchangeRateInput(BaseModel):
    """Параметри конвертації валют за актуальним курсом."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    from_currency: str = Field(
        description='Код валюти джерела ISO 4217, наприклад "USD", "EUR", "UAH"'
    )
    to_currency: str = Field(
        description='Код валюти призначення ISO 4217, наприклад "UAH", "PLN", "GBP"'
    )
    amount: float = Field(
        default=1.0,
        description="Сума у валюті джерела для конвертації (має бути > 0)",
    )

    @field_validator("from_currency", "to_currency", mode="before")
    @classmethod
    def currency_code_ok(cls, v: object) -> str:
        if not isinstance(v, str) or len(v.strip()) != 3 or not v.strip().isalpha():
            raise ValueError("Код валюти має бути з 3 літер (ISO 4217), напр. USD")
        return _normalize_currency(v)

    @field_validator("amount")
    @classmethod
    def amount_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Сума має бути більшою за 0")
        if v > 1_000_000_000:
            raise ValueError("Сума занадто велика (макс. 1_000_000_000)")
        return v


def _fetch_nbu_rates() -> dict[str, tuple[float, str]]:
    """Повертає {CC: (rate_uah_per_1_unit, exchangedate)}."""
    with httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
        resp = client.get(NBU_URL)
        resp.raise_for_status()
        data = resp.json()
    rates: dict[str, tuple[float, str]] = {}
    for row in data:
        cc = str(row.get("cc", "")).upper()
        if not cc:
            continue
        rates[cc] = (float(row["rate"]), str(row.get("exchangedate", "")))
    rates["UAH"] = (1.0, rates.get("USD", ("",))[1] if "USD" in rates else "")
    return rates


def _convert_via_nbu(from_cc: str, to_cc: str, amount: float) -> str:
    rates = _fetch_nbu_rates()
    if from_cc != "UAH" and from_cc not in rates:
        raise ValueError(f"НБУ не публікує курс для {from_cc}")
    if to_cc != "UAH" and to_cc not in rates:
        raise ValueError(f"НБУ не публікує курс для {to_cc}")

    # Усе через UAH: amount_uah = amount * rate_from; result = amount_uah / rate_to
    from_rate, date_from = rates[from_cc]
    to_rate, date_to = rates[to_cc]
    amount_uah = amount * from_rate
    converted = amount_uah / to_rate
    date = date_from or date_to
    cross = converted / amount if amount else 0.0
    return (
        f"{amount:.4f} {from_cc} = {converted:.4f} {to_cc} "
        f"(курс {cross:.6f} {to_cc}/{from_cc}; джерело: НБУ, дата {date})"
    )


def _convert_via_frankfurter(from_cc: str, to_cc: str, amount: float) -> str:
    if from_cc not in FRANKFURTER_CURRENCIES:
        raise ValueError(f"Frankfurter не підтримує {from_cc}")
    if to_cc not in FRANKFURTER_CURRENCIES:
        raise ValueError(f"Frankfurter не підтримує {to_cc}")

    params = {"from": from_cc, "to": to_cc, "amount": amount}
    with httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True) as client:
        resp = client.get(FRANKFURTER_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    converted = float(data["rates"][to_cc])
    date = data.get("date", "?")
    unit_rate = converted / amount if amount else 0.0
    return (
        f"{amount:.4f} {from_cc} = {converted:.4f} {to_cc} "
        f"(курс {unit_rate:.6f} {to_cc}/{from_cc}; джерело: Frankfurter/ECB, дата {date})"
    )


@tool(args_schema=ExchangeRateInput)
def get_exchange_rate(from_currency: str, to_currency: str, amount: float = 1.0) -> str:
    """Отримати актуальний курс і конвертувати суму між валютами.

    Використовуйте цей інструмент, коли потрібна конвертація або поточний курс.
    Маршрутизація джерел:
    - якщо одна з валют UAH — береться офіційний курс НБУ;
    - якщо обидві без UAH (напр. USD→EUR, GBP→PLN) — Frankfurter (ECB).

    Args:
        from_currency: Код валюти джерела (USD, EUR, UAH...).
        to_currency: Код валюти призначення.
        amount: Сума у валюті джерела.

    Returns:
        Рядок з результатом конвертації, курсом і джерелом даних.
    """
    from_cc = _normalize_currency(from_currency)
    to_cc = _normalize_currency(to_currency)
    if from_cc == to_cc:
        return f"{amount:.4f} {from_cc} = {amount:.4f} {to_cc} (однакові валюти)"

    try:
        if from_cc == "UAH" or to_cc == "UAH":
            return _convert_via_nbu(from_cc, to_cc, amount)
        return _convert_via_frankfurter(from_cc, to_cc, amount)
    except httpx.HTTPError as exc:
        return f"Помилка мережі під час запиту курсу: {exc}"
    except (KeyError, ValueError, TypeError) as exc:
        return f"Не вдалося конвертувати {from_cc}→{to_cc}: {exc}"


# ── 2. Кредитний платіж ──────────────────────────────────────────


class LoanPaymentInput(BaseModel):
    """Параметри розрахунку ануїтетного платежу за кредитом."""

    model_config = ConfigDict(extra="forbid")

    principal: float = Field(description="Сума кредиту (тіло), наприклад 200000")
    annual_rate_pct: float = Field(
        description="Річна номінальна ставка у відсотках, наприклад 18.0"
    )
    term_months: int = Field(description="Строк кредиту в місяцях (1–360)")

    @field_validator("principal")
    @classmethod
    def principal_ok(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Сума кредиту має бути > 0")
        if v > 100_000_000:
            raise ValueError("Сума кредиту занадто велика")
        return v

    @field_validator("annual_rate_pct")
    @classmethod
    def rate_ok(cls, v: float) -> float:
        if v < 0 or v > 100:
            raise ValueError("Річна ставка має бути в діапазоні 0–100%")
        return v

    @field_validator("term_months")
    @classmethod
    def term_ok(cls, v: int) -> int:
        if not 1 <= v <= 360:
            raise ValueError("Строк має бути від 1 до 360 місяців")
        return v


@tool(args_schema=LoanPaymentInput)
def calculate_loan_payment(
    principal: float, annual_rate_pct: float, term_months: int
) -> str:
    """Розрахувати щомісячний ануїтетний платіж за кредитом.

    Використовуйте, коли користувач питає про кредит, іпотеку чи розстрочку:
    потрібні сума, річна ставка (%) і строк у місяцях.
    Формула — класичний ануїтет; також повертає орієнтовну переплату.

    Args:
        principal: Сума кредиту.
        annual_rate_pct: Річна ставка у відсотках.
        term_months: Кількість місяців.

    Returns:
        Текст із місячним платежем, загальною сумою виплат і переплатою.
    """
    if annual_rate_pct == 0:
        monthly = principal / term_months
    else:
        r = (annual_rate_pct / 100.0) / 12.0
        factor = (1 + r) ** term_months
        monthly = principal * r * factor / (factor - 1)

    total = monthly * term_months
    overpay = total - principal
    return (
        f"Ануїтет: {monthly:.2f} / міс. "
        f"(кредит {principal:.2f}, {annual_rate_pct}% річних, {term_months} міс.). "
        f"Усього до сплати ≈ {total:.2f}, переплата ≈ {overpay:.2f}."
    )


# ── 3. Складні відсотки ──────────────────────────────────────────


class CompoundInterestInput(BaseModel):
    """Параметри розрахунку складних відсотків (депозит / інвестиція)."""

    model_config = ConfigDict(extra="forbid")

    principal: float = Field(description="Початкова сума внеску")
    annual_rate_pct: float = Field(description="Річна ставка у відсотках")
    years: float = Field(description="Термін у роках (може бути дробовим, напр. 2.5)")
    compounds_per_year: int = Field(
        default=12,
        description="Частота капіталізації на рік: 1=рік, 4=квартал, 12=місяць",
    )

    @field_validator("principal")
    @classmethod
    def principal_ok(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Початкова сума має бути > 0")
        return v

    @field_validator("annual_rate_pct")
    @classmethod
    def rate_ok(cls, v: float) -> float:
        if v < 0 or v > 100:
            raise ValueError("Річна ставка має бути в діапазоні 0–100%")
        return v

    @field_validator("years")
    @classmethod
    def years_ok(cls, v: float) -> float:
        if v <= 0 or v > 100:
            raise ValueError("Термін має бути в діапазоні (0; 100] років")
        return v

    @field_validator("compounds_per_year")
    @classmethod
    def compounds_ok(cls, v: int) -> int:
        if v not in (1, 2, 4, 12, 365):
            raise ValueError("compounds_per_year має бути одним із: 1, 2, 4, 12, 365")
        return v


@tool(args_schema=CompoundInterestInput)
def estimate_compound_interest(
    principal: float,
    annual_rate_pct: float,
    years: float,
    compounds_per_year: int = 12,
) -> str:
    """Оцінити кінцеву суму за складними відсотками.

    Використовуйте для депозитів і довгострокових внесків, коли важлива
    капіталізація (місячна, квартальна тощо), а не простий відсоток.

    Args:
        principal: Початкова сума.
        annual_rate_pct: Річна ставка %.
        years: Кількість років.
        compounds_per_year: Частота капіталізації (1/2/4/12/365).

    Returns:
        Кінцева сума, прибуток і параметри розрахунку.
    """
    r = annual_rate_pct / 100.0
    n = compounds_per_year
    final = principal * (1 + r / n) ** (n * years)
    profit = final - principal
    return (
        f"Складні %: {principal:.2f} → {final:.2f} за {years} р. "
        f"({annual_rate_pct}% річних, капіталізація {n}×/рік). "
        f"Прибуток ≈ {profit:.2f}."
    )


# ── 4. Пошук депозитних пропозицій (демо-каталог) ────────────────


class DepositSearchInput(BaseModel):
    """Фільтри пошуку депозитних пропозицій у демо-каталозі."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    currency: str = Field(
        default="UAH",
        description='Валюта депозиту: "UAH", "USD" або "EUR"',
    )
    min_amount: float = Field(
        default=0.0,
        description="Мінімальна сума, яку планує вкласти клієнт (≥ 0)",
    )
    max_term_months: int = Field(
        default=24,
        description="Максимальний прийнятний строк у місяцях (1–60)",
    )

    @field_validator("currency", mode="before")
    @classmethod
    def currency_ok(cls, v: object) -> str:
        code = _normalize_currency(str(v))
        if code not in {"UAH", "USD", "EUR"}:
            raise ValueError('Валюта депозиту має бути однією з: UAH, USD, EUR')
        return code

    @field_validator("min_amount")
    @classmethod
    def amount_ok(cls, v: float) -> float:
        if v < 0:
            raise ValueError("min_amount не може бути від'ємним")
        return v

    @field_validator("max_term_months")
    @classmethod
    def term_ok(cls, v: int) -> int:
        if not 1 <= v <= 60:
            raise ValueError("max_term_months має бути від 1 до 60")
        return v


@tool(args_schema=DepositSearchInput)
def search_deposit_offers(
    currency: str = "UAH",
    min_amount: float = 0.0,
    max_term_months: int = 24,
) -> str:
    """Знайти варіанти депозитів у демо-каталозі банків.

    Використовуйте, коли користувач питає, куди покласти кошти під відсотки,
    порівнює ставки або шукає депозит у певній валюті/на певний строк.
    Це НАВЧАЛЬНИЙ каталог (не актуальні тарифи банків і не персональна порада).

    Args:
        currency: UAH, USD або EUR.
        min_amount: Сума вкладу клієнта (відфільтрує продукти з вищим мінімумом).
        max_term_months: Максимальний строк у місяцях.

    Returns:
        Список підходящих пропозицій, відсортованих за ставкою (спадання).
    """
    currency = _normalize_currency(currency)
    # min_amount=0 → не фільтруємо за мінімумом банку;
    # інакше продукт підходить, якщо його мін. внесок ≤ суми клієнта.
    matches = [
        item
        for item in DEPOSIT_CATALOG
        if item["currency"] == currency
        and item["term_months"] <= max_term_months
        and (min_amount == 0 or item["min_amount"] <= min_amount)
    ]
    matches = sorted(matches, key=lambda x: x["annual_rate_pct"], reverse=True)
    if not matches:
        return (
            f"Немає пропозицій для currency={currency}, "
            f"min_amount={min_amount}, max_term_months={max_term_months}."
        )

    lines = [
        f"{i}. {d['bank']} — {d['product']}: {d['annual_rate_pct']}% річних, "
        f"{d['term_months']} міс., мін. {d['min_amount']:.0f} {d['currency']}"
        for i, d in enumerate(matches, start=1)
    ]
    header = (
        f"Знайдено {len(matches)} депозит(ів) "
        f"(демо-каталог, не є фінансовою порадою):\n"
    )
    return header + "\n".join(lines)


# ── Експорт для агента ───────────────────────────────────────────

ALL_TOOLS = [
    get_exchange_rate,
    calculate_loan_payment,
    estimate_compound_interest,
    search_deposit_offers,
]
