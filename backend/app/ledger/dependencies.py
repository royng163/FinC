from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends

from app.auth.dependencies import CurrentUser, DbSession
from app.core.errors import AppError
from app.ledger.books.models import Book, BookMember
from app.ledger.enums import BookRole
from app.ledger.errors import BOOK_ARCHIVED, BOOK_FORBIDDEN, BOOK_NOT_FOUND


@dataclass(frozen=True)
class BookContext:
    """Resolved book and the caller's membership role."""

    book: Book
    role: BookRole


async def get_book_context(
    book_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> BookContext:
    """Resolve a path book id and require membership.

    Non-members get a not-found response so the book's existence is not revealed.
    """
    member = await db.get(BookMember, (book_id, user.id))
    if member is None:
        raise AppError(BOOK_NOT_FOUND, "Book not found", status_code=404)
    book = await db.get(Book, book_id)
    if book is None:
        raise AppError(BOOK_NOT_FOUND, "Book not found", status_code=404)
    return BookContext(book=book, role=member.role)


BookCtx = Annotated[BookContext, Depends(get_book_context)]


def require_owner(context: BookContext) -> None:
    """Require the book owner role."""
    if context.role != BookRole.OWNER:
        raise AppError(BOOK_FORBIDDEN, "Owner role required", status_code=403)


def require_writable(context: BookContext) -> None:
    """Reject mutations on an archived book."""
    if context.book.archived_at is not None:
        raise AppError(BOOK_ARCHIVED, "Book is archived", status_code=409)


def require_editor(context: BookContext) -> None:
    """Require owner or editor role on an active book."""
    if context.role == BookRole.VIEWER:
        raise AppError(BOOK_FORBIDDEN, "Editor role required", status_code=403)
    require_writable(context)


async def require_book_for_write(context: BookCtx) -> BookContext:
    """Dependency wrapper that enforces editor access for write routes."""
    require_editor(context)
    return context


WritableBookCtx = Annotated[BookContext, Depends(require_book_for_write)]
