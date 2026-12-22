from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.ledger.accounts.models import Account
from app.ledger.accounts.schemas import AccountCreate, AccountUpdate
from app.ledger.currencies.service import require_active_currency
from app.ledger.enums import AccountType
from app.ledger.errors import (
    ACCOUNT_ARCHIVED,
    ACCOUNT_CURRENCY_FORBIDDEN,
    ACCOUNT_CURRENCY_REQUIRED,
    ACCOUNT_EXISTS,
    ACCOUNT_ID_CONFLICT,
    ACCOUNT_NOT_FOUND,
    ACCOUNT_PARENT_INVALID,
    ACCOUNT_TYPE_INVALID,
    ACCOUNT_TYPE_MISMATCH,
)

BALANCE_TYPES = frozenset({AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY})
CATEGORY_TYPES = frozenset({AccountType.INCOME, AccountType.EXPENSE})
CURRENCY_TYPES = BALANCE_TYPES


def _scope_filter(
    statement: Select[Account], *, user_id: uuid.UUID | None, book_id: uuid.UUID | None
) -> Select[Account]:
    """Apply the user-private or book-category ownership filter."""
    if user_id is not None:
        return statement.where(Account.user_id == user_id, Account.book_id.is_(None))
    if book_id is not None:
        return statement.where(Account.book_id == book_id, Account.user_id.is_(None))
    raise ValueError("account scope requires user_id or book_id")


def _same_scope(
    account: Account,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
) -> bool:
    """Check whether an account row belongs to the requested scope."""
    if user_id is not None:
        return account.user_id == user_id and account.book_id is None
    return account.book_id == book_id and account.user_id is None


async def _get_account(
    db: AsyncSession,
    account_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
) -> Account:
    """Return an account scoped to the user or book or raise not-found."""
    query = _scope_filter(select(Account), user_id=user_id, book_id=book_id)
    result = await db.execute(query.where(Account.id == account_id))
    account = result.scalar_one_or_none()
    if account is None:
        raise AppError(ACCOUNT_NOT_FOUND, "Account not found", status_code=404)
    return account


def _validate_allowed_type(
    account_type: AccountType, allowed_types: frozenset[AccountType]
) -> None:
    """Reject an account type that is invalid for the endpoint scope."""
    if account_type not in allowed_types:
        raise AppError(
            ACCOUNT_TYPE_INVALID,
            "Account type is not valid for this resource",
            status_code=422,
        )


async def _validate_currency(
    db: AsyncSession,
    account_type: AccountType,
    currency: str | None,
) -> None:
    """Enforce and validate the currency rule for the account type."""
    if account_type in CURRENCY_TYPES:
        if currency is None:
            raise AppError(
                ACCOUNT_CURRENCY_REQUIRED,
                "Currency is required for asset, liability, and equity accounts",
                status_code=422,
            )
        await require_active_currency(db, currency)
    elif currency is not None:
        raise AppError(
            ACCOUNT_CURRENCY_FORBIDDEN,
            "Income and expense categories do not carry a currency",
            status_code=422,
        )


async def _validate_parent(
    db: AsyncSession,
    account_type: AccountType,
    parent_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
    account_id: uuid.UUID | None = None,
) -> Account:
    """Validate a parent belongs to the scope, matches type, and creates no cycle."""
    try:
        parent = await _get_account(db, parent_id, user_id=user_id, book_id=book_id)
    except AppError as exc:
        raise AppError(
            ACCOUNT_PARENT_INVALID, "Parent account is not in this scope", status_code=422
        ) from exc
    if parent.archived_at is not None:
        raise AppError(ACCOUNT_PARENT_INVALID, "Parent account is archived", status_code=422)
    if parent.type != account_type:
        raise AppError(
            ACCOUNT_TYPE_MISMATCH, "Parent account has a different type", status_code=422
        )
    cursor: uuid.UUID | None = parent.parent_id
    seen: set[uuid.UUID] = {parent.id}
    while cursor is not None:
        if cursor == account_id or cursor in seen:
            raise AppError(ACCOUNT_PARENT_INVALID, "Parent would create a cycle", status_code=422)
        seen.add(cursor)
        ancestor = await _get_account(db, cursor, user_id=user_id, book_id=book_id)
        cursor = ancestor.parent_id
    return parent


async def _ensure_unique_name(
    db: AsyncSession,
    name: str,
    parent_id: uuid.UUID | None,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """Reject a duplicate sibling account name within the scope."""
    query = _scope_filter(select(Account.id), user_id=user_id, book_id=book_id).where(
        Account.name == name
    )
    query = query.where(
        Account.parent_id.is_(None) if parent_id is None else Account.parent_id == parent_id
    )
    if exclude_id is not None:
        query = query.where(Account.id != exclude_id)
    if (await db.execute(query)).first() is not None:
        raise AppError(
            ACCOUNT_EXISTS, "Account name already exists under this parent", status_code=409
        )


async def list_accounts(
    db: AsyncSession,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
    account_type: AccountType | None = None,
    archived: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[Account]:
    """List accounts in the requested scope with archive and type filters."""
    query = _scope_filter(select(Account), user_id=user_id, book_id=book_id)
    if account_type is not None:
        query = query.where(Account.type == account_type)
    if archived:
        query = query.where(Account.archived_at.is_not(None))
    else:
        query = query.where(Account.archived_at.is_(None))
    result = await db.execute(
        query.order_by(Account.sort_order, Account.name, Account.id).limit(limit).offset(offset)
    )
    return list(result.scalars().all())


async def create_account(
    db: AsyncSession,
    data: AccountCreate,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
    allowed_types: frozenset[AccountType],
) -> tuple[Account, bool]:
    """Create an account or category, returning an existing row for a repeated UUID."""
    if data.id is not None:
        existing = await db.get(Account, data.id)
        if existing is not None:
            if _same_scope(existing, user_id=user_id, book_id=book_id):
                return existing, False
            raise AppError(ACCOUNT_ID_CONFLICT, "Account id is already in use", status_code=409)

    _validate_allowed_type(data.type, allowed_types)
    await _validate_currency(db, data.type, data.currency)
    if data.parent_id is not None:
        await _validate_parent(
            db,
            data.type,
            data.parent_id,
            user_id=user_id,
            book_id=book_id,
        )
    await _ensure_unique_name(
        db,
        data.name,
        data.parent_id,
        user_id=user_id,
        book_id=book_id,
    )

    account_id = data.id or uuid.uuid4()
    account = Account(
        id=account_id,
        user_id=user_id,
        book_id=book_id,
        parent_id=data.parent_id,
        name=data.name,
        type=data.type,
        subtype=data.subtype,
        currency=data.currency,
        icon=data.icon,
        color=data.color,
        sort_order=data.sort_order,
    )
    db.add(account)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        existing = await db.get(Account, account_id)
        if existing is not None:
            if _same_scope(existing, user_id=user_id, book_id=book_id):
                return existing, False
            raise AppError(
                ACCOUNT_ID_CONFLICT, "Account id is already in use", status_code=409
            ) from exc
        raise AppError(
            ACCOUNT_EXISTS, "Account name already exists under this parent", status_code=409
        ) from exc
    await db.refresh(account)
    return account, True


async def get_account(
    db: AsyncSession,
    account_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
) -> Account:
    """Return one scoped account, including archived rows."""
    return await _get_account(db, account_id, user_id=user_id, book_id=book_id)


async def update_account(
    db: AsyncSession,
    account_id: uuid.UUID,
    data: AccountUpdate,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
) -> Account:
    """Update editable metadata on an active scoped account."""
    account = await _get_account(db, account_id, user_id=user_id, book_id=book_id)
    if account.archived_at is not None:
        raise AppError(ACCOUNT_ARCHIVED, "Account is archived", status_code=409)

    fields = data.model_fields_set
    new_parent_id = account.parent_id
    if "parent_id" in fields:
        new_parent_id = data.parent_id
        if new_parent_id is not None:
            await _validate_parent(
                db,
                account.type,
                new_parent_id,
                user_id=user_id,
                book_id=book_id,
                account_id=account.id,
            )
    if "name" in fields and data.name is not None:
        new_name = data.name
    else:
        new_name = account.name
    if new_name != account.name or new_parent_id != account.parent_id:
        await _ensure_unique_name(
            db,
            new_name,
            new_parent_id,
            user_id=user_id,
            book_id=book_id,
            exclude_id=account.id,
        )

    account.parent_id = new_parent_id
    account.name = new_name
    if "icon" in fields:
        account.icon = data.icon
    if "color" in fields:
        account.color = data.color
    if "sort_order" in fields and data.sort_order is not None:
        account.sort_order = data.sort_order
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            ACCOUNT_EXISTS, "Account name already exists under this parent", status_code=409
        ) from exc
    await db.refresh(account)
    return account


async def archive_account(
    db: AsyncSession,
    account_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    book_id: uuid.UUID | None,
) -> None:
    """Archive a scoped account idempotently."""
    account = await _get_account(db, account_id, user_id=user_id, book_id=book_id)
    if account.archived_at is None:
        account.archived_at = datetime.now(UTC)
        await db.commit()
