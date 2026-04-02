import datetime
import hashlib

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from ..database import get_db
from ..models import User, Session
from ..schemas import UserCreate, UserPublic, Token, LoginRequest, MessageResponse
from ..auth import (
    get_password_hash, verify_password, create_access_token, create_refresh_token,
    get_user, get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS,
    create_jwt_payload, save_refresh_token, get_refresh_session, delete_refresh_session
)

router = APIRouter()

@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED, summary="Register a new user")
async def register_user(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    """Registers a new user with the provided details. Email must be unique."""
    existing_user = await get_user(db, user_in.email)
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    hashed_password = get_password_hash(user_in.password)
    db_user = User(
        email=user_in.email,
        hashed_password=hashed_password,
        full_name=user_in.full_name,
        role="user" # Default role
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user

@router.post("/login", response_model=Token, summary="Authenticate user and get JWT tokens")
async def login_for_access_token(login_data: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticates a user with email and password, returning access and refresh tokens."""
    user = await get_user(db, login_data.email)
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")

    # Create JWT payload
    jwt_payload = create_jwt_payload(user)

    # Create access token
    access_token_expires = datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(jwt_payload, expires_delta=access_token_expires)

    # Create refresh token and store its hash
    refresh_token_expires = datetime.timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    refresh_token = create_refresh_token(jwt_payload, expires_delta=refresh_token_expires)
    refresh_token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()

    # Store refresh token hash in DB
    await save_refresh_token(db, user.id, refresh_token_hash, datetime.datetime.utcnow() + refresh_token_expires)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60 # seconds
    }

@router.post("/refresh", response_model=Token, summary="Refresh access token using refresh token")
async def refresh_access_token(refresh_token: str, db: AsyncSession = Depends(get_db)):
    """Refreshes an expired access token using a valid refresh token."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        # Verify refresh token signature and expiration
        payload = jwt.decode(refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: int = payload.get("sub")
        user_email: str = payload.get("email")
        user_role: str = payload.get("role")
        if user_id is None or user_email is None or user_role is None:
            raise credentials_exception

        # Check if refresh token exists in DB and is not expired
        refresh_token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        db_session = await get_refresh_session(db, refresh_token_hash)

        if not db_session or db_session.expires_at < datetime.datetime.utcnow():
            # If token is invalid or expired, delete it from DB if it existed
            if db_session:
                await delete_refresh_session(db, db_session)
            raise credentials_exception

        # Get user from DB to ensure they are still active
        user = await get_user(db, user_email)
        if not user or not user.is_active:
            # If user is inactive or not found, invalidate the refresh token
            await delete_refresh_session(db, db_session)
            raise credentials_exception

        # Invalidate the old refresh token (one-time use or rotation)
        await delete_refresh_session(db, db_session)

        # Create new JWT payload
        jwt_payload = create_jwt_payload(user)

        # Create new access token
        access_token_expires = datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        new_access_token = create_access_token(jwt_payload, expires_delta=access_token_expires)

        # Create new refresh token and store its hash
        new_refresh_token_expires = datetime.timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        new_refresh_token = create_refresh_token(jwt_payload, expires_delta=new_refresh_token_expires)
        new_refresh_token_hash = hashlib.sha256(new_refresh_token.encode()).hexdigest()

        await save_refresh_token(db, user.id, new_refresh_token_hash, datetime.datetime.utcnow() + new_refresh_token_expires)

        return {
            "access_token": new_access_token,
            "refresh_token": new_refresh_token,
            "token_type": "bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
        }
    except JWTError:
        raise credentials_exception

@router.get("/me", response_model=UserPublic, summary="Get current user's profile")
async def read_users_me(current_user: User = Depends(get_current_user)):
    """Retrieves the profile information of the currently authenticated user."""
    return current_user

@router.post("/logout", response_model=MessageResponse, summary="Logout user and invalidate refresh token")
async def logout_user(refresh_token: str, db: AsyncSession = Depends(get_db)):
    """Invalidates the provided refresh token, effectively logging out the user from that session."""
    refresh_token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    db_session = await get_refresh_session(db, refresh_token_hash)

    if db_session:
        await delete_refresh_session(db, db_session)
        return {"message": "Successfully logged out"}
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Refresh token not found or already invalidated")