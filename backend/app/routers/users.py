from datetime import timedelta
from typing import Annotated
from uuid import UUID

from auth import (
    CurrentAdmin,
    CurrentModerator,
    CurrentUser,
    clear_auth_cookie,
    create_access_token,
    set_auth_cookie,
)
from core.config import settings
from database import get_db
from dependencies.rate_limit import limit_forgot_password
from fastapi import APIRouter, BackgroundTasks, Depends, Response, UploadFile, status
from fastapi.security import OAuth2PasswordRequestForm
from routers.bookings import get_booking_service
from routers.premises import get_photo_service, get_premise_service
from schemas.bookings_scheme import BookingResponse
from schemas.premises_scheme import PremiseResponse, ShortPremiseResponse
from schemas.users_scheme import (
    AdminPrivate,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ModeratorPrivate,
    ResetPasswordRequest,
    Token,
    UserCreate,
    UserPrivate,
    UserTopUpBalance,
)
from services.bookings_service import BookingService
from services.photos_service import PhotoService
from services.premises_service import PremiseService
from services.users_service import UserService

router = APIRouter()


def get_user_service(session=Depends(get_db)):
    """Provide a `UserService` instance for request handlers.

    FastAPI dependency that builds a `UserService` on top of the database
    session for the current request.

    Args:
        session (AsyncSession): Database session injected via the `get_db`
            dependency.

    Returns:
        UserService: A service object bound to the given session, used by
            route handlers to work with user data.
    """
    return UserService(session)


@router.post(
    "/auth/sign-up", response_model=UserPrivate, status_code=status.HTTP_201_CREATED
)
async def create_user(user: UserCreate, db: UserService = Depends(get_user_service)):
    """Register a new user account.

    Validates the incoming registration data and delegates account creation
    to the user service.

    Args:
        user (UserCreate): Registration payload parsed from the JSON request body.
        db (UserService): User service used to create the account.
            Injected via the `get_user_service` dependency.

    Returns:
        UserPrivate: The newly created user, serialized with the private
            response schema.

    Raises:
        HTTPException: If registration fails, for example when a user with
            the same username or email already exists. Raised inside
            `UserService.register`.
    """
    return await db.register(user)


@router.post("/auth/sign-in", response_model=Token)
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
    db: UserService = Depends(get_user_service),
):
    """Authenticate a user and issue a JWT access token.

    Accepts credentials in the OAuth2 password flow format
    (application/x-www-form-urlencoded), verifies them through the user
    service, and creates an access token whose `sub` claim contains the
    user's ID.

    Args:
        form_data (OAuth2PasswordRequestForm): Login form data: `username`
            and `password` (plus optional OAuth2 fields such as `scope`).
        db (UserService): User service used to authenticate the user.
            Injected via the `get_user_service` dependency.

    Returns:
        Token: An object with the following fields:
            - access_token (str): signed JWT whose `sub` claim is `str(user.id)`;
            - token_type (str): always `"bearer"`.

    Raises:
        HTTPException: If authentication fails (invalid username or
            password). Raised inside `UserService.authenticate_user`.

    Note:
        The token lifetime is controlled by the
        `settings.access_token_expire_minutes` setting.
    """
    user = await db.authenticate_user(form_data)

    # Create access token with user_id as subject
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": str(user.id)},
        expires_delta=access_token_expires,
    )
    # The browser frontend uses the httpOnly cookie; the token in the body
    # is for Swagger UI and other API clients.
    set_auth_cookie(response, access_token)
    return Token(access_token=access_token, token_type="bearer")


@router.post("/auth/sign-out", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(response: Response) -> None:
    """Sign out the browser by deleting the auth cookie.

    JWTs cannot be revoked on the server: a copied token stays valid until it
    expires (``ACCESS_TOKEN_EXPIRE_MINUTES``). Deleting the cookie ends the
    browser session.
    """
    clear_auth_cookie(response)


@router.get("/me", response_model=UserPrivate, status_code=status.HTTP_200_OK)
async def read_me(user: CurrentUser):
    """Return the current user's profile, including the balance."""
    return user


@router.get(
    "/moderator", response_model=ModeratorPrivate, status_code=status.HTTP_200_OK
)
async def read_moderator(moderator: CurrentModerator):
    """Return the current moderator's profile, including the balance."""
    return moderator


@router.get("/admin", response_model=AdminPrivate, status_code=status.HTTP_200_OK)
async def read_admin(admin: CurrentAdmin):
    """Return the current admin's profile, including the balance."""
    return admin


@router.put("/me/avatar", response_model=UserPrivate, status_code=status.HTTP_200_OK)
async def set_avatar(
    file: UploadFile,
    user: CurrentUser,
    photos: PhotoService = Depends(get_photo_service),
):
    """Save a new avatar (JPEG, PNG or WebP) for the current user."""
    return await photos.set_avatar(user.id, file)


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
async def delete_avatar(
    user: CurrentUser, photos: PhotoService = Depends(get_photo_service)
):
    """Remove the avatar of the current user."""
    await photos.delete_avatar(user.id)


@router.post(
    "/forgot-password",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_forgot_password)],
)
async def forgot_password(
    request_data: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: UserService = Depends(get_user_service),
):
    return await db.forgot_password(request_data, background_tasks)


@router.post("/reset-password", status_code=status.HTTP_200_OK)
async def reset_password(
    request_data: ResetPasswordRequest,
    db: UserService = Depends(get_user_service),
):
    return await db.reset_password(request_data)


@router.patch("/me/password", status_code=status.HTTP_200_OK)
async def change_password(
    password_data: ChangePasswordRequest,
    current_user: CurrentUser,
    db: UserService = Depends(get_user_service),
):
    return await db.change_password(current_user, password_data)


@router.get(
    "/me/bookings",
    response_model=list[BookingResponse],
    status_code=status.HTTP_200_OK,
)
async def my_bookings(
    user: CurrentUser, db: BookingService = Depends(get_booking_service)
):
    """Return the bookings the current user made as a renter, newest first."""
    return await db.list_renter_bookings(user.id)


@router.get(
    "/me/premises",
    response_model=list[ShortPremiseResponse],
    status_code=status.HTTP_200_OK,
)
async def my_premises(
    user: CurrentUser, db: PremiseService = Depends(get_premise_service)
):
    """Return the premises the current user owns as a landlord, newest first."""
    return await db.list_my_premises(user.id)


@router.get(
    "/me/premises/bookings",
    response_model=list[BookingResponse],
    status_code=status.HTTP_200_OK,
)
async def bookings_of_my_premises(
    user: CurrentUser, db: BookingService = Depends(get_booking_service)
):
    """Return all bookings of the current user's premises, newest first."""
    return await db.list_landlord_bookings(user.id)


@router.get(
    "/me/search-history", response_model=list[dict], status_code=status.HTTP_200_OK
)
async def my_search_history(
    user: CurrentUser, db: PremiseService = Depends(get_premise_service)
):
    """Return the current user's last searches (filters), newest first.

    Empty if Redis is unavailable.
    """
    return await db.get_search_history(user.id)


@router.get(
    "/me/viewed", response_model=list[PremiseResponse], status_code=status.HTTP_200_OK
)
async def my_viewed_premises(
    user: CurrentUser, db: PremiseService = Depends(get_premise_service)
):
    """Return the premises the current user viewed last, newest first.

    Empty if Redis is unavailable.
    """
    return await db.get_viewing_history(user.id)


@router.post("/me/top-up", status_code=status.HTTP_200_OK)
async def top_up_balance(
    user: CurrentUser,
    top_up_amount: UserTopUpBalance,
    db: UserService = Depends(get_user_service),
) -> None:
    """
    This function is only intended to top up virtual money for
    the purpose of gaining experience using the platform.
    In the future, I may add real escrow payments.

    The path is ``/me/top-up``: the user is always taken from the access
    token, so nobody can top up another user's balance by changing the URL.

    Args:
        user - this is a registered user who has passed the verification in `auth.py`
        top_up_amount - Balance top-up schema containing only the `amount` field
        db - Dependency that passes the user's session to the service
    """
    await db.top_up_balance(user.id, top_up_amount)


@router.patch("/admin/update-role", status_code=status.HTTP_200_OK)
async def update_user_role_to_moderator(
    user_id: UUID,
    current_admin: CurrentAdmin,
    db: UserService = Depends(get_user_service),
) -> None:
    await db.update_user_role_to_moderator(user_id)
