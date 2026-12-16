from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User

password_hasher = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)


def unauthorized():
    return HTTPException(
        401,
        "Invalid authentication",
        headers={"WWW-Authenticate": "Bearer"},
    )


def make_tokens(user: User, secret: str):
    def encode(kind: str, duration: timedelta):
        return jwt.encode(
            {
                "sub": str(user.id),
                "type": kind,
                "version": user.token_version,
                "exp": datetime.now(timezone.utc) + duration,
            },
            secret,
            algorithm="HS256",
        )

    return {
        "access_token": encode("access", timedelta(minutes=30)),
        "refresh_token": encode("refresh", timedelta(days=7)),
    }


async def token_user(token, kind, secret, db):
    try:
        data = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "type", "version"]},
        )
        user_id = int(data["sub"])
        if data["type"] != kind:
            raise ValueError
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None

    user = await db.get(User, user_id)
    if user is None or user.token_version != data["version"]:
        raise unauthorized()
    return user


async def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_db),
):
    if credentials is None:
        raise unauthorized()
    return await token_user(
        credentials.credentials, "access", request.app.state.secret, db
    )
