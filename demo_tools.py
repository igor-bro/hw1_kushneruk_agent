"""Демонстрація успішних і неуспішних викликів tools (Завдання 1).

Запуск:
    python demo_tools.py
"""

from __future__ import annotations

from pydantic import ValidationError

from tools import (
    ExchangeRateInput,
    LoanPaymentInput,
    calculate_loan_payment,
    estimate_compound_interest,
    get_exchange_rate,
    search_deposit_offers,
)


def show_validation_errors() -> None:
    print("=== Валідація (очікувані помилки) ===")
    cases = [
        ("порожня/коротка валюта", lambda: ExchangeRateInput(from_currency="U", to_currency="USD")),
        ("від'ємна сума", lambda: ExchangeRateInput(from_currency="USD", to_currency="UAH", amount=-5)),
        ("строк кредиту 0", lambda: LoanPaymentInput(principal=1000, annual_rate_pct=10, term_months=0)),
    ]
    for title, fn in cases:
        try:
            fn()
            print(f"  FAIL [{title}]: помилки не було")
        except ValidationError as exc:
            msg = exc.errors()[0]["msg"]
            print(f"  OK  [{title}]: {msg}")


def show_success_calls() -> None:
    print("\n=== Успішні виклики ===")
    print("1) Кредит:")
    print(
        "  ",
        calculate_loan_payment.invoke(
            {"principal": 200_000, "annual_rate_pct": 18, "term_months": 36}
        ),
    )
    print("2) Складні %:")
    print(
        "  ",
        estimate_compound_interest.invoke(
            {
                "principal": 50_000,
                "annual_rate_pct": 12,
                "years": 5,
                "compounds_per_year": 12,
            }
        ),
    )
    print("3) Депозити UAH:")
    print(
        "  ",
        search_deposit_offers.invoke(
            {"currency": "UAH", "min_amount": 2000, "max_term_months": 12}
        ).replace("\n", "\n   "),
    )
    print("4) Курс НБУ USD→UAH:")
    print(
        "  ",
        get_exchange_rate.invoke(
            {"from_currency": "USD", "to_currency": "UAH", "amount": 100}
        ),
    )
    print("5) Курс Frankfurter USD→EUR:")
    print(
        "  ",
        get_exchange_rate.invoke(
            {"from_currency": "USD", "to_currency": "EUR", "amount": 100}
        ),
    )


if __name__ == "__main__":
    import sys

    # Windows-консоль часто в cp1252 — інакше print з кирилицею падає.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    show_validation_errors()
    show_success_calls()
