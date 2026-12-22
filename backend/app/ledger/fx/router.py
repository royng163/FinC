from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from app.auth.dependencies import CurrentUser, DbSession
from app.ledger.fx import service
from app.ledger.fx.schemas import FxRateCreate, FxRateListResponse, FxRateResponse

router = APIRouter(prefix="/api/v1/fx-rates", tags=["marketdata"])


@router.post("", response_model=FxRateResponse, status_code=status.HTTP_201_CREATED)
async def create_manual_rate(
    data: FxRateCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
) -> FxRateResponse:
    """Store a manual exchange rate for a currency pair and date."""
    rate = await service.create_manual_rate(db, data)
    response.headers["Location"] = f"/api/v1/fx-rates/{rate.id}"
    return FxRateResponse.model_validate(rate)


@router.get("", response_model=FxRateListResponse)
async def list_rates(
    user: CurrentUser,
    db: DbSession,
    base_currency: str | None = Query(default=None, alias="base"),
    quote_currency: str | None = Query(default=None, alias="quote"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> FxRateListResponse:
    """List stored exchange rates, newest first."""
    rates = await service.list_rates(
        db,
        base_currency=base_currency,
        quote_currency=quote_currency,
        limit=limit,
        offset=offset,
    )
    return FxRateListResponse(items=[FxRateResponse.model_validate(rate) for rate in rates])
