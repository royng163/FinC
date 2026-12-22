from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response, status

from app.auth.dependencies import CurrentUser, DbSession
from app.ledger.accounts import service
from app.ledger.accounts.schemas import (
    AccountCreate,
    AccountListResponse,
    AccountResponse,
    AccountUpdate,
)
from app.ledger.enums import AccountType

router = APIRouter(prefix="/api/v1/accounts", tags=["ledger"])


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(
    data: AccountCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
) -> AccountResponse:
    """Create a private balance account or return the existing row for a repeated UUID."""
    account, created = await service.create_account(
        db,
        data,
        user_id=user.id,
        book_id=None,
        allowed_types=service.BALANCE_TYPES,
    )
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    response.headers["Location"] = f"/api/v1/accounts/{account.id}"
    return AccountResponse.model_validate(account)


@router.get("", response_model=AccountListResponse)
async def list_accounts(
    user: CurrentUser,
    db: DbSession,
    account_type: AccountType | None = Query(default=None, alias="type"),
    archived: bool = Query(default=False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> AccountListResponse:
    """List the caller's private accounts, filtered by type and archive state."""
    accounts = await service.list_accounts(
        db,
        user_id=user.id,
        book_id=None,
        account_type=account_type,
        archived=archived,
        limit=limit,
        offset=offset,
    )
    return AccountListResponse(
        items=[AccountResponse.model_validate(account) for account in accounts],
    )


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(
    account_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> AccountResponse:
    """Return one private account, including an archived account."""
    account = await service.get_account(db, account_id, user_id=user.id, book_id=None)
    return AccountResponse.model_validate(account)


@router.patch("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: uuid.UUID,
    data: AccountUpdate,
    user: CurrentUser,
    db: DbSession,
) -> AccountResponse:
    """Change editable metadata on a private account."""
    account = await service.update_account(
        db,
        account_id,
        data,
        user_id=user.id,
        book_id=None,
    )
    return AccountResponse.model_validate(account)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_account(
    account_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> Response:
    """Archive a private account without removing its history."""
    await service.archive_account(db, account_id, user_id=user.id, book_id=None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
