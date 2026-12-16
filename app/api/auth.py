import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.schemas import (
    Login,
    PasswordChange,
    Refresh,
    Register,
    Tokens,
    UserOut,
)
from app.security import (
    current_user,
    make_tokens,
    password_hasher,
    token_user,
    unauthorized,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserOut, status_code=201)
async def register(data: Register, db: AsyncSession = Depends(get_db)):
    # Password hashing is CPU-bound, so run it outside the event loop.
    hashed = await asyncio.to_thread(password_hasher.hash, data.password)
    user = User(**data.model_dump(exclude={"password"}), password_hash=hashed)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Username already exists") from None
    return user


@router.post("/login", response_model=Tokens)
async def login(
    data: Login, request: Request, db: AsyncSession = Depends(get_db)
):
    user = await db.scalar(select(User).where(User.username == data.username))
    if user is None or not await asyncio.to_thread(
        password_hasher.verify, data.password, user.password_hash
    ):
        raise unauthorized()
    return make_tokens(user, request.app.state.secret)


@router.post("/refresh", response_model=Tokens)
async def refresh(
    data: Refresh, request: Request, db: AsyncSession = Depends(get_db)
):
    secret = request.app.state.secret
    user = await token_user(data.refresh_token, "refresh", secret, db)
    return make_tokens(user, secret)


@router.patch("/password", status_code=204)
async def change_password(
    data: PasswordChange,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await asyncio.to_thread(
        password_hasher.verify, data.old_password, user.password_hash
    ):
        raise HTTPException(400, "Incorrect old password")
    user.password_hash = await asyncio.to_thread(
        password_hasher.hash, data.new_password
    )
    # Invalidate all access and refresh tokens issued before the change.
    user.token_version += 1
    await db.commit()
    return Response(status_code=204)
