from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response, status

from app.auth.dependencies import CurrentUser, DbSession
from app.auth.models import User
from app.ledger.books import service
from app.ledger.books.models import BookMember
from app.ledger.books.schemas import (
    BookCreate,
    BookListResponse,
    BookMemberAdd,
    BookMemberListResponse,
    BookMemberResponse,
    BookMemberUpdate,
    BookResponse,
    BookUpdate,
)
from app.ledger.dependencies import BookCtx, require_owner, require_writable

router = APIRouter(prefix="/api/v1/books", tags=["book"])


def _member_response(member: BookMember, user: User) -> BookMemberResponse:
    """Build a member response with the user's display name."""
    return BookMemberResponse(
        book_id=member.book_id,
        user_id=member.user_id,
        display_name=user.display_name,
        role=member.role,
        created_at=member.created_at,
    )


@router.post("", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
async def create_book(
    data: BookCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
) -> BookResponse:
    """Create a book or return the existing book for a repeated UUID."""
    book, created = await service.create_book(db, user, data)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    response.headers["Location"] = f"/api/v1/books/{book.id}"
    return BookResponse.model_validate(book)


@router.get("", response_model=BookListResponse)
async def list_books(
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> BookListResponse:
    """List books the caller can access."""
    books = await service.list_books(db, user, limit=limit, offset=offset)
    return BookListResponse(
        items=[BookResponse.model_validate(book) for book in books],
    )


@router.get("/{book_id}", response_model=BookResponse)
async def get_book(context: BookCtx) -> BookResponse:
    """Return one book for a member."""
    return BookResponse.model_validate(context.book)


@router.patch("/{book_id}", response_model=BookResponse)
async def update_book(
    data: BookUpdate,
    context: BookCtx,
    db: DbSession,
) -> BookResponse:
    """Change editable book settings; owner only."""
    require_owner(context)
    book = await service.update_book(db, context.book, data)
    return BookResponse.model_validate(book)


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_book(context: BookCtx, db: DbSession) -> Response:
    """Archive a book; owner only."""
    require_owner(context)
    await service.archive_book(db, context.book)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{book_id}/members", response_model=BookMemberListResponse)
async def list_members(
    context: BookCtx,
    db: DbSession,
) -> BookMemberListResponse:
    """List members of a book visible to its members."""
    members = await service.list_members(db, context.book)
    return BookMemberListResponse(
        items=[_member_response(member, user) for member, user in members],
    )


@router.post(
    "/{book_id}/members",
    response_model=BookMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_member(
    data: BookMemberAdd,
    response: Response,
    context: BookCtx,
    db: DbSession,
) -> BookMemberResponse:
    """Add an existing user to a shared book; owner only."""
    require_owner(context)
    require_writable(context)
    member, user = await service.add_member(db, context.book, data)
    response.headers["Location"] = f"/api/v1/books/{context.book.id}/members/{member.user_id}"
    return _member_response(member, user)


@router.patch("/{book_id}/members/{user_id}", response_model=BookMemberResponse)
async def update_member(
    user_id: uuid.UUID,
    data: BookMemberUpdate,
    context: BookCtx,
    db: DbSession,
) -> BookMemberResponse:
    """Change a member's book role; owner only."""
    require_owner(context)
    require_writable(context)
    member, user = await service.update_member_role(db, context.book, user_id, data.role)
    return _member_response(member, user)


@router.delete("/{book_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user_id: uuid.UUID,
    context: BookCtx,
    db: DbSession,
) -> Response:
    """Remove a member from a shared book; owner only."""
    require_owner(context)
    require_writable(context)
    await service.remove_member(db, context.book, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
