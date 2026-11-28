"""
Authentication and User Registration Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.database import get_db
from marketmind.core.security import verify_password, get_password_hash, create_access_token
from marketmind.models.user import User, UserPermissions
from marketmind.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    TokenResponse,
    UserProfileResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse)
async def register_user(request: UserRegisterRequest, db: AsyncSession = Depends(get_db)):
    stmt = select(User).where((User.username == request.username) | (User.email == request.email))
    res = await db.execute(stmt)
    if res.scalars().first():
        raise HTTPException(status_code=400, detail="Username or Email already registered")

    user = User(
        username=request.username,
        email=request.email,
        hashed_password=get_password_hash(request.password),
        role="trader",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    permissions = UserPermissions(
        user_id=user.id,
        can_execute_paper_trades=True,
        can_approve_live_trades=False,
    )
    db.add(permissions)
    await db.commit()

    token = create_access_token(data={"sub": user.username, "role": user.role})
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        role=user.role,
        username=user.username,
    )


@router.post("/login", response_model=TokenResponse)
async def login_user(request: UserLoginRequest, db: AsyncSession = Depends(get_db)):
    stmt = select(User).where(User.username == request.username)
    res = await db.execute(stmt)
    user = res.scalars().first()
    if not user or not verify_password(request.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    token = create_access_token(data={"sub": user.username, "role": user.role})
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        role=user.role,
        username=user.username,
    )
