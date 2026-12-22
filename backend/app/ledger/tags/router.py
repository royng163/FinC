from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app.auth.dependencies import DbSession
from app.ledger.dependencies import BookCtx, WritableBookCtx
from app.ledger.tags import service
from app.ledger.tags.schemas import TagCreate, TagListResponse, TagResponse, TagUpdate

router = APIRouter(prefix="/api/v1/books/{book_id}/tags", tags=["ledger"])


@router.post("", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
async def create_tag(
    data: TagCreate,
    response: Response,
    context: WritableBookCtx,
    db: DbSession,
) -> TagResponse:
    """Create a tag in the book."""
    tag = await service.create_tag(db, context.book.id, data)
    response.headers["Location"] = f"/api/v1/books/{context.book.id}/tags/{tag.id}"
    return TagResponse.model_validate(tag)


@router.get("", response_model=TagListResponse)
async def list_tags(context: BookCtx, db: DbSession) -> TagListResponse:
    """List tags in the book."""
    tags = await service.list_tags(db, context.book.id)
    return TagListResponse(items=[TagResponse.model_validate(tag) for tag in tags])


@router.patch("/{tag_id}", response_model=TagResponse)
async def update_tag(
    tag_id: uuid.UUID,
    data: TagUpdate,
    context: WritableBookCtx,
    db: DbSession,
) -> TagResponse:
    """Update a tag."""
    tag = await service.update_tag(db, context.book.id, tag_id, data)
    return TagResponse.model_validate(tag)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(
    tag_id: uuid.UUID,
    context: WritableBookCtx,
    db: DbSession,
) -> Response:
    """Delete a tag and detach it from transactions."""
    await service.delete_tag(db, context.book.id, tag_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
