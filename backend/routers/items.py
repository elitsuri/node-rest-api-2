from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func, desc, asc

from ..database import get_db
from ..models import Item, User
from ..schemas import ItemCreate, ItemUpdate, ItemPublic, PaginatedResponse, MessageResponse
from ..auth import get_current_user, get_current_admin_user

router = APIRouter()

@router.post("/", response_model=ItemPublic, status_code=status.HTTP_201_CREATED, summary="Create a new item")
async def create_item(
    item_in: ItemCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Creates a new item owned by the current authenticated user."""
    db_item = Item(**item_in.model_dump(), owner_id=current_user.id)
    db.add(db_item)
    await db.commit()
    await db.refresh(db_item)
    # Eager load owner for response
    db_item.owner = current_user
    return db_item

@router.get("/", response_model=PaginatedResponse[ItemPublic], summary="Get all items with pagination, search, filter, sort")
async def get_items(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(10, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by title or description"),
    status_filter: Optional[str] = Query(None, pattern="^(pending|completed|in_progress)$", description="Filter by item status"),
    sort_by: str = Query("created_at", description="Field to sort by (id, title, status, created_at, updated_at)"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$", description="Sort order (asc or desc)")
):
    """Retrieves a paginated list of items, with optional search, filtering, and sorting.

    Users can only see their own items. Admins can see all items.
    """
    query = select(Item)
    count_query = select(func.count(Item.id))

    if current_user.role != "admin":
        query = query.filter(Item.owner_id == current_user.id)
        count_query = count_query.filter(Item.owner_id == current_user.id)

    if search:
        search_pattern = f"%{search.lower()}%"
        query = query.filter(
            (func.lower(Item.title).like(search_pattern)) |
            (func.lower(Item.description).like(search_pattern))
        )
        count_query = count_query.filter(
            (func.lower(Item.title).like(search_pattern)) |
            (func.lower(Item.description).like(search_pattern))
        )

    if status_filter:
        query = query.filter(Item.status == status_filter)
        count_query = count_query.filter(Item.status == status_filter)

    # Sorting
    sort_column = getattr(Item, sort_by, None)
    if sort_column is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid sort_by field: {sort_by}")

    if sort_order == "desc":
        query = query.order_by(desc(sort_column))
    else:
        query = query.order_by(asc(sort_column))

    # Pagination
    offset = (page - 1) * size
    query = query.offset(offset).limit(size)

    # Execute queries
    total_items_result = await db.execute(count_query)
    total_items = total_items_result.scalar_one()

    items_result = await db.execute(query.options(selectinload(Item.owner)))
    items = items_result.scalars().all()

    total_pages = (total_items + size - 1) // size if total_items > 0 else 0

    return PaginatedResponse(
        items=[ItemPublic.model_validate(item) for item in items],
        total=total_items,
        page=page,
        size=size,
        pages=total_pages
    )

from sqlalchemy.orm import selectinload

@router.get("/{item_id}", response_model=ItemPublic, summary="Get a single item by ID")
async def get_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Retrieves a specific item by its ID. Only the owner or an admin can access it."""
    result = await db.execute(select(Item).options(selectinload(Item.owner)).filter(Item.id == item_id))
    item = result.scalar_one_or_none()

    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    if item.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this item")

    return item

@router.put("/{item_id}", response_model=ItemPublic, summary="Update an item by ID")
async def update_item(
    item_id: int,
    item_in: ItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Updates an existing item by its ID. Only the owner or an admin can update it."""
    result = await db.execute(select(Item).filter(Item.id == item_id))
    item = result.scalar_one_or_none()

    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    if item.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to update this item")

    update_data = item_in.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(item, key, value)

    await db.commit()
    await db.refresh(item)
    # Eager load owner for response
    item.owner = await db.get(User, item.owner_id)
    return item

@router.delete("/{item_id}", response_model=MessageResponse, status_code=status.HTTP_200_OK, summary="Delete an item by ID")
async def delete_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Deletes an item by its ID. Only the owner or an admin can delete it."""
    result = await db.execute(select(Item).filter(Item.id == item_id))
    item = result.scalar_one_or_none()

    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    if item.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this item")

    await db.delete(item)
    await db.commit()
    return {"message": "Item deleted successfully"}

@router.delete("/bulk", response_model=MessageResponse, status_code=status.HTTP_200_OK, summary="Bulk delete items (Admin only)")
async def bulk_delete_items(
    item_ids: List[int] = Query(..., description="List of item IDs to delete"),
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """Deletes multiple items by their IDs. This endpoint is restricted to admin users only."""
    if not item_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No item IDs provided for bulk deletion")

    # Fetch items to ensure they exist and to potentially log/audit
    result = await db.execute(select(Item).filter(Item.id.in_(item_ids)))
    items_to_delete = result.scalars().all()

    if not items_to_delete:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No items found for the given IDs")

    for item in items_to_delete:
        await db.delete(item)
    await db.commit()

    return {"message": f"Successfully deleted {len(items_to_delete)} items."}