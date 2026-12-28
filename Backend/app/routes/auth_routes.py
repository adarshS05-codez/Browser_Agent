"""Authentication API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.auth_controller import (
    login_controller,
    me_controller,
    signup_controller,
)
from app.core.security import get_current_user_id
from app.database.database import get_db
from app.schemas.auth_schema import (
    AuthTokenResponse,
    LoginRequest,
    SignupRequest,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/signup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def signup(
    payload: SignupRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Register a new user account."""
    return await signup_controller(db=db, payload=payload)


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate user credentials and return a JWT."""
    return await login_controller(db=db, payload=payload)


@router.get("/me", response_model=UserResponse)
async def get_me(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Return the authenticated user's profile."""
    return await me_controller(db=db, user_id=user_id)
