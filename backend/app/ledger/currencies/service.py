from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.ledger.currencies.models import Currency
from app.ledger.errors import CURRENCY_INVALID


async def require_active_currency(db: AsyncSession, code: str) -> Currency:
    """Return an active currency or raise a validation error."""
    currency = await db.get(Currency, code)
    if currency is None or not currency.is_active:
        raise AppError(CURRENCY_INVALID, "Unknown currency code", status_code=422)
    return currency
