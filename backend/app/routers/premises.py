from typing import Annotated
from uuid import UUID

from auth import CurrentAdmin, CurrentModerator, CurrentUser, OptionalCurrentUser
from cache.redis import RedisCacheBackend, get_cache
from database import get_db
from fastapi import APIRouter, Depends, Query, UploadFile, status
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
)
from services.photos_service import PhotoService
from services.premises_service import PremiseService
from utils.s3_utils import S3Storage, get_storage

router = APIRouter()


def get_premise_service(
    session=Depends(get_db),
    cache: RedisCacheBackend = Depends(get_cache),
    storage: S3Storage = Depends(get_storage),
):
    """Provides a `PremiseService` instance as a FastAPI dependency.

    Args:
        session: Database session injected via the `get_db` dependency.
        cache: Shared Redis backend injected via the `get_cache` dependency.
        storage: Shared S3 storage, used to delete the photos of a premise.

    Returns:
        PremiseService: Service wrapping the given database session and cache.
    """
    return PremiseService(session, cache, storage)


def get_photo_service(
    session=Depends(get_db), storage: S3Storage = Depends(get_storage)
) -> PhotoService:
    """Provide a `PhotoService` for the current request."""
    return PhotoService(session, storage)


@router.get("", response_model=PremisePage, status_code=status.HTTP_200_OK)
async def search_premises(
    filters: Annotated[PremiseSearch, Query()],
    # Annotated[PremiseSearch, Query()]: FastAPI reads the query string
    # (?city=...&sort=...) and builds a single validated PremiseSearch object
    # from it, instead of declaring every filter as a separate parameter.
    # Invalid values are rejected with a 422 before the endpoint runs.
    current_user: OptionalCurrentUser,
    db: PremiseService = Depends(get_premise_service),
):
    """Searches premises with optional filters, sorting and pagination.

    Without any filter it lists all premises. For logged-in users the search
    is saved in their search history.

    Args:
        filters (PremiseSearch): Filters, sorting and pagination (query string).
        current_user (OptionalCurrentUser): The user, or None for guests.
        db (PremiseService): Premise service injected via dependency.

    Returns:
        PremisePage: The requested page of premises and the total count.
    """
    user_id = current_user.id if current_user else None
    return await db.search_premises(filters, user_id)


# Declared before "/{premise_id}", which would otherwise take "pending" as an id.
@router.get(
    "/pending", response_model=PendingPremisePage, status_code=status.HTTP_200_OK
)
async def list_pending_premises(
    current_moderator: CurrentModerator | CurrentAdmin,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: PremiseService = Depends(get_premise_service),
):
    """List the premises awaiting approval, oldest first. Moderators only."""
    return await db.list_pending(limit, offset)


@router.get(
    "/{premise_id}", response_model=PremiseResponse, status_code=status.HTTP_200_OK
)
async def get_premise_by_id(
    premise_id: UUID,
    current_user: OptionalCurrentUser,
    db: PremiseService = Depends(get_premise_service),
):
    """Returns a single premise by its identifier.

    Guests can view premises too; only logged-in users get a viewing history.

    Args:
        premise_id (UUID): Unique identifier of the premise (path parameter).
        current_user (OptionalCurrentUser): The user, or None for guests.
        db (PremiseService): Premise service injected via dependency.

    Returns:
        PremiseResponse: Detailed information about the premise.
    """
    user_id = current_user.id if current_user else None
    return await db.get_premise_by_id(premise_id, user_id)


@router.post(
    "/new", response_model=PremiseResponse, status_code=status.HTTP_201_CREATED
)
async def create_premise(
    address: AddressCreate,
    features: FeatureCreate,
    premise_data: PremiseCreate,
    current_user: CurrentUser,
    db: PremiseService = Depends(get_premise_service),
):
    """Creates a new premise owned by the current user.

    The authenticated user becomes the landlord of the new premise.

    Args:
        address (AddressCreate): Address data of the premise (request body).
        features (FeatureCreate): Features and amenities of the premise (request body).
        premise_data (PremiseCreate): Core premise details (request body).
        current_user (CurrentUser): Authenticated user, used as the landlord.
        db (PremiseService): Premise service injected via dependency.

    Returns:
        PremiseResponse: The newly created premise (HTTP 201).
    """
    return await db.create_premise(address, features, current_user.id, premise_data)


@router.delete("/{premise_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_premise(
    premise_id: UUID,
    current_user: CurrentUser,
    db: PremiseService = Depends(get_premise_service),
):
    """Deletes a premise owned by the current user.

    Args:
        premise_id (UUID): Unique identifier of the premise to delete
            (path parameter).
        current_user (CurrentUser): Authenticated user; must be the landlord
            of the premise.
        db (PremiseService): Premise service injected via dependency.

    Returns:
        None: An empty response with status 204 on success.
    """
    await db.delete_premise(premise_id, current_user.id)


@router.patch(
    "/{premise_id}", response_model=PremiseResponse, status_code=status.HTTP_200_OK
)
async def update_premise(
    premise_id: UUID,
    premise_data: PremiseUpdate,
    current_user: CurrentUser,
    db: PremiseService = Depends(get_premise_service),
):
    """Partially updates a premise owned by the current user.

    Args:
        premise_id (UUID): Unique identifier of the premise to update (path parameter).
        premise_data (PremiseUpdate): Fields to update (request body).
        current_user (CurrentUser): Authenticated user; must be the landlord of the premise.
        db (PremiseService): Premise service injected via dependency.

    Returns:
        PremiseResponse: The premise returned by the service.
    """
    return await db.update_premise_by_id(premise_id, premise_data, current_user.id)


@router.patch(
    "/moderator/premises/{premise_id}/approve", status_code=status.HTTP_200_OK
)
async def update_premise_status_to_available(
    premise_id: UUID,
    current_moderator: CurrentModerator,
    current_admin: CurrentAdmin,
    db: PremiseService = Depends(get_premise_service),
):
    await db.update_premise_status_to_available(premise_id)


@router.patch("/moderator/premises/{premise_id}/reject", status_code=status.HTTP_200_OK)
async def update_premise_status_to_cancelled(
    premise_id: UUID,
    current_moderator: CurrentModerator,
    current_admin: CurrentAdmin,
    db: PremiseService = Depends(get_premise_service),
):
    await db.update_premise_status_to_cancelled(premise_id)


@router.patch("/my-premises/{premise_id}/archive", status_code=status.HTTP_200_OK)
async def update_premise_status_to_archived(
    premise_id: UUID,
    current_user: CurrentUser,
    db: PremiseService = Depends(get_premise_service),
):
    await db.update_premise_status_to_archived(premise_id, current_user.id)


@router.post(
    "/{premise_id}/photos",
    response_model=PremisePhotoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_premise_photo(
    premise_id: UUID,
    file: UploadFile,
    current_user: CurrentUser,
    photos: PhotoService = Depends(get_photo_service),
):
    """Add a photo (JPEG, PNG or WebP) to a premise of the current user."""
    return await photos.add_premise_photo(premise_id, current_user.id, file)


@router.delete(
    "/{premise_id}/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_premise_photo(
    premise_id: UUID,
    photo_id: UUID,
    current_user: CurrentUser,
    photos: PhotoService = Depends(get_photo_service),
):
    """Delete a photo of a premise of the current user."""
    await photos.delete_premise_photo(premise_id, photo_id, current_user.id)
