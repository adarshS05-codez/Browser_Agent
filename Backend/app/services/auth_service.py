"""Authentication business logic: user registration, login, and profile lookup."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user_model import User
from app.schemas.auth_schema import (
    AuthTokenResponse,
    LoginRequest,
    SignupRequest,
    UserResponse,
)


class AuthService:
    """Handles user signup, credential verification, and token issuance."""

    async def signup(self, db: AsyncSession, payload: SignupRequest) -> AuthTokenResponse:
        """Register a new user and return an initial JWT access token."""
        existing = await db.execute(select(User).where(User.email == payload.email))
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            full_name=payload.full_name.strip(),
            email=payload.email.lower().strip(),
            hashed_password=hash_password(payload.password),
        )
        db.add(user)
        await db.flush()
        await db.refresh(user)

        token = create_access_token(subject=user.id, extra_claims={"email": user.email})
        return AuthTokenResponse(
            access_token=token,
            user=UserResponse.model_validate(user),
        )

    async def login(self, db: AsyncSession, payload: LoginRequest) -> AuthTokenResponse:
        """Verify email and password and issue a JWT access token."""
        result = await db.execute(
            select(User).where(User.email == payload.email.lower().strip())
        )
        user = result.scalar_one_or_none()
        if not user or not verify_password(payload.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        token = create_access_token(subject=user.id, extra_claims={"email": user.email})
        return AuthTokenResponse(
            access_token=token,
            user=UserResponse.model_validate(user),
        )

    async def get_profile(self, db: AsyncSession, user_id: int) -> UserResponse:
        """Fetch the authenticated user's profile."""
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )
        return UserResponse.model_validate(user)


auth_service = AuthService()
