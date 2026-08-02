"""Unit-тести інструментів (Завдання 1).

Запуск:
    pytest test_tools.py -v
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tools import (
    CompoundInterestInput,
    DepositSearchInput,
    ExchangeRateInput,
    LoanPaymentInput,
    calculate_loan_payment,
    estimate_compound_interest,
    get_exchange_rate,
    search_deposit_offers,
)


# ── ExchangeRateInput / get_exchange_rate ────────────────────────


def test_exchange_validation_rejects_bad_currency():
    with pytest.raises(ValidationError):
        ExchangeRateInput(from_currency="US", to_currency="UAH", amount=10)


def test_exchange_validation_rejects_non_positive_amount():
    with pytest.raises(ValidationError):
        ExchangeRateInput(from_currency="USD", to_currency="UAH", amount=0)


def test_exchange_normalizes_currency_case():
    model = ExchangeRateInput(from_currency=" usd ", to_currency="uah", amount=1)
    assert model.from_currency == "USD"
    assert model.to_currency == "UAH"


@pytest.mark.network
def test_exchange_nbu_usd_to_uah():
    result = get_exchange_rate.invoke(
        {"from_currency": "USD", "to_currency": "UAH", "amount": 100}
    )
    assert "USD" in result and "UAH" in result
    assert "НБУ" in result
    assert "Помилка" not in result


@pytest.mark.network
def test_exchange_frankfurter_usd_to_eur():
    result = get_exchange_rate.invoke(
        {"from_currency": "USD", "to_currency": "EUR", "amount": 100}
    )
    assert "USD" in result and "EUR" in result
    assert "Frankfurter" in result
    assert "Помилка" not in result


# ── LoanPaymentInput / calculate_loan_payment ────────────────────


def test_loan_validation_rejects_negative_principal():
    with pytest.raises(ValidationError):
        LoanPaymentInput(principal=-1, annual_rate_pct=10, term_months=12)


def test_loan_validation_rejects_bad_term():
    with pytest.raises(ValidationError):
        LoanPaymentInput(principal=1000, annual_rate_pct=10, term_months=0)


def test_loan_payment_zero_rate():
    result = calculate_loan_payment.invoke(
        {"principal": 1200, "annual_rate_pct": 0, "term_months": 12}
    )
    assert "100.00" in result
    assert "переплата ≈ 0.00" in result


def test_loan_payment_typical():
    result = calculate_loan_payment.invoke(
        {"principal": 200_000, "annual_rate_pct": 18, "term_months": 36}
    )
    assert "Ануїтет" in result
    assert "200000.00" in result or "200000" in result


# ── CompoundInterestInput / estimate_compound_interest ───────────


def test_compound_validation_rejects_bad_compounds():
    with pytest.raises(ValidationError):
        CompoundInterestInput(
            principal=1000, annual_rate_pct=10, years=1, compounds_per_year=3
        )


def test_compound_interest_one_year_monthly():
    result = estimate_compound_interest.invoke(
        {
            "principal": 10_000,
            "annual_rate_pct": 12,
            "years": 1,
            "compounds_per_year": 12,
        }
    )
    assert "10000.00" in result
    assert "Прибуток" in result


# ── DepositSearchInput / search_deposit_offers ───────────────────


def test_deposit_validation_rejects_bad_currency():
    with pytest.raises(ValidationError):
        DepositSearchInput(currency="GBP", min_amount=0, max_term_months=12)


def test_deposit_search_uah():
    result = search_deposit_offers.invoke(
        {"currency": "UAH", "min_amount": 5000, "max_term_months": 12}
    )
    assert "ПриватБанк" in result or "Ощадбанк" in result
    assert "демо-каталог" in result


def test_deposit_search_no_matches():
    result = search_deposit_offers.invoke(
        {"currency": "USD", "min_amount": 1, "max_term_months": 1}
    )
    assert "Немає пропозицій" in result
