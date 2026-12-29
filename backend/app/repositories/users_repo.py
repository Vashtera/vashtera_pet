import logging
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from core.security import hash_password
from models.users_model import PasswordResetToken, User
from schemas.users_scheme import UserCreate, UserTopUpBalance
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class Roles(StrEnum):
    USER = "user"
    LANDLORD = "landlord"
    MODERATOR = "moderator"
    ADMIN = "admin"


class UserRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        """
        Get user by his id

        Args:
            user_id: UUID, the ID of the user we want to retrieve

        Returns:
            Returns the user according to the `UserPublic` or `UserPrivate` schema or None
        """
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_user_by_email(self, user_email: str) -> User | None:
        """
        Get user by his email | username

        Args:
            user_email: str, the email | username of the user we want to retrieve

        Returns:
            Returns the user according to the `UserPublic` or `UserPrivate` schema or None
        """
        stmt = select(User).where(func.lower(User.email) == user_email.lower())
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_user_by_username(self, username: str) -> User | None:
        """
        Get user by his username

        Args:
            user_email: str, the username of the user we want to retrieve

        Returns:
            Returns the user according to the `UserPublic` or `UserPrivate` schema or None
        """
        stmt = select(User).where(func.lower(User.username) == username.lower())
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_users_phone_number(self, phone_number: str) -> User | None:
        """
        Get user by his phone number

        Args:
            phone_number: str, the contact number of the user we want to retrieve

        Returns:
            Returns the user according to the `UserPublic` or `UserPrivate` schema or None
        """
        stmt = select(User.contact_number).where(User.contact_number == phone_number)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def create_user(self, user_data: UserCreate) -> User | None:
        """
        Creating a user based on the data provided according to the UserCreate schema

        Args:
            user_data: `UserCreate` schema containing `username`, `email`, `contact_number`, and `hash_password`

        Returns:
            The `User` model with the provided data is expected to be returned if no exceptions occur.
            If an exception occurs, the transaction will be rolled back using `.rollback()`
        """
        try:
            new_user = User(
                username=user_data.username,
                email=user_data.email,
                contact_number=user_data.contact_number,
                password_hash=hash_password(user_data.password),
            )
            self.session.add(new_user)
            await self.session.commit()
            await self.session.refresh(new_user)
            return new_user
        except SQLAlchemyError:
            logger.exception("Unexpected error while create user")
            await self.session.rollback()
            raise

    async def top_up_balance(
        self, user_id: UUID, top_up_amount: UserTopUpBalance
    ) -> None:
        """
        ONLY FOR 1 ROUTER TO TOP UP USER'S BALANCE
        Topping up the user's balance

        Args:
            user_id: the ID of the user who wants to top up their balance
            amount: a schema containing only the top-up amount, which must be greater than 0
        """
        stmt = (
            update(User)
            .where(User.id == user_id)
            .values(balance=User.balance + Decimal(f"{top_up_amount.sum}"))
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def credit_balance(self, user_id: UUID, amount: Decimal) -> None:
        """Add an amount to a user's balance.

        The addition is done inside the database (``balance = balance + amount``),
        so concurrent credits cannot overwrite each other. Does not commit.

        Args:
            user_id (UUID): ID of the user whose balance is increased.
            amount (Decimal): Amount to add (must be positive).
        """
        stmt = (
            update(User).where(User.id == user_id).values(balance=User.balance + amount)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def lock_user(self, user_id: UUID) -> None:
        """Lock the user's row until the end of the current transaction.

        ``SELECT ... FOR UPDATE`` makes concurrent requests of the same user
        wait for each other (used so "count active holds, then insert a new
        one" cannot be raced past the limit). Other users are not blocked.
        """
        await self.session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )

    async def delete_user_reset_token(self, user_id: UUID) -> None:
        stmt = delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id)
        await self.session.execute(stmt)
        await self.session.flush()

    async def password_reset_token(
        self, user_id: UUID, token_hash: str, expires_at: datetime
    ):
        try:
            reset_token = PasswordResetToken(
                user_id=user_id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
            self.session.add(reset_token)
            await self.session.commit()
            await self.session.refresh(reset_token)
        except SQLAlchemyError:
            logger.exception("Unexpected error while reset token")
            await self.session.rollback()
            raise

    async def get_users_reset_token(self, token_hash: str) -> PasswordResetToken:
        stmt = select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_user_role_to_moderator(self, user_id: UUID) -> None:
        stmt = update(User).where(User.id == user_id).values(role=Roles.MODERATOR)
        await self.session.execute(stmt)
        await self.session.commit()
