from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Query, Response, status

from app.auth.dependencies import CurrentUser, DbSession
from app.ledger.dependencies import BookCtx, WritableBookCtx
from app.ledger.enums import TransactionKind
from app.ledger.money import quantize_money, quantize_rate
from app.ledger.tags.schemas import TagResponse
from app.ledger.transactions import service
from app.ledger.transactions.schemas import (
    PostingResponse,
    RefundRequest,
    ReverseRequest,
    TransactionCreate,
    TransactionListResponse,
    TransactionResponse,
    TransactionUpdate,
)

router = APIRouter(prefix="/api/v1/books/{book_id}/transactions", tags=["ledger"])


def _response(detail: service.TransactionDetail, viewer_id: uuid.UUID) -> TransactionResponse:
    """Build a transaction response, redacting other members' private account ids."""
    transaction = detail.transaction
    postings = []
    for posting in detail.postings:
        account_owner = detail.account_owners.get(posting.account_id)
        visible = account_owner is None or account_owner == viewer_id
        currency_decimals = detail.currency_decimals.get(posting.currency, 18)
        postings.append(
            PostingResponse(
                id=posting.id,
                transaction_id=posting.transaction_id,
                account_id=posting.account_id if visible else None,
                amount=quantize_money(posting.amount, currency_decimals),
                currency=posting.currency,
                base_amount=quantize_money(posting.base_amount, detail.base_decimals),
                fx_rate=quantize_rate(posting.fx_rate),
                created_at=posting.created_at,
            )
        )
    return TransactionResponse(
        id=transaction.id,
        book_id=transaction.book_id,
        created_by_user_id=transaction.created_by_user_id,
        date=transaction.date,
        description=transaction.description,
        payee=transaction.payee,
        note=transaction.note,
        kind=transaction.kind,
        voided_at=transaction.voided_at,
        reversal_of_id=transaction.reversal_of_id,
        refund_of_id=transaction.refund_of_id,
        created_at=transaction.created_at,
        updated_at=transaction.updated_at,
        postings=postings,
        tags=[TagResponse.model_validate(tag) for tag in detail.tags],
    )


@router.post(
    "",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_transaction(
    data: TransactionCreate,
    response: Response,
    context: WritableBookCtx,
    user: CurrentUser,
    db: DbSession,
) -> TransactionResponse:
    """Create a balanced transaction or return the existing transaction for a repeated UUID."""
    detail, created = await service.create_transaction(db, context.book, user.id, data)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    response.headers["Location"] = (
        f"/api/v1/books/{context.book.id}/transactions/{detail.transaction.id}"
    )
    return _response(detail, user.id)


@router.get("", response_model=TransactionListResponse)
async def list_transactions(
    context: BookCtx,
    user: CurrentUser,
    db: DbSession,
    account_ids: list[uuid.UUID] | None = Query(default=None, alias="account_id"),
    category_ids: list[uuid.UUID] | None = Query(default=None, alias="category_id"),
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    transaction_type: TransactionKind | None = Query(default=None, alias="type"),
    tag: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(50, ge=1, le=200),
) -> TransactionListResponse:
    """List book transactions with filters and cursor pagination."""
    details, next_cursor = await service.list_transactions(
        db,
        context.book,
        account_ids=account_ids,
        category_ids=category_ids,
        date_from=date_from,
        date_to=date_to,
        kind=transaction_type,
        tag=tag,
        cursor=cursor,
        limit=limit,
    )
    return TransactionListResponse(
        items=[_response(detail, user.id) for detail in details],
        next_cursor=next_cursor,
    )


@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: uuid.UUID,
    context: BookCtx,
    user: CurrentUser,
    db: DbSession,
) -> TransactionResponse:
    """Return one transaction with postings and tags."""
    detail = await service.get_transaction(db, context.book.id, transaction_id)
    return _response(detail, user.id)


@router.patch("/{transaction_id}", response_model=TransactionResponse)
async def update_transaction(
    transaction_id: uuid.UUID,
    data: TransactionUpdate,
    context: WritableBookCtx,
    user: CurrentUser,
    db: DbSession,
) -> TransactionResponse:
    """Change metadata fields; amounts, accounts, and dates are not editable."""
    detail = await service.update_transaction(
        db,
        context.book,
        user.id,
        transaction_id,
        data,
    )
    return _response(detail, user.id)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def void_transaction(
    transaction_id: uuid.UUID,
    context: WritableBookCtx,
    user: CurrentUser,
    db: DbSession,
) -> Response:
    """Void a transaction without deleting its rows; creator only."""
    await service.void_transaction(db, context.book.id, user.id, transaction_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{transaction_id}/reverse",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_transaction(
    transaction_id: uuid.UUID,
    data: ReverseRequest,
    response: Response,
    context: WritableBookCtx,
    user: CurrentUser,
    db: DbSession,
) -> TransactionResponse:
    """Create a reversal transaction linked to the original; creator only."""
    detail = await service.reverse_transaction(
        db,
        context.book,
        user.id,
        transaction_id,
        data,
    )
    response.headers["Location"] = (
        f"/api/v1/books/{context.book.id}/transactions/{detail.transaction.id}"
    )
    return _response(detail, user.id)


@router.post(
    "/{transaction_id}/refund",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def refund_transaction(
    transaction_id: uuid.UUID,
    data: RefundRequest,
    response: Response,
    context: WritableBookCtx,
    user: CurrentUser,
    db: DbSession,
) -> TransactionResponse:
    """Create a linked partial refund transaction; creator only."""
    detail = await service.refund_transaction(
        db,
        context.book,
        user.id,
        transaction_id,
        data,
    )
    response.headers["Location"] = (
        f"/api/v1/books/{context.book.id}/transactions/{detail.transaction.id}"
    )
    return _response(detail, user.id)
