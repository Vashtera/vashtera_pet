import logging
from typing import NoReturn
from uuid import UUID

from cache.redis import RedisCacheBackend
from fastapi import HTTPException, status
from repositories.bookings_repo import BookingRepo
from repositories.photos_repo import PhotoRepo
from repositories.premises_repo import PremiseRepo
from schemas.premises_scheme import (
    AddressCreate,
    FeatureCreate,
    PendingPremisePage,
    PremiseCreate,
    PremisePage,
    PremisePhotoResponse,
    PremiseResponse,
    PremiseSearch,
    PremiseUpdate,
    SetPremiseInCache,
    ShortPremiseResponse,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from utils.s3_utils import PREMISE_PHOTOS, S3Storage

logger = logging.getLogger(__name__)

# Search parameters that describe the page/order, not what the user looks for.
NOT_A_FILTER = {"sort", "order", "limit", "offset"}


class PremiseService:
    def __init__(self, db: AsyncSession, cache: RedisCacheBackend, storage: S3Storage):
        """Create the repositories and keep the shared Redis and S3 backends."""
        self.storage = storage
        self.photo_repo = PhotoRepo(db)
        self.session = PremiseRepo(db)
        self.booking_repo = BookingRepo(db)
        self.cache = cache

    async def search_premises(
        self, filters: PremiseSearch, user_id: UUID | None = None
    ) -> PremisePage:
        """Search premises and remember the search for logged-in users.

        Args:
            filters: Search parameters from the query string.
            user_id: The current user, or None for guests (guests have no
                search history).

        Returns:
            One page of results and the total number of matches.

        Raises:
            HTTPException: 400 if only one of the dates is given, if check-out
                is not after check-in, or if price_min is above price_max.
        """
        if (filters.date_from is None) != (filters.date_to is None):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Give both date_from and date_to, or neither.",
            )
        if filters.date_from and filters.date_from >= filters.date_to:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The check-out date must be later than the check-in date.",
            )
        if (
            filters.price_min is not None
            and filters.price_max is not None
            and filters.price_min > filters.price_max
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="price_min cannot be greater than price_max.",
            )

        premises, total = await self.session.search_premises(filters)

        if user_id is not None:
            saved = self._normalize_for_history(filters)
            # Only real searches go to the history, not "show me everything".
            if saved.keys() - NOT_A_FILTER:
                await self.cache.set_for_searching_history(user_id, saved)

        items = [ShortPremiseResponse.model_validate(p) for p in premises]
        await self.cache.fill_views(items)
        return PremisePage(
            items=items,
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    @staticmethod
    def _normalize_for_history(filters: PremiseSearch) -> dict:
        """Turn search filters into a stable dict for the search history.

        Empty filters and pagination are dropped, and city/district are
        lower-cased, so "Aktobe" and "aktobe " are saved as the same search
        (the history removes duplicates).
        """
        saved = filters.model_dump(
            # exclude_none=True - removes from the dictionary fields that were not specified by the user
            # exclude={"limit", "offset"} - removes pagination parameters.
            mode="json",
            exclude_none=True,
            exclude={"limit", "offset"},
        )
        for key in ("city", "district"):
            if key in saved:
                saved[key] = saved[key].strip().lower()
        return saved

    async def get_premise_by_id(self, premise_id: UUID, user_id: UUID | None = None):
        """Retrieves a premise by its identifier.

        For a logged-in user the premise is served from their viewing history
        if it is there, and otherwise loaded from the database and added to
        the history. Guests always get it from the database.

        Every open by a guest counts as a view. A logged-in user is counted
        only when the premise is not in their viewing history yet.

        Args:
            premise_id (UUID): Unique identifier of the premise.
            user_id (UUID | None): The current user, or None for guests.

        Returns:
            The premise object found in the database (or in the history).

        Raises:
            HTTPException: With status 404 (NOT FOUND) if no premise
                with the given `premise_id` exists.
        """
        if user_id is not None:
            cached_premises = await self.cache.get_viewing_history(user_id)
            for item in cached_premises:
                # IDs are stored as strings in the JSON.
                if item.get("id") == str(premise_id):
                    cached = SetPremiseInCache.model_validate(item)
                    # A repeated view moves the premise back to the top.
                    # Saved before the views are filled: the history removes
                    # duplicates by comparing the stored text.
                    await self.cache.set_for_viewing_history(user_id, cached)
                    await self.cache.fill_views([cached])
                    await self._fill_photos([cached])
                    await self._fill_statuses([cached])
                    return cached

        premise = await self.session.get_premise_by_id(premise_id)
        if not premise:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Premise with id {premise_id} not found",
            )
        if user_id is not None:
            snapshot = SetPremiseInCache.model_validate(premise)
            snapshot.photos = []  # always read from the database
            await self.cache.set_for_viewing_history(user_id, snapshot)
        await self.cache.set_a_view_to_premise(premise_id)
        response = PremiseResponse.model_validate(premise)
        response.views = await self.cache.get_a_views_of_premise(premise_id)
        return response

    async def list_my_premises(self, landlord_id: UUID) -> list[ShortPremiseResponse]:
        """Return all premises owned by the user, newest first."""
        premises = await self.session.list_by_landlord(landlord_id)
        items = [ShortPremiseResponse.model_validate(p) for p in premises]
        await self.cache.fill_views(items)
        return items

    async def get_search_history(self, user_id: UUID) -> list[dict]:
        """Return the user's last searches (filters), newest first."""
        return await self.cache.get_searching_history(user_id)

    async def get_viewing_history(self, user_id: UUID) -> list[PremiseResponse]:
        """Return the user's last viewed premises, newest first."""
        history = await self.cache.get_viewing_history(user_id)
        items = [PremiseResponse.model_validate(item) for item in history]
        await self.cache.fill_views(items)
        await self._fill_photos(items)
        await self._fill_statuses(items)
        return items

    async def _fill_statuses(self, premises: list[PremiseResponse]) -> None:
        """Set the current status on premises that come from the viewing history.

        The history keeps old copies, and the premise may be archived by now.
        """
        statuses = await self.session.get_statuses([p.id for p in premises])
        for premise in premises:
            premise.status = statuses.get(premise.id, premise.status)

    async def _fill_photos(self, premises: list[PremiseResponse]) -> None:
        """Set the current photos on premises that come from the viewing history.

        The history keeps old copies, and their photos may be deleted by now.
        """
        photos = await self.photo_repo.get_photos([p.id for p in premises])
        for premise in premises:
            premise.photos = [
                PremisePhotoResponse.model_validate(p) for p in photos[premise.id]
            ]

    async def create_premise(
        self,
        address: AddressCreate,
        features: FeatureCreate,
        landlord_id: UUID,
        premise_data: PremiseCreate,
    ):
        """Creates a new premise.

        Delegates persistence to the database layer, passing the address,
        features, landlord and premise details, and returns the newly
        created premise.

        Args:
            address (AddressCreate): Full address data of the premise.
            features (FeatureCreate): Features and amenities of the premise.
            landlord_id (UUID): Identifier of the landlord who owns the premise.
            premise_data (PremiseCreate): Data required to create the premise.

        Returns:
            The newly created premise object.
        """
        premise = await self.session.create_premise(
            address, features, landlord_id, premise_data
        )
        return premise

    async def delete_premise(self, premise_id: UUID, user_id: UUID) -> None:
        """Deletes a premise owned by the given user.

        Verifies that the premise exists and that the requesting user is its
        landlord before deleting it. For security, the same "Premise not found"
        message is used for both the missing and the not-owned cases.

        Args:
            premise_id (UUID): Unique identifier of the premise to delete.
            user_id (UUID): Identifier of the user requesting the deletion.
                Must match the premise's `landlord_id`.

        Raises:
            HTTPException: With status 404 (NOT FOUND) if no premise with the
                given `premise_id` exists.
            HTTPException: With status 403 (FORBIDDEN) if the premise belongs
                to a different landlord than `user_id`.
            HTTPException: With status 409 (CONFLICT) if the premise has
                bookings.
        """
        premise = await self.session.get_premise_by_id(premise_id)
        if not premise:
            logger.warning(
                "Delete premise rejected: premise not found, premise_id=%s", premise_id
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Premise not found",
            )

        if premise.landlord_id != user_id:
            logger.warning(
                "Delete premise rejected: user is not landlord, user_id=%s, premise_id=%s",
                user_id,
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a landlord of this premise",
            )

        # Bookings (and their payments) reference the premise, so deleting it
        # would break the booking and money history.
        if await self.booking_repo.premise_has_bookings(premise_id):
            logger.warning(
                "Delete premise rejected: premise has bookings, premise_id=%s",
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This premise has bookings and cannot be deleted, add your premise in archive.",
            )

        try:
            photo_files = await self.session.delete_premise_by_id(premise_id)
        except IntegrityError:
            # A booking was created between the check above and the delete:
            # the foreign key rejected the delete, same answer as above.
            logger.warning(
                "Delete premise rejected by foreign key: premise_id=%s", premise_id
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This premise has bookings and cannot be deleted, add your premise in archive.",
            )
        await self.storage.delete(PREMISE_PHOTOS, photo_files)

    async def update_premise_by_id(
        self, premise_id: UUID, premise_data: PremiseUpdate, user_id: UUID
    ):
        """Updates a premise owned by the given user.

        Verifies that the premise exists and that the requesting user is its
        landlord, then applies the provided changes. For security, the same
        "Premise not found" message is used for both the missing and the
        not-owned cases.

        Args:
            premise_id (UUID): Unique identifier of the premise to update.
            premise_data (PremiseUpdate): Fields to update on the premise.
            user_id (UUID): Identifier of the user requesting the update.
                Must match the premise's `landlord_id`.

        Returns:
            The premise object as it was retrieved before the update was
            applied.

        Raises:
            HTTPException: With status 404 (NOT FOUND) if no premise with the
                given `premise_id` exists.
            HTTPException: With status 403 (FORBIDDEN) if the premise belongs
                to a different landlord than `user_id`.
        """
        premise = await self.session.get_premise_by_id(premise_id)
        if not premise:
            logger.warning(
                "Update premise rejected: premise not found, premise_id=%s", premise_id
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Premise not found",
            )

        if premise.landlord_id != user_id:
            logger.warning(
                "Update premise rejected: user is not landlord, user_id=%s, premise_id=%s",
                user_id,
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a landlord of this premise",
            )

        await self.session.update_premise_by_id(premise_id, premise_data)
        return premise

    async def list_pending(self, limit: int, offset: int) -> PendingPremisePage:
        """Return one page of premises awaiting approval, oldest first."""
        premises, total = await self.session.list_pending(limit, offset)
        items = [PremiseResponse.model_validate(p) for p in premises]
        await self.cache.fill_views(items)
        return PendingPremisePage(items=items, total=total, limit=limit, offset=offset)

    @staticmethod
    def _raise_not_pending(premise_id: UUID) -> NoReturn:
        """Raise 409: the premise was already approved, rejected or archived."""
        logger.warning("Moderation rejected: not pending, premise_id=%s", premise_id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This premise is no longer awaiting approval.",
        )

    async def update_premise_status_to_available(self, premise_id: UUID) -> None:
        premise = await self.session.get_premise_by_id(premise_id)
        if not premise:
            logger.warning(
                "Update premise status to available rejected: premise not found, premise_id=%s",
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Premise not found",
            )
        if not await self.session.update_premise_status_to_available(premise_id):
            self._raise_not_pending(premise_id)

    async def update_premise_status_to_cancelled(self, premise_id: UUID) -> None:
        premise = await self.session.get_premise_by_id(premise_id)
        if not premise:
            logger.warning(
                "Update premise status to cancelled rejected: premise not found, premise_id=%s",
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Premise not found",
            )
        if not await self.session.update_premise_status_to_cancelled(premise_id):
            self._raise_not_pending(premise_id)

    async def update_premise_status_to_archived(
        self, premise_id: UUID, landlord_id: UUID
    ) -> None:
        premise = await self.session.get_premise_by_id(premise_id)
        if not premise:
            logger.warning(
                "Update premise status to archived rejected: premise not found, premise_id=%s",
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Premise not found",
            )
        if premise.landlord_id != landlord_id:
            logger.warning(
                "Update premise rejected: user is not landlord, user_id=%s, premise_id=%s",
                landlord_id,
                premise_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a landlord of this premise",
            )
        await self.session.update_premise_status_to_archived(premise_id, landlord_id)
