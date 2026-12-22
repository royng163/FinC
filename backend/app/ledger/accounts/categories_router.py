from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response, status

from app.auth.dependencies import DbSession
from app.ledger.accounts import service
from app.ledger.accounts.schemas import (
    AccountCreate,
    AccountListResponse,
    AccountResponse,
    AccountUpdate,
)
from app.ledger.dependencies import BookCtx, WritableBookCtx
from app.ledger.enums import AccountType

router = APIRouter(prefix="/api/v1/books/{book_id}/categories", tags=["ledger"])


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    data: AccountCreate,
    response: Response,
    context: WritableBookCtx,
    db: DbSession,
) -> AccountResponse:
    """Create a book category or return the existing row for a repeated UUID."""
    category, created = await service.create_account(
        db,
        data,
        user_id=None,
        book_id=context.book.id,
        allowed_types=service.CATEGORY_TYPES,
    )
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    response.headers["Location"] = f"/api/v1/books/{context.book.id}/categories/{category.id}"
    return AccountResponse.model_validate(category)


@router.get("", response_model=AccountListResponse)
async def list_categories(
    context: BookCtx,
    db: DbSession,
    category_type: AccountType | None = Query(default=None, alias="type"),
    archived: bool = Query(default=False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> AccountListResponse:
    """List categories in a book, filtered by type and archive state."""
    categories = await service.list_accounts(
        db,
        user_id=None,
        book_id=context.book.id,
        account_type=category_type,
        archived=archived,
        limit=limit,
        offset=offset,
    )
    return AccountListResponse(
        items=[AccountResponse.model_validate(category) for category in categories],
    )


@router.get("/{category_id}", response_model=AccountResponse)
async def get_category(
    category_id: uuid.UUID,
    context: BookCtx,
    db: DbSession,
) -> AccountResponse:
    """Return one book category, including an archived category."""
    category = await service.get_account(
        db,
        category_id,
        user_id=None,
        book_id=context.book.id,
    )
    return AccountResponse.model_validate(category)


@router.patch("/{category_id}", response_model=AccountResponse)
async def update_category(
    category_id: uuid.UUID,
    data: AccountUpdate,
    context: WritableBookCtx,
    db: DbSession,
) -> AccountResponse:
    """Change editable metadata on a book category."""
    category = await service.update_account(
        db,
        category_id,
        data,
        user_id=None,
        book_id=context.book.id,
    )
    return AccountResponse.model_validate(category)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_category(
    category_id: uuid.UUID,
    context: WritableBookCtx,
    db: DbSession,
) -> Response:
    """Archive a book category without removing its history."""
    await service.archive_account(
        db,
        category_id,
        user_id=None,
        book_id=context.book.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
