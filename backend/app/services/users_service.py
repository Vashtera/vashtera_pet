import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from auth import CurrentUser
from core.config import settings
from core.security import (
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from fastapi import BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from repositories.users_repo import UserRepo
from schemas.users_scheme import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserCreate,
    UserTopUpBalance,
)
from sqlalchemy.ext.asyncio import AsyncSession
from utils.email_utils import send_password_reset_email

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, db: AsyncSession):
        self.session = UserRepo(db)
        self.db = db

    async def register(self, user: UserCreate):
        """
        User creation function.

        Args:
            user - Validated data for user creation (`username`, `email`, `password`, `contact_number`).

        Returns:
            The created `User` object.

        Raises:
            HTTP_400 - In case the username and email already exist.
        """
        existing_username = await self.session.get_user_by_username(user.username)

        existing_user_email = await self.session.get_user_by_email(user.email)

        existing_user_phone_number = await self.session.get_user_by_phone_number(
            user.contact_number
        )
        if existing_user_phone_number and len(existing_user_phone_number) > 12:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Contact number lenght is too long",
            )

        if existing_user_email or existing_username or existing_user_phone_number:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email, username or phone number already exist",
            )

        return await self.session.create_user(user)

    async def authenticate_user(
        self, form_data: Annotated[OAuth2PasswordRequestForm, Depends()]
    ):
        """
        Authentication service: user login using a hashed password function.

        Args:
            form_data - Look up user by email (case-insensitive)

        Note:
            OAuth2PasswordRequestForm uses "username" field, but we treat it as email

        Returns:
            Authenticated user.
        """
        user = await self.session.get_user_by_email(form_data.username)
        if not user or not verify_password(form_data.password, user.password_hash):
            # Verify user exists and password is correct
            # Don't reveal which one failed (security best practice)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User or password not exist",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user

    async def top_up_balance(
        self, user_id: UUID, top_up_amount: UserTopUpBalance
    ) -> None:
        """
        User top-up balance function.

        Args:
            user_id - User ID for balance top-up.
            top_up_amount - The balance top-up amount contained in the validated schema.
        """
        if top_up_amount.sum <= 0:
            logger.warning(
                "Top up balance rejected: amount less than 0, user_id=%s, amount=%s",
                user_id,
                top_up_amount,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The top-up amount cannot be less than or equal to 0.",
            )
        await self.session.top_up_balance(user_id, top_up_amount)

    async def forgot_password(
        self, request_data: ForgotPasswordRequest, backgroung_tasks: BackgroundTasks
    ):
        user = await self.session.get_user_by_email(request_data.email)

        if user:
            await self.session.delete_user_reset_token(user.id)

            token = generate_reset_token()
            token_hash = hash_reset_token(token)

            expires_at = datetime.now(UTC) + timedelta(
                minutes=settings.reset_token_expire_minutes
            )

            await self.session.password_reset_token(user.id, token_hash, expires_at)

            backgroung_tasks.add_task(
                send_password_reset_email,
                to_email=user.email,
                username=user.username,
                token=token,
            )

    async def reset_password(self, request_data: ResetPasswordRequest):
        token_hash = hash_reset_token(request_data.token)

        reset_token = await self.session.get_users_reset_token(token_hash)

        if not reset_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token",
            )

        if reset_token.expires_at < datetime.now(UTC):
            await self.db.delete(reset_token)
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token",
            )

        user = await self.session.get_user_by_id(reset_token.user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token",
            )

        user.password_hash = hash_password(request_data.new_password)

        await self.session.delete_user_reset_token(user.id)

        await self.db.commit()

    async def change_password(
        self, current_user: CurrentUser, password_data: ChangePasswordRequest
    ):
        if not verify_password(
            password_data.current_password, current_user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect",
            )

        current_user.password_hash = hash_password(password_data.new_password)

        await self.session.delete_user_reset_token(current_user.id)

        await self.db.commit()

    async def update_user_role_to_moderator(self, user_id: UUID) -> None:
        user = await self.session.get_user_by_id(user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User doesn't exist",
            )
        await self.session.update_user_role_to_moderator(user.id)
