from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Task, User
from app.schemas import (
    Prediction,
    Status,
    StatusChange,
    TaskIn,
    TaskOut,
    TaskPage,
    TaskPatch,
)
from app.security import current_user
from app.services.tasks import (
    check_category,
    estimate_duration,
    owned,
    utc_now,
)

router = APIRouter(prefix="/tasks", tags=["Tasks"])


async def save_task(db):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            409, "Task conflicts with database state"
        ) from None


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(
    data: TaskIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    await check_category(db, data.category_id, user.id)
    task = Task(**data.model_dump(), user_id=user.id, created_at=utc_now())
    db.add(task)
    await save_task(db)
    return task


@router.get("", response_model=TaskPage)
async def list_tasks(
    status: Status | None = None,
    category_id: int | None = Query(None, gt=0),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    sort: Literal["created", "priority", "due_date"] = "created",
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    query = select(Task).where(Task.user_id == user.id)
    if status is not None:
        query = query.where(Task.status == status)
    if category_id is not None:
        query = query.where(Task.category_id == category_id)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))

    # Choose known SQL expressions rather than interpolating user input.
    ordering = {
        "created": Task.created_at.desc(),
        "priority": Task.priority.desc(),
        "due_date": Task.due_date.asc().nulls_last(),
    }
    query = query.order_by(ordering[sort], Task.id).offset(offset).limit(limit)
    items = list(await db.scalars(query))
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@router.get("/prediction", response_model=Prediction)
async def predict(
    category_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    return await estimate_duration(db, user.id, category_id)


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    return await owned(db, Task, task_id, user.id)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: int,
    data: TaskPatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    task = await owned(db, Task, task_id, user.id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await check_category(db, changes["category_id"], user.id)
    for field, value in changes.items():
        setattr(task, field, value)
    await save_task(db)
    return task


@router.patch("/{task_id}/status", response_model=TaskOut)
async def change_status(
    task_id: int,
    data: StatusChange,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    task = await owned(db, Task, task_id, user.id)
    if task.status != data.status:
        task.status = data.status
        task.completed_at = utc_now() if data.status == "completed" else None
        await save_task(db)
    return task


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    task = await owned(db, Task, task_id, user.id)
    await db.delete(task)
    await db.commit()
    return Response(status_code=204)
