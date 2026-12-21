from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.core import audit, google_connection, phone_verification
from app.core.config import settings
from app.core.email import is_email_configured, send_password_reset_email
from app.core.dev_otp_bypass import require_dev_otp_bypass
from app.core.phone_verification import require_phone
from app.core.database import get_db
from app.core.rate_limit import client_ip, enforce, reset
from app.core.trials import claim_trial
from app.core.session import end_session, is_remembered, revoke, session_token, start_session
from app.core.security import (
    create_access_token,
    decode_access_token,
    decode_claims,
    get_password_hash,
    hashes_match,
    keyed_hash,
    verify_password,
)
from app.models.user import User, UserRole, new_session_key
from app.models.auth_security import RevokedSession
from app.models.business import Business
from app.schemas.auth import (
    UserSignupBase,
    UserSignupRequest,
    UserLoginRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
    UpdateProfileRequest,
    SessionResponse,
    UserResponse,
    SendOTPRequest,
    VerifyOTPRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

MINUTE, HOUR = 60, 3600


#: Checked when no account matches, so both cases take equally long.
NO_ACCOUNT_HASH = get_password_hash("no account has this password")


def password_fingerprint(user: User) -> str:
    """Changes with the password, which makes every reset link single use."""
    return keyed_hash("password-reset", user.hashed_password)


async def get_current_user(
    token: Optional[str] = Depends(session_token),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    claims = decode_claims(token)
    user_id_str = claims.get("sub")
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

    session_id = str(claims.get("jti") or "")
    revoked = select(RevokedSession.session_id).where(RevokedSession.session_id == session_id).exists()
    stmt = select(User, revoked).where(User.id == user_id).options(selectinload(User.businesses))
    user, signed_out = (await db.execute(stmt)).one_or_none() or (None, True)

    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    if signed_out or not session_id or not hashes_match(str(claims.get("sid") or ""), user.session_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has ended. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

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
    )


def require_signup_open() -> None:
    """No public signup until people can read what they agree to. See Settings.signup_open."""
    if not settings.signup_open:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"detail": "Signup is not open yet.", "code": "SIGNUP_CLOSED"},
        )


@router.get("/signup-status")
async def signup_status():
    """Whether signup is possible, and the documents to agree to. Without documents (only
    possible in development) there is nothing to agree to."""
    documents = settings.legal_documents or {"terms_url": None, "privacy_url": None}
    return {"open": settings.signup_open, **documents}


@router.post("/send-otp")
async def send_otp(
    req: SendOTPRequest,
    request: Request,
    token: Optional[str] = Depends(session_token),
    db: AsyncSession = Depends(get_db),
):
    """
    Send a 6-digit code to the phone via WhatsApp. The code is never part of a response.
    Signed-in users need it to change their number, also while signup is closed.
    """
    if not settings.signup_open:
        try:
            await get_current_user(token, db)
        except HTTPException:
            require_signup_open()
    phone = require_phone(req.phone)
    await enforce(
        ("otp-send-ip", client_ip(request), 20, HOUR),
        ("otp-send-phone", phone, 5, HOUR),
    )
    if not await phone_verification.send_code(db, phone):
        # The exact reason (credentials, template, recipient) is in the server log.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "detail": "We could not send a WhatsApp code to this number. Please check it and try again later.",
                "code": "OTP_DELIVERY_FAILED",
            },
        )
    # Accepted by Twilio, which does not prove delivery, so nothing more is claimed.
    return {
        "status": "accepted",
        "message": "Code requested. It should arrive on WhatsApp within a minute.",
    }


@router.post("/verify-otp")
async def verify_otp(req: VerifyOTPRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """
    Check a code. On success returns a single-use token that signup requires.
    """
    phone = require_phone(req.phone)
    await enforce(
        ("otp-verify-ip", client_ip(request), 60, 15 * MINUTE),
        ("otp-verify-phone", phone, 15, 15 * MINUTE),
    )
    token = await phone_verification.check_code(db, phone, req.otp.strip())
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired code. Please check it or request a new one.",
        )
    return {
        "verified": True,
        "message": "Phone number verified successfully!",
        "phone_verification_token": token,
    }


@router.post(
    "/signup",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_signup_open)],
)
async def signup(
    req: UserSignupRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    """
    Register a new user and create their primary business in PostgreSQL.
    Requires the proof returned by /auth/verify-otp for this exact phone number.
    """
    await enforce(("signup-ip", client_ip(request), 20, HOUR))
    if settings.legal_documents and not req.accepted_documents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "detail": "Please agree to the Terms of Service and Privacy Policy.",
                "code": "DOCUMENTS_NOT_ACCEPTED",
            },
        )
    phone = await phone_verification.require_verified(db, req.phone, req.phone_verification_token)
    return await create_account(db, req, phone, response)


@router.post(
    "/dev-signup",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_dev_otp_bypass)],
    include_in_schema=False,
)
async def dev_signup(
    req: UserSignupBase, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    """TEMPORARY: signup without a WhatsApp code. 404 except as dev_otp_bypass allows."""
    await enforce(("signup-ip", client_ip(request), 20, HOUR))
    return await create_account(db, req, require_phone(req.phone), response)


async def create_account(db: AsyncSession, req: UserSignupBase, phone: str, response: Response) -> SessionResponse:
    """Create the user and their business, and sign them in. The caller decides whether `phone` is acceptable."""
    normalized_email = str(req.email).lower().strip()
    existing_stmt = select(User).where(User.email == normalized_email)
    existing_res = await db.execute(existing_stmt)
    if existing_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    trial_ends_at = await claim_trial(db, normalized_email, phone, datetime.now(timezone.utc))

    # Create User
    new_user = User(
        email=normalized_email,
        hashed_password=get_password_hash(req.password),
        full_name=req.full_name,
        phone=phone,
        country=req.country or "India",
        role=UserRole.USER,
        is_active=True,
        trial_ends_at=trial_ends_at,
    )
    db.add(new_user)
    try:
        await db.flush()  # Populates new_user.id
    except IntegrityError:  # Same email signed up at the same moment
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    # Create Business
    new_business = Business(
        name=req.business_name.strip(),
        category=req.business_category or "Restaurant",
        user_id=new_user.id,
    )
    db.add(new_business)
    await db.flush()

    # Create default primary Location for business
    from app.models.location import Location
    default_location = Location(
        name="Main Outlet",
        address="Primary Business Address",
        city="Central City",
        country=req.country or "India",
        business_id=new_business.id,
    )
    db.add(default_location)

    # Create WhatsApp Settings with verified user phone number
    from app.models.settings import WhatsAppSettings
    wa_settings = WhatsAppSettings(
        business_id=new_business.id,
        phone_number=phone,
        channel="WhatsApp",
        frequency="Instant",
    )
    db.add(wa_settings)
    await db.commit()



    # Reload user with relationships
    stmt = select(User).where(User.id == new_user.id).options(selectinload(User.businesses))
    reloaded_res = await db.execute(stmt)
    user = reloaded_res.scalar_one()

    start_session(response, user)
    return SessionResponse(user=build_user_response(user))


@router.post("/login", response_model=SessionResponse)
async def login(
    req: UserLoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    """
    Sign in with email and password. The session is set as a cookie; see app/core/session.py.
    """
    email, ip = str(req.email).lower().strip(), client_ip(request)
    await enforce(
        ("login-ip", ip, 60, 15 * MINUTE),
        ("login-pair", f"{email}|{ip}", 10, 15 * MINUTE),
        # Guessing spread over many addresses. High, so others cannot easily lock a user out.
        ("login-email", email, 100, HOUR),
    )
    stmt = select(User).where(User.email == email).options(selectinload(User.businesses))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    password_ok = verify_password(req.password, user.hashed_password if user else NO_ACCOUNT_HASH)
    is_admin = user is not None and user.role == UserRole.ADMIN
    if not user or not password_ok:
        wrong = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )
        if is_admin:
            # Nobody is signed in, so the account is the target and not the actor.
            wrong.after_response = audit.after_response(
                audit.Entry(None, "admin.login", "user", user.id, audit.REFUSED)
            )
        raise wrong

    if not user.is_active:
        if is_admin:
            await audit.record(audit.Entry(user.id, "admin.login", "user", user.id, audit.REFUSED))
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    await reset("login-pair", f"{email}|{ip}")
    if is_admin:
        await audit.record(audit.Entry(user.id, "admin.login", "user", user.id))

    start_session(response, user, remember=req.remember_me)
    return SessionResponse(user=build_user_response(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, token: Optional[str] = Depends(session_token), db: AsyncSession = Depends(get_db)
):
    """End this session, here and in the browser. Also works if it has already ended."""
    await revoke(db, token)
    end_session(response)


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
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """
    Email a password reset link. The response is the same whether or not the account exists.
    """
    normalized_email = str(req.email).lower().strip()
    await enforce(
        ("forgot-ip", client_ip(request), 20, HOUR),
        ("forgot-email", normalized_email, 5, HOUR),
    )
    # Checked before the lookup, so it reveals nothing about the account.
    if not is_email_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "detail": "Password reset emails are not available right now. Please try again later.",
                "code": "EMAIL_NOT_CONFIGURED",
            },
        )
    stmt = select(User).where(User.email == normalized_email)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    response = {
        "message": "If an account with that email exists, you will receive password reset instructions shortly.",
    }
    if not user:
        return response

    # Generate token valid for 30 minutes
    reset_token = create_access_token(
        subject=f"reset:{user.id}:{password_fingerprint(user)}",
        expires_delta=timedelta(minutes=30),
    )

    # Only from our own configuration: request headers are controlled by the sender, who
    # could otherwise have a working reset token emailed inside a link to their own site.
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/#/reset-password?token={reset_token}"
    # In the background, so response time does not reveal whether the account exists.
    background_tasks.add_task(
        send_password_reset_email,
        to_email=user.email,
        full_name=user.full_name,
        reset_url=reset_url,
        token=reset_token,
    )

    return response


@router.post("/reset-password")
async def reset_password(req: ResetPasswordRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """
    Verify reset token and update user password in PostgreSQL.
    """
    await enforce(("reset-ip", client_ip(request), 20, 15 * MINUTE))
    invalid = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid or expired password reset token.",
    )
    parts = (decode_access_token(req.token) or "").split(":")
    if len(parts) != 3 or parts[0] != "reset" or not parts[1].isdigit():
        raise invalid

    user_id = int(parts[1])
    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user or not hashes_match(parts[2], password_fingerprint(user)):
        raise invalid

    # Conditional on the old hash, so a link cannot be used twice even in parallel.
    changed = await db.execute(
        update(User)
        .where(User.id == user.id, User.hashed_password == user.hashed_password)
        .values(hashed_password=get_password_hash(req.new_password), session_key=new_session_key())
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if changed.rowcount != 1:
        raise invalid
    if user.role == UserRole.ADMIN:
        await audit.record(audit.Entry(None, "admin.password_reset", "user", user_id))
    await reset("login-pair", f"{user.email}|{client_ip(request)}")

    return {"message": "Password has been successfully reset. You can now log in with your new password."}


@router.put("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    response: Response,
    token: Optional[str] = Depends(session_token),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Change user password after verifying their current password. Ends all other sessions;
    a new cookie keeps this one signed in.
    """
    await enforce(("change-password", str(current_user.id), 10, 15 * MINUTE))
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
    current_user.session_key = new_session_key()
    if current_user.role == UserRole.ADMIN:
        db.add(audit.Entry(current_user.id, "admin.password_change", "user", current_user.id).row())
    await db.commit()

    start_session(response, current_user, remember=is_remembered(token))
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
        new_phone = None
        if req.phone.strip():
            new_phone = await phone_verification.require_verified(
                db, req.phone, req.phone_verification_token, current_user.phone
            )
        current_user.phone = new_phone
        # Sync with business WhatsAppSettings
        if current_user.businesses and new_phone:
            biz_id = current_user.businesses[0].id
            from app.models.settings import WhatsAppSettings
            wa_stmt = select(WhatsAppSettings).where(WhatsAppSettings.business_id == biz_id)
            wa_res = await db.execute(wa_stmt)
            wa_settings = wa_res.scalar_one_or_none()
            if wa_settings:
                wa_settings.phone_number = new_phone
            else:
                db.add(WhatsAppSettings(business_id=biz_id, phone_number=new_phone))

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
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Soft-deactivate account, end its sessions and give up access to its Google account.
    """
    current_user.is_active = False
    current_user.session_key = new_session_key()
    if current_user.role == UserRole.ADMIN:
        db.add(audit.Entry(current_user.id, "admin.deactivate_own_account", "user", current_user.id).row())
    await db.commit()
    end_session(response)
    for business in current_user.businesses:
        await google_connection.disconnect(db, business.id)
    return {"message": "Your account has been deactivated successfully."}
