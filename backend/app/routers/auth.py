from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.email import send_password_reset_email
from app.core.database import get_db
from app.core.security import get_password_hash, verify_password, create_access_token, decode_access_token
from app.models.user import User, UserRole
from app.models.business import Business
from app.schemas.auth import (
    UserSignupRequest,
    UserLoginRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
    UpdateProfileRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_id_str = decode_access_token(token)
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        user_id = int(user_id_str)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    stmt = select(User).where(User.id == user_id).options(selectinload(User.businesses))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return user


def build_user_response(user: User) -> UserResponse:
    business = user.businesses[0] if user.businesses else None
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        country=user.country or "India",
        role=user.role.value if hasattr(user.role, "value") else str(user.role),
        business_name=business.name if business else None,
        business_category=business.category if business else None,
        current_plan_slug=getattr(user, "current_plan_slug", "starter") or "starter",
        billing_cycle=getattr(user, "billing_cycle", "monthly") or "monthly",
        subscription_status=getattr(user, "subscription_status", "trial") or "trial",
        subscription_renews_at=getattr(user, "subscription_renews_at", None),
    )


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(req: UserSignupRequest, db: AsyncSession = Depends(get_db)):
    """
    Register a new user and create their primary business in PostgreSQL.
    """
    normalized_email = str(req.email).lower().strip()
    existing_stmt = select(User).where(User.email == normalized_email)
    existing_res = await db.execute(existing_stmt)
    if existing_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    # 14 days trial expiration default
    trial_expires = datetime.now(timezone.utc) + timedelta(days=14)

    # Create User
    new_user = User(
        email=normalized_email,
        hashed_password=get_password_hash(req.password),
        full_name=req.full_name,
        phone=req.phone,
        country=req.country or "India",
        role=UserRole.USER,
        is_active=True,
        current_plan_slug="starter",
        billing_cycle="monthly",
        subscription_status="trial",
        subscription_renews_at=trial_expires,
    )
    db.add(new_user)
    await db.flush()  # Populates new_user.id

    # Create Business
    new_business = Business(
        name=req.business_name.strip(),
        category=req.business_category or "Restaurant",
        user_id=new_user.id,
    )
    db.add(new_business)
    await db.commit()

    # Reload user with relationships
    stmt = select(User).where(User.id == new_user.id).options(selectinload(User.businesses))
    reloaded_res = await db.execute(stmt)
    user = reloaded_res.scalar_one()

    # Generate JWT Token
    token = create_access_token(subject=user.id)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=build_user_response(user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(req: UserLoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Authenticate user via email and password, returning a JWT token.
    """
    stmt = select(User).where(User.email == str(req.email).lower().strip()).options(selectinload(User.businesses))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    token = create_access_token(subject=user.id)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=build_user_response(user),
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Get current logged in user details.
    """
    return build_user_response(current_user)


@router.post("/forgot-password")
async def forgot_password(
    req: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Generate a password reset token for valid user email.
    """
    normalized_email = str(req.email).lower().strip()
    stmt = select(User).where(User.email == normalized_email)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    # Avoid user enumeration in API response
    if not user:
        return {
            "message": "If an account with that email exists, password reset instructions have been sent to your inbox.",
        }

    # Generate token valid for 30 minutes
    reset_token = create_access_token(
        subject=f"reset:{user.id}:{user.email}",
        expires_delta=timedelta(minutes=30),
    )

    # Dynamically select frontend origin from request or env settings
    origin = request.headers.get("origin") or request.headers.get("referer")
    if origin and "http" in origin:
        base_url = origin.rstrip("/").split("#")[0].rstrip("/")
    else:
        base_url = (settings.FRONTEND_URL or "http://localhost:5173").rstrip("/")

    reset_url = f"{base_url}/#/reset-password?token={reset_token}"
    send_password_reset_email(
        to_email=user.email,
        full_name=user.full_name,
        reset_url=reset_url,
        token=reset_token,
    )

    return {
        "message": "Password reset email instructions have been sent to your email address.",
    }


@router.post("/reset-password")
async def reset_password(req: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """
    Verify reset token and update user password in PostgreSQL.
    """
    subject = decode_access_token(req.token)
    if not subject or not subject.startswith("reset:"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    parts = subject.split(":")
    if len(parts) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed reset token.")

    user_id = int(parts[1])
    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found.")

    user.hashed_password = get_password_hash(req.new_password)
    await db.commit()

    return {"message": "Password has been successfully reset. You can now log in with your new password."}


@router.put("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Change user password after verifying their current password.
    """
    if not verify_password(req.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password does not match.",
        )

    if req.current_password == req.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password.",
        )

    current_user.hashed_password = get_password_hash(req.new_password)
    await db.commit()

    return {"message": "Password changed successfully."}


@router.put("/profile", response_model=UserResponse)
async def update_profile(
    req: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update logged-in user profile attributes.
    """
    if req.full_name is not None:
        current_user.full_name = req.full_name.strip()
    if req.phone is not None:
        current_user.phone = req.phone.strip() if req.phone.strip() else None
    if req.country is not None:
        current_user.country = req.country.strip()

    await db.commit()
    await db.refresh(current_user)

    stmt = select(User).where(User.id == current_user.id).options(selectinload(User.businesses))
    res = await db.execute(stmt)
    reloaded_user = res.scalar_one()

    return build_user_response(reloaded_user)


@router.delete("/account")
async def deactivate_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Soft-deactivate account.
    """
    current_user.is_active = False
    await db.commit()
    return {"message": "Your account has been deactivated successfully."}
