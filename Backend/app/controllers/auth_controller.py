"""Auth controller: thin HTTP-to-service adapter with zero business logic."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.auth_schema import (
    AuthTokenResponse,
    LoginRequest,
    SignupRequest,
    UserResponse,
)
from app.services.auth_service import auth_service


async def signup_controller(
    db: AsyncSession, payload: SignupRequest
) -> AuthTokenResponse:
    """Delegate user registration to AuthService."""
    return await auth_service.signup(db=db, payload=payload)


async def login_controller(
    db: AsyncSession, payload: LoginRequest
) -> AuthTokenResponse:
    """Delegate user login to AuthService."""
    return await auth_service.login(db=db, payload=payload)


async def me_controller(db: AsyncSession, user_id: int) -> UserResponse:
    """Delegate current user profile lookup to AuthService."""
    return await auth_service.get_profile(db=db, user_id=user_id)
