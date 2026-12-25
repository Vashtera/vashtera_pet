from collections.abc import Collection
from uuid import UUID

from models.premises_model import Premise, PremisePhoto
from models.users_model import User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


class PhotoRepo:
    """Queries for premise photos and avatars. The service commits."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_premise(
        self, premise_id: UUID, *, lock: bool = False
    ) -> Premise | None:
        """Return a premise with its photos.
        * means that everything following it can only be passed by name.

        Args:
            premise_id: The premise to load.
            lock: Lock the row until the end of the transaction, so parallel
                uploads cannot exceed the photo limit.
        """
        stmt = (
            select(Premise)
            .where(Premise.id == premise_id)
            .options(selectinload(Premise.photos))
            .execution_options(populate_existing=True)
        )
        if lock:
            stmt = stmt.with_for_update()
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_photos(
        self, premise_ids: Collection[UUID]
    ) -> dict[UUID, list[PremisePhoto]]:
        """Return the photos of several premises in display order."""
        photos: dict[UUID, list[PremisePhoto]] = {pid: [] for pid in premise_ids}
        if photos:
            stmt = (
                select(PremisePhoto)
                .where(PremisePhoto.premise_id.in_(premise_ids))
                .order_by(PremisePhoto.position)
            )
            result = await self.session.execute(stmt)
            for photo in result.scalars():
                photos[photo.premise_id].append(photo)
        return photos

    async def get_user_for_update(self, user_id: UUID) -> User:
        """Load the user again and lock the row until the transaction ends."""
        stmt = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
