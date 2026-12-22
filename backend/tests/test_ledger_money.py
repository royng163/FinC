from __future__ import annotations

from decimal import Decimal

import pytest

from app.ledger.currencies.catalog import CURRENCIES
from app.ledger.money import (
    MoneyParseError,
    compute_base_amount,
    parse_decimal_string,
    quantize_money,
    quantize_rate,
)


def test_parse_decimal_accepts_strings() -> None:
    """Decimal strings parse without loss."""
    assert parse_decimal_string("10.50") == Decimal("10.50")
    assert parse_decimal_string("-0.00000001") == Decimal("-0.00000001")


@pytest.mark.parametrize("value", [10.5, 10, None, True, {"amount": "1"}])
def test_parse_decimal_rejects_non_strings(value: object) -> None:
    """JSON floats and other non-string inputs are rejected."""
    with pytest.raises(MoneyParseError):
        parse_decimal_string(value)


def test_parse_decimal_rejects_non_finite_and_malformed() -> None:
    """Non-finite and malformed strings raise a parse error."""
    for value in ("NaN", "Infinity", "-Infinity", "abc", ""):
        with pytest.raises(MoneyParseError):
            parse_decimal_string(value)


def test_quantize_money_uses_half_up_and_currency_decimals() -> None:
    """Currency decimals control rounding and use half-up."""
    assert quantize_money(Decimal("2.345"), 2) == Decimal("2.35")
    assert quantize_money(Decimal("1000"), 0) == Decimal("1000")
    assert quantize_money(Decimal("0.000000015"), 8) == Decimal("0.00000002")
    assert quantize_money(Decimal("1.0000000000000000005"), 18) == Decimal("1.000000000000000001")


def test_quantize_money_rejects_invalid_decimals() -> None:
    """Currency decimal precision must fit the NUMERIC(38, 18) scale."""
    with pytest.raises(ValueError):
        quantize_money(Decimal("1"), -1)
    with pytest.raises(ValueError):
        quantize_money(Decimal("1"), 19)


def test_quantize_rate_and_base_amount() -> None:
    """Rates use 18 decimals and base amounts use the book currency decimals."""
    assert quantize_rate(Decimal("1.1764705882352941176")) == Decimal("1.176470588235294118")
    assert compute_base_amount(Decimal("10"), Decimal("1.25"), 2) == Decimal("12.50")
    assert compute_base_amount(
        Decimal("0.00000001"),
        Decimal("100000"),
        2,
    ) == Decimal("0.00")
    assert compute_base_amount(
        Decimal("0.000000000000000001"),
        Decimal("1"),
        18,
    ) == Decimal("0.000000000000000001")


def test_large_precision_values_do_not_overflow_decimal_context() -> None:
    """Full NUMERIC(38, 18) precision survives multiplication and quantization."""
    assert quantize_rate(Decimal("10000000000")) == Decimal("10000000000.000000000000000000")
    assert compute_base_amount(Decimal("0.00000001"), Decimal("10000000000"), 2) == Decimal(
        "100.00"
    )
    assert quantize_money(Decimal("99999999999999999999.123456789012345678"), 18) == Decimal(
        "99999999999999999999.123456789012345678"
    )


def test_currency_catalog_fits_schema_constraints() -> None:
    """Currency catalog codes are unique and decimals fit the numeric schema."""
    assert len({currency.code for currency in CURRENCIES}) == len(CURRENCIES)
    assert all(0 <= currency.decimals <= 18 for currency in CURRENCIES)
    assert all(3 <= len(currency.code) <= 12 for currency in CURRENCIES)
