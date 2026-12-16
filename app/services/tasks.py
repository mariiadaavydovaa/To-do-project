from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Category, Task


def utc_now():
    # SQLite stores datetimes without timezone; use UTC consistently.
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def owned(db, model, item_id, user_id):
    item = await db.scalar(
        select(model).where(model.id == item_id, model.user_id == user_id)
    )
    if item is None:
        raise HTTPException(404, "Resource not found")
    return item


async def check_category(db, category_id, user_id):
    if category_id is not None:
        await owned(db, Category, category_id, user_id)


async def estimate_duration(db, user_id, category_id):
    await check_category(db, category_id, user_id)
    history = await db.scalars(
        select(Task).where(
            Task.user_id == user_id,
            Task.status == "completed",
            Task.completed_at.is_not(None),
        )
    )
    tasks = list(history)
    similar = [
        task
        for task in tasks
        if category_id is not None and task.category_id == category_id
    ]
    chosen = similar or tasks
    if not chosen:
        return {"estimated_minutes": None, "samples": 0, "source": "none"}

    # Baseline prediction: mean observed completion time in minutes.
    minutes = [
        max(0, (task.completed_at - task.created_at).total_seconds() / 60)
        for task in chosen
    ]
    return {
        "estimated_minutes": round(sum(minutes) / len(minutes), 2),
        "samples": len(minutes),
        "source": "category" if similar else "history",
    }
