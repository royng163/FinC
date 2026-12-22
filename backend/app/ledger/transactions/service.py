from __future__ import annotations

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.ledger.accounts import service as accounts_service
from app.ledger.accounts.models import Account
from app.ledger.books.models import Book
from app.ledger.currencies.models import Currency
from app.ledger.currencies.service import require_active_currency
from app.ledger.enums import TransactionKind
from app.ledger.errors import (
    ACCOUNT_ARCHIVED,
    ALREADY_REVERSED,
    INVALID_CURSOR,
    POSTING_INVALID,
    REFUND_INVALID,
    TRANSACTION_FORBIDDEN,
    TRANSACTION_ID_CONFLICT,
    TRANSACTION_NOT_FOUND,
    TRANSACTION_REFUNDED,
    TRANSACTION_REVERSED,
    TRANSACTION_VOIDED,
    UNBALANCED,
)
from app.ledger.money import (
    MONEY_LIMIT,
    RATE_LIMIT,
    compute_base_amount,
    quantize_money,
    quantize_rate,
)
from app.ledger.tags import service as tags_service
from app.ledger.tags.models import Tag, TransactionTag
from app.ledger.transactions.models import Posting, Transaction
from app.ledger.transactions.schemas import (
    PostingCreate,
    RefundRequest,
    ReverseRequest,
    TransactionCreate,
    TransactionUpdate,
)


@dataclass(frozen=True)
class PostingSpec:
    """Validated posting values ready to insert."""

    account_id: uuid.UUID
    amount: Decimal
    currency: str
    base_amount: Decimal
    fx_rate: Decimal


@dataclass(frozen=True)
class TransactionDetail:
    """Transaction row with its postings, tags, and response metadata."""

    transaction: Transaction
    postings: list[Posting]
    tags: list[Tag]
    account_owners: dict[uuid.UUID, uuid.UUID | None]
    base_decimals: int
    currency_decimals: dict[str, int]


def _validate_money(
    value: Decimal,
    *,
    decimals: int,
    field: str,
) -> Decimal:
    """Quantize a money amount to currency precision and enforce the numeric range."""
    if abs(value) >= MONEY_LIMIT:
        raise AppError(POSTING_INVALID, f"{field} is out of range", status_code=422)
    quantized = quantize_money(value, decimals)
    if abs(quantized) >= MONEY_LIMIT:
        raise AppError(POSTING_INVALID, f"{field} is out of range", status_code=422)
    return quantized


def _validate_rate(value: Decimal) -> Decimal:
    """Quantize an FX rate to eighteen places and enforce validity and range."""
    if value <= 0 or abs(value) >= RATE_LIMIT:
        raise AppError(POSTING_INVALID, "fx_rate must be positive and in range", status_code=422)
    return quantize_rate(value)


async def _get_currency(
    db: AsyncSession,
    code: str,
    cache: dict[str, Currency],
) -> Currency:
    """Return an active currency using a per-transaction cache."""
    if code not in cache:
        cache[code] = await require_active_currency(db, code)
    return cache[code]


async def _prepare_posting_specs(
    db: AsyncSession,
    book: Book,
    creator_id: uuid.UUID,
    postings: list[PostingCreate],
    kind: TransactionKind,
) -> list[PostingSpec]:
    """Resolve accounts and build validated posting specs balanced in book base value."""
    if len(postings) < 2:
        raise AppError(POSTING_INVALID, "At least two postings are required", status_code=422)

    base_currency = await require_active_currency(db, book.base_currency)
    currency_cache: dict[str, Currency] = {base_currency.code: base_currency}
    specs: list[PostingSpec] = []

    for posting in postings:
        account = await db.get(Account, posting.account_id)
        if account is None:
            raise AppError(POSTING_INVALID, "Posting account is unavailable", status_code=422)

        if account.type in accounts_service.BALANCE_TYPES:
            if account.user_id != creator_id or account.book_id is not None:
                raise AppError(POSTING_INVALID, "Posting account is unavailable", status_code=422)
            if account.currency is None:
                raise AppError(POSTING_INVALID, "Account has no currency", status_code=422)
            currency_code = account.currency
            if posting.currency is not None and posting.currency != currency_code:
                raise AppError(
                    POSTING_INVALID,
                    "Posting currency does not match the account currency",
                    status_code=422,
                )
        elif account.type in accounts_service.CATEGORY_TYPES:
            if account.book_id != book.id or account.user_id is not None:
                raise AppError(POSTING_INVALID, "Posting account is unavailable", status_code=422)
            if kind == TransactionKind.TRANSFER:
                raise AppError(
                    POSTING_INVALID,
                    "Transfer postings must use asset, liability, or equity accounts",
                    status_code=422,
                )
            currency_code = posting.currency or book.base_currency
        else:
            raise AppError(POSTING_INVALID, "Posting account is unavailable", status_code=422)

        if account.archived_at is not None:
            raise AppError(ACCOUNT_ARCHIVED, "Account is archived", status_code=409)

        currency = await _get_currency(db, currency_code, currency_cache)
        amount = _validate_money(
            posting.amount,
            decimals=currency.decimals,
            field="amount",
        )
        if amount == 0:
            raise AppError(POSTING_INVALID, "Posting amount cannot be zero", status_code=422)
        fx_rate = _validate_rate(posting.fx_rate)
        if currency.code == base_currency.code and fx_rate != Decimal("1"):
            raise AppError(
                POSTING_INVALID,
                "Base-currency postings must use an fx_rate of 1",
                status_code=422,
            )
        base_amount = compute_base_amount(amount, fx_rate, base_currency.decimals)
        if abs(base_amount) >= MONEY_LIMIT:
            raise AppError(POSTING_INVALID, "base_amount is out of range", status_code=422)
        specs.append(
            PostingSpec(
                account_id=account.id,
                amount=amount,
                currency=currency.code,
                base_amount=base_amount,
                fx_rate=fx_rate,
            )
        )

    base_total = sum((spec.base_amount for spec in specs), Decimal("0"))
    if base_total != 0:
        raise AppError(
            UNBALANCED,
            "Posting base amounts must sum to zero",
            status_code=422,
            params={"base_total": str(base_total)},
        )
    currencies = {spec.currency for spec in specs}
    if len(currencies) == 1:
        amount_total = sum((spec.amount for spec in specs), Decimal("0"))
        if amount_total != 0:
            raise AppError(
                UNBALANCED,
                "Posting amounts must sum to zero in one currency",
                status_code=422,
                params={"amount_total": str(amount_total)},
            )
    return specs


async def _resolve_tag_rows(
    db: AsyncSession,
    book_id: uuid.UUID,
    tag_ids: list[uuid.UUID] | None,
) -> list[Tag]:
    """Validate requested tag ids belong to the book."""
    if not tag_ids:
        return []
    return await tags_service.resolve_tags(db, book_id, tag_ids)


async def _load_details(
    db: AsyncSession,
    transactions: list[Transaction],
) -> list[TransactionDetail]:
    """Load postings, tags, and account owners for a batch of transactions."""
    if not transactions:
        return []
    ids = [transaction.id for transaction in transactions]
    postings_result = await db.execute(
        select(Posting)
        .where(Posting.transaction_id.in_(ids))
        .order_by(Posting.created_at, Posting.id)
        .execution_options(populate_existing=True)
    )
    postings_by_transaction: dict[uuid.UUID, list[Posting]] = {
        transaction.id: [] for transaction in transactions
    }
    account_ids: set[uuid.UUID] = set()
    currency_codes: set[str] = set()
    for posting in postings_result.scalars().all():
        postings_by_transaction[posting.transaction_id].append(posting)
        account_ids.add(posting.account_id)
        currency_codes.add(posting.currency)

    if account_ids:
        accounts_result = await db.execute(select(Account).where(Account.id.in_(account_ids)))
        account_owners = {
            account.id: account.user_id for account in accounts_result.scalars().all()
        }
    else:
        account_owners = {}

    book = await db.get(Book, transactions[0].book_id)
    if book is not None:
        currency_codes.add(book.base_currency)
    currencies_result = await db.execute(select(Currency).where(Currency.code.in_(currency_codes)))
    currency_decimals = {
        currency.code: currency.decimals for currency in currencies_result.scalars().all()
    }
    base_decimals = currency_decimals.get(book.base_currency, 18) if book is not None else 18

    tags_result = await db.execute(
        select(TransactionTag.transaction_id, Tag)
        .join(Tag, Tag.id == TransactionTag.tag_id)
        .where(TransactionTag.transaction_id.in_(ids))
        .order_by(func.lower(Tag.name), Tag.id)
        .execution_options(populate_existing=True)
    )
    tags_by_transaction: dict[uuid.UUID, list[Tag]] = {
        transaction.id: [] for transaction in transactions
    }
    for transaction_id, tag in tags_result.all():
        tags_by_transaction[transaction_id].append(tag)

    return [
        TransactionDetail(
            transaction=transaction,
            postings=postings_by_transaction[transaction.id],
            tags=tags_by_transaction[transaction.id],
            account_owners=account_owners,
            base_decimals=base_decimals,
            currency_decimals=currency_decimals,
        )
        for transaction in transactions
    ]


async def _load_detail(db: AsyncSession, transaction: Transaction) -> TransactionDetail:
    """Load one transaction with its postings, tags, and account owners."""
    details = await _load_details(db, [transaction])
    return details[0]


async def _get_transaction_row(
    db: AsyncSession,
    book_id: uuid.UUID,
    transaction_id: uuid.UUID,
) -> Transaction:
    """Return a transaction scoped to the book or raise not-found."""
    result = await db.execute(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.book_id == book_id,
        )
    )
    transaction = result.scalar_one_or_none()
    if transaction is None:
        raise AppError(TRANSACTION_NOT_FOUND, "Transaction not found", status_code=404)
    return transaction


def _require_creator(transaction: Transaction, user_id: uuid.UUID) -> None:
    """Reject mutations by book members who did not create the transaction."""
    if transaction.created_by_user_id != user_id:
        raise AppError(
            TRANSACTION_FORBIDDEN,
            "Only the transaction creator can change it",
            status_code=403,
        )


async def _insert_transaction(
    db: AsyncSession,
    book: Book,
    user_id: uuid.UUID,
    *,
    transaction_id: uuid.UUID | None,
    date: date,
    description: str,
    payee: str | None,
    note: str | None,
    kind: TransactionKind,
    specs: list[PostingSpec],
    tag_rows: list[Tag],
    reversal_of_id: uuid.UUID | None = None,
    refund_of_id: uuid.UUID | None = None,
) -> TransactionDetail:
    """Insert a transaction, its postings, and tag links, then return the detail."""
    transaction = Transaction(
        id=transaction_id or uuid.uuid4(),
        book_id=book.id,
        created_by_user_id=user_id,
        date=date,
        description=description,
        payee=payee,
        note=note,
        kind=kind,
        reversal_of_id=reversal_of_id,
        refund_of_id=refund_of_id,
    )
    db.add(transaction)
    # Posting and tag links reference the transaction row, so flush it before adding children.
    await db.flush()
    for spec in specs:
        db.add(
            Posting(
                id=uuid.uuid4(),
                transaction_id=transaction.id,
                account_id=spec.account_id,
                amount=spec.amount,
                currency=spec.currency,
                base_amount=spec.base_amount,
                fx_rate=spec.fx_rate,
            )
        )
    for tag in tag_rows:
        db.add(TransactionTag(transaction_id=transaction.id, tag_id=tag.id))
    await db.commit()
    await db.refresh(transaction)
    return await _load_detail(db, transaction)


async def create_transaction(
    db: AsyncSession,
    book: Book,
    user_id: uuid.UUID,
    data: TransactionCreate,
) -> tuple[TransactionDetail, bool]:
    """Create a balanced transaction or return the existing one for a repeated UUID."""
    if data.id is not None:
        existing = await db.get(Transaction, data.id)
        if existing is not None:
            if existing.book_id != book.id or existing.created_by_user_id != user_id:
                raise AppError(
                    TRANSACTION_ID_CONFLICT,
                    "Transaction id is already in use",
                    status_code=409,
                )
            return await _load_detail(db, existing), False

    specs = await _prepare_posting_specs(db, book, user_id, data.postings, data.kind)
    tag_rows = await _resolve_tag_rows(db, book.id, data.tag_ids)
    try:
        detail = await _insert_transaction(
            db,
            book,
            user_id,
            transaction_id=data.id,
            date=data.date,
            description=data.description,
            payee=data.payee,
            note=data.note,
            kind=data.kind,
            specs=specs,
            tag_rows=tag_rows,
        )
    except IntegrityError:
        await db.rollback()
        existing = await db.get(Transaction, data.id) if data.id is not None else None
        if existing is not None:
            if existing.book_id != book.id or existing.created_by_user_id != user_id:
                raise AppError(
                    TRANSACTION_ID_CONFLICT,
                    "Transaction id is already in use",
                    status_code=409,
                )
            return await _load_detail(db, existing), False
        raise
    return detail, True


def _encode_cursor(transaction: Transaction) -> str:
    """Encode a transaction position as an opaque cursor."""
    payload = json.dumps(
        [transaction.date.isoformat(), transaction.created_at.isoformat(), str(transaction.id)]
    )
    return base64.urlsafe_b64encode(payload.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[date, datetime, uuid.UUID]:
    """Decode an opaque transaction cursor or reject it."""
    try:
        raw = base64.urlsafe_b64decode(cursor.encode())
        data = json.loads(raw)
        cursor_date = date.fromisoformat(data[0])
        created_at = datetime.fromisoformat(data[1])
        transaction_id = uuid.UUID(data[2])
    except (ValueError, TypeError, KeyError, IndexError, binascii.Error) as exc:
        raise AppError(INVALID_CURSOR, "Invalid cursor", status_code=400) from exc
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return cursor_date, created_at, transaction_id


async def list_transactions(
    db: AsyncSession,
    book: Book,
    *,
    account_ids: list[uuid.UUID] | None = None,
    category_ids: list[uuid.UUID] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    kind: TransactionKind | None = None,
    tag: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
) -> tuple[list[TransactionDetail], str | None]:
    """List book transactions with cursor pagination and filters."""
    query = select(Transaction).where(Transaction.book_id == book.id)
    for account_id in account_ids or []:
        query = query.where(
            select(Posting.id)
            .where(
                Posting.transaction_id == Transaction.id,
                Posting.account_id == account_id,
            )
            .exists()
        )
    for category_id in category_ids or []:
        query = query.where(
            select(Posting.id)
            .where(
                Posting.transaction_id == Transaction.id,
                Posting.account_id == category_id,
            )
            .exists()
        )
    if date_from is not None:
        query = query.where(Transaction.date >= date_from)
    if date_to is not None:
        query = query.where(Transaction.date <= date_to)
    if kind is not None:
        query = query.where(Transaction.kind == kind)
    if tag is not None:
        query = query.where(
            select(TransactionTag.transaction_id)
            .join(Tag, Tag.id == TransactionTag.tag_id)
            .where(
                TransactionTag.transaction_id == Transaction.id,
                Tag.book_id == book.id,
                func.lower(Tag.name) == tag.lower(),
            )
            .exists()
        )
    if cursor is not None:
        cursor_date, cursor_created_at, cursor_id = _decode_cursor(cursor)
        query = query.where(
            or_(
                Transaction.date < cursor_date,
                and_(
                    Transaction.date == cursor_date,
                    Transaction.created_at < cursor_created_at,
                ),
                and_(
                    Transaction.date == cursor_date,
                    Transaction.created_at == cursor_created_at,
                    Transaction.id < cursor_id,
                ),
            )
        )
    result = await db.execute(
        query.order_by(
            Transaction.date.desc(),
            Transaction.created_at.desc(),
            Transaction.id.desc(),
        ).limit(limit + 1)
    )
    rows = list(result.scalars().all())
    next_cursor: str | None = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = _encode_cursor(rows[-1])
    details = await _load_details(db, rows)
    return details, next_cursor


async def get_transaction(
    db: AsyncSession,
    book_id: uuid.UUID,
    transaction_id: uuid.UUID,
) -> TransactionDetail:
    """Return one transaction with postings and tags."""
    transaction = await _get_transaction_row(db, book_id, transaction_id)
    return await _load_detail(db, transaction)


async def update_transaction(
    db: AsyncSession,
    book: Book,
    user_id: uuid.UUID,
    transaction_id: uuid.UUID,
    data: TransactionUpdate,
) -> TransactionDetail:
    """Update editable transaction metadata and tag links."""
    transaction = await _get_transaction_row(db, book.id, transaction_id)
    _require_creator(transaction, user_id)
    if transaction.voided_at is not None:
        raise AppError(TRANSACTION_VOIDED, "Transaction is voided", status_code=409)

    fields = data.model_fields_set
    if "description" in fields and data.description is not None:
        transaction.description = data.description
    if "payee" in fields:
        transaction.payee = data.payee
    if "note" in fields:
        transaction.note = data.note
    if "tag_ids" in fields:
        tag_rows = await _resolve_tag_rows(db, book.id, data.tag_ids)
        existing_result = await db.execute(
            select(TransactionTag).where(TransactionTag.transaction_id == transaction.id)
        )
        for link in existing_result.scalars().all():
            await db.delete(link)
        for tag in tag_rows:
            db.add(TransactionTag(transaction_id=transaction.id, tag_id=tag.id))
    await db.commit()
    await db.refresh(transaction)
    return await _load_detail(db, transaction)


async def _has_linked_transaction(
    db: AsyncSession,
    column_name: str,
    transaction_id: uuid.UUID,
) -> bool:
    """Return whether another transaction points at this transaction through a link column."""
    column = (
        Transaction.reversal_of_id if column_name == "reversal_of_id" else Transaction.refund_of_id
    )
    result = await db.execute(select(Transaction.id).where(column == transaction_id))
    return result.first() is not None


async def void_transaction(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    transaction_id: uuid.UUID,
) -> None:
    """Void a transaction idempotently unless it was reversed or refunded."""
    transaction = await _get_transaction_row(db, book_id, transaction_id)
    _require_creator(transaction, user_id)
    if transaction.voided_at is not None:
        return
    if await _has_linked_transaction(db, "reversal_of_id", transaction.id):
        raise AppError(
            TRANSACTION_REVERSED, "Reversed transaction cannot be voided", status_code=409
        )
    if await _has_linked_transaction(db, "refund_of_id", transaction.id):
        raise AppError(
            TRANSACTION_REFUNDED, "Refunded transaction cannot be voided", status_code=409
        )
    transaction.voided_at = datetime.now(UTC)
    await db.commit()


async def reverse_transaction(
    db: AsyncSession,
    book: Book,
    user_id: uuid.UUID,
    transaction_id: uuid.UUID,
    data: ReverseRequest,
) -> TransactionDetail:
    """Create a linked reversal transaction with negated postings."""
    original = await _get_transaction_row(db, book.id, transaction_id)
    _require_creator(original, user_id)
    if original.voided_at is not None:
        raise AppError(TRANSACTION_VOIDED, "Voided transaction cannot be reversed", status_code=409)
    if await _has_linked_transaction(db, "reversal_of_id", original.id):
        raise AppError(ALREADY_REVERSED, "Transaction is already reversed", status_code=409)

    postings_result = await db.execute(
        select(Posting)
        .where(Posting.transaction_id == original.id)
        .order_by(Posting.created_at, Posting.id)
    )
    specs = [
        PostingSpec(
            account_id=posting.account_id,
            amount=-posting.amount,
            currency=posting.currency,
            base_amount=-posting.base_amount,
            fx_rate=posting.fx_rate,
        )
        for posting in postings_result.scalars().all()
    ]
    description = (data.description or f"Reversal: {original.description}")[:500]
    try:
        return await _insert_transaction(
            db,
            book,
            user_id,
            transaction_id=None,
            date=data.date,
            description=description,
            payee=original.payee,
            note=original.note,
            kind=TransactionKind.REVERSAL,
            specs=specs,
            tag_rows=[],
            reversal_of_id=original.id,
        )
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            ALREADY_REVERSED, "Transaction is already reversed", status_code=409
        ) from exc


async def refund_transaction(
    db: AsyncSession,
    book: Book,
    user_id: uuid.UUID,
    transaction_id: uuid.UUID,
    data: RefundRequest,
) -> TransactionDetail:
    """Create a linked refund transaction with negative postings for the refunded portion."""
    original = await _get_transaction_row(db, book.id, transaction_id)
    _require_creator(original, user_id)
    if original.voided_at is not None:
        raise AppError(TRANSACTION_VOIDED, "Voided transaction cannot be refunded", status_code=409)
    specs = await _prepare_posting_specs(
        db,
        book,
        user_id,
        data.postings,
        TransactionKind.REFUND,
    )
    original_accounts_result = await db.execute(
        select(Posting.account_id).where(Posting.transaction_id == original.id)
    )
    original_accounts = set(original_accounts_result.scalars().all())
    if any(spec.account_id not in original_accounts for spec in specs):
        raise AppError(
            REFUND_INVALID,
            "Refund postings must use accounts from the original transaction",
            status_code=422,
        )
    description = (data.description or f"Refund: {original.description}")[:500]
    return await _insert_transaction(
        db,
        book,
        user_id,
        transaction_id=None,
        date=data.date,
        description=description,
        payee=original.payee,
        note=None,
        kind=TransactionKind.REFUND,
        specs=specs,
        tag_rows=[],
        refund_of_id=original.id,
    )
