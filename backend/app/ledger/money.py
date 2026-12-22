from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

PRECISION = 38
SCALE = 18
MONEY_SCALE = Decimal("0.000000000000000001")
RATE_SCALE = MONEY_SCALE

MONEY_LIMIT = Decimal("100000000000000000000")
RATE_LIMIT = MONEY_LIMIT
DECIMAL_PRECISION = 80


class MoneyParseError(ValueError):
    """Raised when a decimal input is not a valid string representation."""


def parse_decimal_string(value: object) -> Decimal:
    """Parse a JSON money or rate string and reject non-string inputs."""
    if not isinstance(value, str):
        raise MoneyParseError("must be a string")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise MoneyParseError("must be a decimal string") from exc
    if not parsed.is_finite():
        raise MoneyParseError("must be finite")
    return parsed


def quantize_money(value: Decimal, decimals: int) -> Decimal:
    """Round a decimal amount to the currency's decimal places, half-up."""
    if decimals < 0 or decimals > SCALE:
        raise ValueError("currency decimals must be between 0 and 18")
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def quantize_rate(value: Decimal) -> Decimal:
    """Round an FX rate to the fixed eighteen-decimal rate scale, half-up."""
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        return value.quantize(RATE_SCALE, rounding=ROUND_HALF_UP)


def compute_base_amount(
    amount: Decimal,
    fx_rate: Decimal,
    base_decimals: int,
) -> Decimal:
    """Compute the posting value in the book base currency."""
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        return quantize_money(amount * fx_rate, base_decimals)


def invert_rate(value: Decimal) -> Decimal:
    """Invert a positive FX rate without losing intermediate precision."""
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        return quantize_rate(Decimal("1") / value)
