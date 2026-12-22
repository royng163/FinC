from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.ledger.accounts import service as accounts_service
from app.ledger.accounts.models import Account
from app.ledger.books.models import Book
from app.ledger.currencies.service import require_active_currency
from app.ledger.enums import AccountType
from app.ledger.fx import service as fx_service
from app.ledger.money import compute_base_amount, quantize_money
from app.ledger.transactions.models import Posting, Transaction


@dataclass(frozen=True)
class AccountBalance:
    """Native and user-base balance for one private account."""

    account_id: uuid.UUID
    currency: str
    amount: Decimal
    base_amount: Decimal
    base_currency: str


@dataclass(frozen=True)
class CategoryBalance:
    """Book-base balance for one category."""

    category_id: uuid.UUID
    book_id: uuid.UUID
    base_amount: Decimal
    base_currency: str


def _as_decimal(value: object) -> Decimal:
    """Convert a SQL aggregate result to Decimal without using float."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


async def _native_balance(db: AsyncSession, account: Account) -> Decimal:
    """Sum non-voided postings in the account's own scope."""
    query = (
        select(func.coalesce(func.sum(Posting.amount), 0))
        .select_from(Posting)
        .join(Transaction, Transaction.id == Posting.transaction_id)
        .where(
            Posting.account_id == account.id,
            Transaction.voided_at.is_(None),
        )
    )
    if account.user_id is not None:
        query = query.where(Transaction.created_by_user_id == account.user_id)
    else:
        query = query.where(Transaction.book_id == account.book_id)
    result = await db.execute(query)
    return _as_decimal(result.scalar_one())


async def account_balance(
    db: AsyncSession,
    user: User,
    account_id: uuid.UUID,
) -> AccountBalance:
    """Return a private account's native balance and current user-base equivalent."""
    account = await accounts_service.get_account(
        db,
        account_id,
        user_id=user.id,
        book_id=None,
    )
    account_currency = await require_active_currency(db, account.currency or user.base_currency)
    user_currency = await require_active_currency(db, user.base_currency)
    amount = quantize_money(await _native_balance(db, account), account_currency.decimals)
    rate = await fx_service.resolve_rate(
        db,
        account_currency.code,
        user_currency.code,
        datetime.now(UTC).date(),
    )
    base_amount = compute_base_amount(amount, rate, user_currency.decimals)
    return AccountBalance(
        account_id=account.id,
        currency=account_currency.code,
        amount=amount,
        base_amount=base_amount,
        base_currency=user_currency.code,
    )


async def net_worth(db: AsyncSession, user: User) -> Decimal:
    """Return net worth from private asset and liability balances in user base currency."""
    user_currency = await require_active_currency(db, user.base_currency)
    result = await db.execute(
        select(Account)
        .where(
            Account.user_id == user.id,
            Account.book_id.is_(None),
            Account.type.in_((AccountType.ASSET, AccountType.LIABILITY)),
        )
        .order_by(Account.id)
    )
    total = Decimal("0")
    for account in result.scalars().all():
        account_currency = await require_active_currency(
            db,
            account.currency or user_currency.code,
        )
        amount = quantize_money(
            await _native_balance(db, account),
            account_currency.decimals,
        )
        rate = await fx_service.resolve_rate(
            db,
            account_currency.code,
            user_currency.code,
            datetime.now(UTC).date(),
        )
        total += compute_base_amount(amount, rate, user_currency.decimals)
    return quantize_money(total, user_currency.decimals)


async def category_balance(
    db: AsyncSession,
    book: Book,
    category_id: uuid.UUID,
) -> CategoryBalance:
    """Return one category's balance in the book base currency."""
    category = await accounts_service.get_account(
        db,
        category_id,
        user_id=None,
        book_id=book.id,
    )
    base_currency = await require_active_currency(db, book.base_currency)
    result = await db.execute(
        select(func.coalesce(func.sum(Posting.base_amount), 0))
        .select_from(Posting)
        .join(Transaction, Transaction.id == Posting.transaction_id)
        .where(
            Posting.account_id == category.id,
            Transaction.book_id == book.id,
            Transaction.voided_at.is_(None),
        )
    )
    return CategoryBalance(
        category_id=category.id,
        book_id=book.id,
        base_amount=quantize_money(
            _as_decimal(result.scalar_one()),
            base_currency.decimals,
        ),
        base_currency=base_currency.code,
    )


async def list_category_balances(
    db: AsyncSession,
    book: Book,
) -> list[CategoryBalance]:
    """Return all book category balances in the book base currency."""
    base_currency = await require_active_currency(db, book.base_currency)
    categories_result = await db.execute(
        select(Account)
        .where(
            Account.book_id == book.id,
            Account.user_id.is_(None),
            Account.type.in_((AccountType.INCOME, AccountType.EXPENSE)),
        )
        .order_by(Account.sort_order, Account.name, Account.id)
    )
    totals_result = await db.execute(
        select(Posting.account_id, func.coalesce(func.sum(Posting.base_amount), 0))
        .join(Transaction, Transaction.id == Posting.transaction_id)
        .where(
            Transaction.book_id == book.id,
            Transaction.voided_at.is_(None),
        )
        .group_by(Posting.account_id)
    )
    totals = {account_id: _as_decimal(total) for account_id, total in totals_result.all()}
    return [
        CategoryBalance(
            category_id=category.id,
            book_id=book.id,
            base_amount=quantize_money(
                totals.get(category.id, Decimal("0")),
                base_currency.decimals,
            ),
            base_currency=base_currency.code,
        )
        for category in categories_result.scalars().all()
    ]
