from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.ledger.currencies.service import require_active_currency
from app.ledger.errors import FX_RATE_EXISTS, FX_RATE_INVALID, FX_RATE_NOT_FOUND
from app.ledger.fx.models import FxRate
from app.ledger.fx.schemas import FxRateCreate
from app.ledger.money import RATE_LIMIT, invert_rate, quantize_rate


async def create_manual_rate(db: AsyncSession, data: FxRateCreate) -> FxRate:
    """Store a manual exchange rate for a currency pair and date."""
    await require_active_currency(db, data.base_currency)
    await require_active_currency(db, data.quote_currency)
    if data.base_currency == data.quote_currency and data.rate != Decimal("1"):
        raise AppError(FX_RATE_INVALID, "A same-currency rate must equal 1", status_code=422)
    if data.rate <= 0 or abs(data.rate) >= RATE_LIMIT:
        raise AppError(
            FX_RATE_INVALID, "Exchange rate must be positive and in range", status_code=422
        )
    rate = quantize_rate(data.rate)
    if rate <= 0:
        raise AppError(FX_RATE_INVALID, "Exchange rate must be positive", status_code=422)
    row = FxRate(
        date=data.date,
        base_currency=data.base_currency,
        quote_currency=data.quote_currency,
        rate=rate,
        source=data.source,
        is_manual=True,
        fetched_at=datetime.now(UTC),
    )
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(FX_RATE_EXISTS, "Exchange rate already exists", status_code=409) from exc
    await db.refresh(row)
    return row


async def list_rates(
    db: AsyncSession,
    *,
    base_currency: str | None = None,
    quote_currency: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[FxRate]:
    """List stored exchange rates, newest first."""
    query = select(FxRate)
    if base_currency is not None:
        query = query.where(FxRate.base_currency == base_currency)
    if quote_currency is not None:
        query = query.where(FxRate.quote_currency == quote_currency)
    result = await db.execute(
        query.order_by(FxRate.date.desc(), FxRate.fetched_at.desc(), FxRate.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def _latest_rate(
    db: AsyncSession,
    base_currency: str,
    quote_currency: str,
    on_date: date,
) -> FxRate | None:
    """Return the preferred stored rate for a pair at or before a date."""
    result = await db.execute(
        select(FxRate)
        .where(
            FxRate.base_currency == base_currency,
            FxRate.quote_currency == quote_currency,
            FxRate.date <= on_date,
        )
        .order_by(
            FxRate.is_manual.desc(),
            FxRate.date.desc(),
            FxRate.fetched_at.desc().nullslast(),
            FxRate.id.desc(),
        )
        .limit(1)
    )
    return result.scalar_one_or_none()


async def resolve_rate(
    db: AsyncSession,
    base_currency: str,
    quote_currency: str,
    on_date: date,
) -> Decimal:
    """Return a direct or inverse rate for converting a base amount to a quote amount."""
    if base_currency == quote_currency:
        return Decimal("1")
    direct = await _latest_rate(db, base_currency, quote_currency, on_date)
    if direct is not None:
        return direct.rate
    inverse = await _latest_rate(db, quote_currency, base_currency, on_date)
    if inverse is not None:
        return invert_rate(inverse.rate)
    raise AppError(FX_RATE_NOT_FOUND, "Exchange rate is unavailable", status_code=503)
