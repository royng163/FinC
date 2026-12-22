from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.core.errors import AppError
from app.ledger.books.models import Book, BookMember
from app.ledger.books.schemas import BookCreate, BookMemberAdd, BookUpdate
from app.ledger.currencies.service import require_active_currency
from app.ledger.enums import BookRole
from app.ledger.errors import (
    BOOK_ARCHIVED,
    BOOK_ID_CONFLICT,
    BOOK_MEMBER_EXISTS,
    BOOK_MEMBER_NOT_FOUND,
    BOOK_MEMBER_ROLE_INVALID,
    BOOK_MEMBER_USER_NOT_FOUND,
)


async def _existing_book_for_user(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
) -> tuple[Book, BookMember] | None:
    """Return an existing book and caller membership, or None."""
    book = await db.get(Book, book_id)
    if book is None:
        return None
    member = await db.get(BookMember, (book_id, user_id))
    if member is None:
        raise AppError(BOOK_ID_CONFLICT, "Book id is already in use", status_code=409)
    return book, member


async def list_books(
    db: AsyncSession,
    user: User,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[Book]:
    """Return books the user can access, newest first."""
    result = await db.execute(
        select(Book)
        .join(BookMember, BookMember.book_id == Book.id)
        .where(BookMember.user_id == user.id)
        .order_by(Book.created_at.desc(), Book.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def create_book(
    db: AsyncSession,
    user: User,
    data: BookCreate,
) -> tuple[Book, bool]:
    """Create a book and owner membership, or return an existing idempotent book."""
    if data.id is not None:
        existing = await _existing_book_for_user(db, data.id, user.id)
        if existing is not None:
            return existing[0], False

    base_currency = data.base_currency or user.base_currency
    await require_active_currency(db, base_currency)

    book_id = data.id or uuid.uuid4()
    book = Book(
        id=book_id,
        owner_id=user.id,
        name=data.name,
        base_currency=base_currency,
    )
    try:
        db.add(book)
        await db.flush()
        db.add(BookMember(book_id=book.id, user_id=user.id, role=BookRole.OWNER))
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await _existing_book_for_user(db, book_id, user.id)
        if existing is None:
            raise
        return existing[0], False
    await db.refresh(book)
    return book, True


async def update_book(db: AsyncSession, book: Book, data: BookUpdate) -> Book:
    """Apply editable metadata changes to an active book."""
    if book.archived_at is not None:
        raise AppError(BOOK_ARCHIVED, "Book is archived", status_code=409)
    if "name" in data.model_fields_set and data.name is not None:
        book.name = data.name
    await db.commit()
    await db.refresh(book)
    return book


async def archive_book(db: AsyncSession, book: Book) -> None:
    """Archive a book idempotently."""
    if book.archived_at is None:
        book.archived_at = datetime.now(UTC)
        await db.commit()


async def list_members(db: AsyncSession, book: Book) -> list[tuple[BookMember, User]]:
    """List book members with their user profiles."""
    result = await db.execute(
        select(BookMember, User)
        .join(User, User.id == BookMember.user_id)
        .where(BookMember.book_id == book.id)
        .order_by(BookMember.created_at, BookMember.user_id)
    )
    return [(member, user) for member, user in result.all()]


async def _active_member(db: AsyncSession, book: Book, user_id: uuid.UUID) -> BookMember:
    """Return an editable membership row for an active book."""
    if book.archived_at is not None:
        raise AppError(BOOK_ARCHIVED, "Book is archived", status_code=409)
    member = await db.get(BookMember, (book.id, user_id))
    if member is None:
        raise AppError(BOOK_MEMBER_NOT_FOUND, "Book member not found", status_code=404)
    return member


async def add_member(
    db: AsyncSession,
    book: Book,
    data: BookMemberAdd,
) -> tuple[BookMember, User]:
    """Add an existing user to a book as editor or viewer."""
    if book.archived_at is not None:
        raise AppError(BOOK_ARCHIVED, "Book is archived", status_code=409)
    if data.role == BookRole.OWNER:
        raise AppError(
            BOOK_MEMBER_ROLE_INVALID,
            "A book has one owner and cannot assign another owner",
            status_code=422,
        )
    result = await db.execute(select(User).where(func.lower(User.email) == data.email.lower()))
    user = result.scalar_one_or_none()
    if user is None:
        raise AppError(BOOK_MEMBER_USER_NOT_FOUND, "User not found", status_code=404)
    if await db.get(BookMember, (book.id, user.id)) is not None:
        raise AppError(BOOK_MEMBER_EXISTS, "User is already a book member", status_code=409)
    member = BookMember(book_id=book.id, user_id=user.id, role=data.role)
    db.add(member)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            BOOK_MEMBER_EXISTS, "User is already a book member", status_code=409
        ) from exc
    await db.refresh(member)
    return member, user


async def update_member_role(
    db: AsyncSession,
    book: Book,
    user_id: uuid.UUID,
    role: BookRole,
) -> tuple[BookMember, User]:
    """Change a non-owner member's role."""
    member = await _active_member(db, book, user_id)
    if member.role == BookRole.OWNER or role == BookRole.OWNER:
        raise AppError(
            BOOK_MEMBER_ROLE_INVALID,
            "The book owner's role cannot be changed",
            status_code=422,
        )
    member.role = role
    await db.commit()
    await db.refresh(member)
    user = await db.get(User, user_id)
    assert user is not None
    return member, user


async def remove_member(db: AsyncSession, book: Book, user_id: uuid.UUID) -> None:
    """Remove a non-owner member from a book."""
    member = await _active_member(db, book, user_id)
    if member.role == BookRole.OWNER:
        raise AppError(
            BOOK_MEMBER_ROLE_INVALID,
            "The book owner cannot be removed",
            status_code=422,
        )
    await db.delete(member)
    await db.commit()
