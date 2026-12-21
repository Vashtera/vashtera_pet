import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from core.config import settings
from database import get_db
from fastapi import Cookie, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordBearer
from models.users_model import User
from pwdlib import PasswordHash
from repositories.users_repo import UserRepo
from sqlalchemy.ext.asyncio import AsyncSession

password_hash = PasswordHash.recommended()

# auto_error=False: a missing Authorization header is not an error by itself,
# because the token may come from the cookie instead.
oauth2_scheme_optional = OAuth2PasswordBearer(
    tokenUrl="api/users/auth/sign-in",
    auto_error=False,
)

# Name of the httpOnly cookie that carries the access token for the browser.
ACCESS_TOKEN_COOKIE = "access_token"


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(
            minutes=settings.access_token_expire_minutes,
        )
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(
        to_encode,
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )
    return encoded_jwt


def verify_access_token(token: str) -> str | None:
    """Verify a JWT access token and return the subject (user UUID as a string) if valid."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:
        return None
    else:
        return payload.get("sub")


def set_auth_cookie(response: Response, token: str) -> None:
    """Store the access token in an httpOnly cookie.

    * httponly: JavaScript cannot read the cookie, so an XSS bug cannot steal it.
    * samesite="lax": the browser does not send it with cross-site POST,
      PATCH or DELETE requests, which blocks CSRF on every state-changing call.
    * secure: only over HTTPS (``COOKIE_SECURE``; off for local http).
    """
    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    """Delete the access token cookie (sign-out)."""
    response.delete_cookie(
        key=ACCESS_TOKEN_COOKIE,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


async def get_current_user_optional(
    db: Annotated[AsyncSession, Depends(get_db)],
    header_token: Annotated[str | None, Depends(oauth2_scheme_optional)],
    cookie_token: Annotated[str | None, Cookie(alias=ACCESS_TOKEN_COOKIE)] = None,
) -> User | None:
    """Return the current user, or None for guests and invalid tokens.

    The token is taken from the ``Authorization: Bearer`` header first
    (Swagger UI, API clients, tests) and otherwise from the httpOnly cookie
    (the browser frontend).
    """
    token = header_token or cookie_token
    if token is None:
        return None

    user_id = verify_access_token(token)
    if user_id is None:
        return None

    try:
        user_uuid = uuid.UUID(user_id)
    except (TypeError, ValueError):
        return None

    return await UserRepo(db).get_user_by_id(user_uuid)


async def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    """Return the current user or reject the request with 401.

    Raises:
        HTTPException: 401 if there is no token, the token is invalid or
            expired, or its user no longer exists.
    """
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated or the session has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def get_admin(user: Annotated[User, Depends(get_current_user)]):
    try:
        if user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="User have no rights"
            )
        return user
    except HTTPException as e:
        raise HTTPException(status_code=403, detail=f"Authorization error: {e}")


async def get_moderator(user: Annotated[User, Depends(get_current_user)]):
    try:
        if user.role != "moderator":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="User have no rights"
            )
        return user
    except HTTPException as e:
        raise HTTPException(status_code=403, detail=f"Authorization error: {e}")


CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentAdmin = Annotated[User, Depends(get_admin)]
CurrentModerator = Annotated[User, Depends(get_moderator)]

OptionalCurrentUser = Annotated[User | None, Depends(get_current_user_optional)]
