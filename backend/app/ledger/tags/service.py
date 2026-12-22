from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.ledger.errors import TAG_EXISTS, TAG_NOT_FOUND
from app.ledger.tags.models import Tag
from app.ledger.tags.schemas import TagCreate, TagUpdate


async def _get_tag(db: AsyncSession, book_id: uuid.UUID, tag_id: uuid.UUID) -> Tag:
    """Return a tag scoped to the book or raise not-found."""
    result = await db.execute(select(Tag).where(Tag.id == tag_id, Tag.book_id == book_id))
    tag = result.scalar_one_or_none()
    if tag is None:
        raise AppError(TAG_NOT_FOUND, "Tag not found", status_code=404)
    return tag


async def _ensure_unique_name(
    db: AsyncSession,
    book_id: uuid.UUID,
    name: str,
    *,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """Reject a case-insensitive duplicate tag name in the book."""
    query = select(Tag.id).where(Tag.book_id == book_id, func.lower(Tag.name) == name.lower())
    if exclude_id is not None:
        query = query.where(Tag.id != exclude_id)
    result = await db.execute(query)
    if result.first() is not None:
        raise AppError(TAG_EXISTS, "Tag name already exists", status_code=409)


async def list_tags(db: AsyncSession, book_id: uuid.UUID) -> list[Tag]:
    """List book tags ordered by name."""
    result = await db.execute(
        select(Tag).where(Tag.book_id == book_id).order_by(func.lower(Tag.name), Tag.id)
    )
    return list(result.scalars().all())


async def create_tag(db: AsyncSession, book_id: uuid.UUID, data: TagCreate) -> Tag:
    """Create a unique-per-book tag."""
    await _ensure_unique_name(db, book_id, data.name)
    tag = Tag(book_id=book_id, name=data.name, color=data.color)
    db.add(tag)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if await _duplicate_exists(db, book_id, data.name):
            raise AppError(TAG_EXISTS, "Tag name already exists", status_code=409) from exc
        raise
    await db.refresh(tag)
    return tag


async def _duplicate_exists(db: AsyncSession, book_id: uuid.UUID, name: str) -> bool:
    """Check whether a tag with the same case-insensitive name exists."""
    result = await db.execute(
        select(Tag.id).where(Tag.book_id == book_id, func.lower(Tag.name) == name.lower())
    )
    return result.first() is not None


async def update_tag(
    db: AsyncSession,
    book_id: uuid.UUID,
    tag_id: uuid.UUID,
    data: TagUpdate,
) -> Tag:
    """Update editable tag fields."""
    tag = await _get_tag(db, book_id, tag_id)
    fields = data.model_fields_set
    if "name" in fields and data.name is not None and data.name != tag.name:
        await _ensure_unique_name(db, book_id, data.name, exclude_id=tag.id)
    if "name" in fields and data.name is not None:
        tag.name = data.name
    if "color" in fields:
        tag.color = data.color
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(TAG_EXISTS, "Tag name already exists", status_code=409) from exc
    await db.refresh(tag)
    return tag


async def delete_tag(db: AsyncSession, book_id: uuid.UUID, tag_id: uuid.UUID) -> None:
    """Delete a tag; link rows cascade from the database."""
    tag = await _get_tag(db, book_id, tag_id)
    await db.delete(tag)
    await db.commit()


async def resolve_tags(db: AsyncSession, book_id: uuid.UUID, tag_ids: list[uuid.UUID]) -> list[Tag]:
    """Return all requested tags that belong to the book, rejecting unknown ids."""
    unique_ids = list(dict.fromkeys(tag_ids))
    if not unique_ids:
        return []
    result = await db.execute(select(Tag).where(Tag.book_id == book_id, Tag.id.in_(unique_ids)))
    tags = list(result.scalars().all())
    if len(tags) != len(unique_ids):
        raise AppError(TAG_NOT_FOUND, "Tag not found", status_code=404)
    return tags
