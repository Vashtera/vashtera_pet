import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from core.config import settings
from fastapi import HTTPException, UploadFile, status
from models.premises_model import Premise, PremisePhoto
from models.users_model import User
from repositories.photos_repo import PhotoRepo
from sqlalchemy.ext.asyncio import AsyncSession
from utils.image_exceptions import ImageTooLargeError, InvalidImageError
from utils.image_utils import (
    OUTPUT_CONTENT_TYPE,
    OUTPUT_EXTENSION,
    reencode_image,
)
from utils.s3_utils import PREMISE_PHOTOS, PROFILE_PICS, S3Storage, StorageError

logger = logging.getLogger(__name__)

PHOTO_MAX_SIDE = 2000
AVATAR_MAX_SIDE = 512


class PhotoService:
    """Premise photos and avatars: files in S3, their names in PostgreSQL.

    Order of the steps, so that the database never points to a missing file:
    an upload writes S3 first and the database second, a removal changes the
    database first and S3 second.
    """

    def __init__(self, db: AsyncSession, storage: S3Storage):
        """Keep the session (one transaction per change) and the S3 storage."""
        self.session = db
        self.repo = PhotoRepo(db)
        self.storage = storage

    async def add_premise_photo(
        self, premise_id: UUID, user_id: UUID, file: UploadFile
    ) -> PremisePhoto:
        """Add a photo to the user's premise, after the existing ones.

        Raises:
            HTTPException: 404 if the premise does not exist, 403 if it belongs
                to another user, 409 if it has the maximum number of photos,
                413 or 415 if the file is refused, 502 if S3 failed.
        """
        # Checked before the slow part, and again under a lock before saving.
        self._check_can_add(await self.repo.get_premise(premise_id), user_id)
        async with self._uploaded(PREMISE_PHOTOS, file, PHOTO_MAX_SIDE) as file_name:
            premise = self._check_can_add(
                await self.repo.get_premise(premise_id, lock=True), user_id
            )
            position = premise.photos[-1].position + 1 if premise.photos else 0
            photo = PremisePhoto(file_name=file_name, position=position)
            premise.photos.append(photo)
            await self.session.commit()
        return photo

    async def delete_premise_photo(
        self, premise_id: UUID, photo_id: UUID, user_id: UUID
    ) -> None:
        """Delete a photo of the user's premise.

        Raises:
            HTTPException: 404 if the premise or the photo does not exist, 403
                if the premise belongs to another user.
        """
        premise = self._check_owner(
            await self.repo.get_premise(premise_id, lock=True), user_id
        )
        photo = next((p for p in premise.photos if p.id == photo_id), None)
        if photo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found"
            )
        premise.photos.remove(photo)
        await self.session.commit()
        await self.storage.delete(PREMISE_PHOTOS, [photo.file_name])

    async def set_avatar(self, user_id: UUID, file: UploadFile) -> User:
        """Save a new avatar and delete the previous file.

        Raises:
            HTTPException: 413 or 415 if the file is refused, 502 if S3 failed.
        """
        async with self._uploaded(PROFILE_PICS, file, AVATAR_MAX_SIDE) as file_name:
            user, old_name = await self._replace_avatar(user_id, file_name)
        if old_name:
            await self.storage.delete(PROFILE_PICS, [old_name])
        return user

    async def delete_avatar(self, user_id: UUID) -> None:
        """Remove the avatar. Does nothing if there is none."""
        _, old_name = await self._replace_avatar(user_id, None)
        if old_name:
            await self.storage.delete(PROFILE_PICS, [old_name])

    async def _replace_avatar(
        self, user_id: UUID, file_name: str | None
    ) -> tuple[User, str | None]:
        """Store the new name and return the user with the previous name.

        The row lock makes parallel changes run one after another, so each of
        them sees, and later deletes, the file of the one before.
        """
        user = await self.repo.get_user_for_update(user_id)
        old_name = user.image_file
        user.image_file = file_name
        await self.session.commit()
        return user, old_name

    @asynccontextmanager
    async def _uploaded(
        self, prefix: str, file: UploadFile, max_side: int
    ) -> AsyncIterator[str]:
        """Check the file, upload it and yield its new name.

        If the block fails (for example the commit), the uploaded object is
        deleted again and the error continues.
        """
        # Ends the read transaction, so no database connection is held while
        # the image is processed and uploaded.
        await self.session.commit()
        data = await self._read_image(file, max_side)
        file_name = f"{uuid4()}.{OUTPUT_EXTENSION}"
        try:
            await self.storage.put(prefix, file_name, data, OUTPUT_CONTENT_TYPE)
        except StorageError:
            # S3 may have saved the object although the answer was lost.
            await self.storage.delete(prefix, [file_name])
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The photo could not be saved. Please try again.",
            )
        try:
            yield file_name
        except Exception:
            await self.session.rollback()
            await self.storage.delete(prefix, [file_name])
            raise

    @staticmethod
    async def _read_image(file: UploadFile, max_side: int) -> bytes:
        """Read at most the allowed size and return the re-encoded image."""
        limit = settings.max_uploads_bytes
        data = await file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"The file is larger than {limit // (1024 * 1024)} MB.",
            )
        try:
            return await reencode_image(data, max_side)
        except ImageTooLargeError:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="The image has too many pixels.",
            )
        except InvalidImageError:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="The file is not a valid JPEG, PNG or WebP image.",
            )

    @staticmethod
    def _check_owner(premise: Premise | None, user_id: UUID) -> Premise:
        """Return the premise if the user owns it, otherwise raise 404 or 403."""
        if premise is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Premise not found"
            )
        if premise.landlord_id != user_id:
            logger.warning(
                "Photo change rejected: user is not landlord, user_id=%s, premise_id=%s",
                user_id,
                premise.id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a landlord of this premise",
            )
        return premise

    @classmethod
    def _check_can_add(cls, premise: Premise | None, user_id: UUID) -> Premise:
        """Like ``_check_owner``, and raise 409 if there is no room for a photo."""
        premise = cls._check_owner(premise, user_id)
        limit = settings.max_photos_per_premise
        if len(premise.photos) >= limit:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A premise can have at most {limit} photos.",
            )
        return premise
