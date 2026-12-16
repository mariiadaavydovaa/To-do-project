from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Category, User
from app.schemas import CategoryIn, CategoryOut
from app.security import current_user
from app.services.tasks import owned

router = APIRouter(prefix="/categories", tags=["Categories"])


async def save_category(db):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Category name already exists") from None


@router.post("", response_model=CategoryOut, status_code=201)
async def create_category(
    data: CategoryIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    category = Category(name=data.name, user_id=user.id)
    db.add(category)
    await save_category(db)
    return category


@router.get("", response_model=list[CategoryOut])
async def list_categories(
    db: AsyncSession = Depends(get_db), user: User = Depends(current_user)
):
    rows = await db.scalars(
        select(Category)
        .where(Category.user_id == user.id)
        .order_by(Category.id)
    )
    return list(rows)


@router.get("/{category_id}", response_model=CategoryOut)
async def get_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    return await owned(db, Category, category_id, user.id)


@router.patch("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int,
    data: CategoryIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    category = await owned(db, Category, category_id, user.id)
    category.name = data.name
    await save_category(db)
    return category


@router.delete("/{category_id}", status_code=204)
async def delete_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    category = await owned(db, Category, category_id, user.id)
    await db.delete(category)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Category contains tasks") from None
    return Response(status_code=204)
