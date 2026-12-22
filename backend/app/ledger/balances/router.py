from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.auth.dependencies import CurrentUser, DbSession
from app.ledger.balances import service
from app.ledger.balances.schemas import (
    AccountBalanceResponse,
    CategoryBalanceListResponse,
    CategoryBalanceResponse,
    NetWorthResponse,
)
from app.ledger.dependencies import BookCtx

router = APIRouter(tags=["ledger"])


@router.get("/api/v1/accounts/{account_id}/balance", response_model=AccountBalanceResponse)
async def account_balance(
    account_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> AccountBalanceResponse:
    """Return the current native and user-base balance for a private account."""
    balance = await service.account_balance(db, user, account_id)
    return AccountBalanceResponse(
        account_id=balance.account_id,
        currency=balance.currency,
        amount=balance.amount,
        base_amount=balance.base_amount,
        base_currency=balance.base_currency,
    )


@router.get("/api/v1/net-worth", response_model=NetWorthResponse)
async def net_worth(user: CurrentUser, db: DbSession) -> NetWorthResponse:
    """Return net worth from private asset and liability balances."""
    return NetWorthResponse(amount=await service.net_worth(db, user), currency=user.base_currency)


@router.get(
    "/api/v1/books/{book_id}/categories/balances",
    response_model=CategoryBalanceListResponse,
)
async def list_category_balances(
    context: BookCtx,
    db: DbSession,
) -> CategoryBalanceListResponse:
    """Return all category balances in the book base currency."""
    balances = await service.list_category_balances(db, context.book)
    return CategoryBalanceListResponse(
        items=[
            CategoryBalanceResponse(
                category_id=balance.category_id,
                book_id=balance.book_id,
                amount=None,
                base_amount=balance.base_amount,
                base_currency=balance.base_currency,
            )
            for balance in balances
        ],
    )


@router.get(
    "/api/v1/books/{book_id}/categories/{category_id}/balance",
    response_model=CategoryBalanceResponse,
)
async def category_balance(
    category_id: uuid.UUID,
    context: BookCtx,
    db: DbSession,
) -> CategoryBalanceResponse:
    """Return one category balance in the book base currency."""
    balance = await service.category_balance(db, context.book, category_id)
    return CategoryBalanceResponse(
        category_id=balance.category_id,
        book_id=balance.book_id,
        amount=None,
        base_amount=balance.base_amount,
        base_currency=balance.base_currency,
    )
