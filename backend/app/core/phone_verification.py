"""One-time codes proving control of a phone number before signup.

Flow: send_code -> check_code (returns a random proof token) -> consume_proof during
signup. The code itself never leaves this module except inside the WhatsApp message.
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hashes_match, keyed_hash
from app.core.whatsapp import normalize_phone_number, send_whatsapp_alert
from app.models.auth_security import PhoneVerification

CODE_TTL = timedelta(minutes=10)
PROOF_TTL = timedelta(minutes=30)
MAX_ATTEMPTS = 5


async def send_code(db: AsyncSession, phone: str) -> bool:
    """Send a fresh code, replacing any earlier one. False if Twilio refused it.

    True only means Twilio accepted the message: WhatsApp may still fail to deliver it.
    """
    now = datetime.now(timezone.utc)
    code = f"{secrets.randbelow(1_000_000):06d}"
    values = {
        "code_hash": keyed_hash("otp", f"{phone}:{code}"),
        "attempts": 0,
        "expires_at": now + CODE_TTL,
        "proof_hash": None,
        "updated_at": now,
    }
    await db.execute(delete(PhoneVerification).where(PhoneVerification.expires_at < now))
    await db.execute(
        insert(PhoneVerification)
        .values(phone=phone, created_at=now, **values)
        .on_conflict_do_update(index_elements=[PhoneVerification.phone], set_=values)
    )
    await db.commit()

    result = await send_whatsapp_alert(
        phone,
        f"Your TickReply verification code is {code}. It is valid for 10 minutes. Do not share it.",
        content_variables={"1": code},
        # Never the review-alert template: it has no place for the code.
        content_sid=(settings.TWILIO_OTP_CONTENT_SID or "").strip(),
    )
    if result.get("status") == "sent":
        return True

    await db.execute(
        delete(PhoneVerification).where(
            PhoneVerification.phone == phone, PhoneVerification.code_hash == values["code_hash"]
        )
    )
    await db.commit()
    return False


async def check_code(db: AsyncSession, phone: str, code: str) -> Optional[str]:
    """Return a proof token if the code is right, else None. Every call uses an attempt."""
    now = datetime.now(timezone.utc)
    # Atomic, so parallel guesses cannot exceed MAX_ATTEMPTS.
    stored = (
        await db.execute(
            update(PhoneVerification)
            .where(
                PhoneVerification.phone == phone,
                PhoneVerification.code_hash.is_not(None),
                PhoneVerification.attempts < MAX_ATTEMPTS,
                PhoneVerification.expires_at > now,
            )
            .values(attempts=PhoneVerification.attempts + 1)
            .returning(PhoneVerification.code_hash)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await db.commit()

    if not stored or not hashes_match(stored, keyed_hash("otp", f"{phone}:{code}")):
        return None

    proof = secrets.token_urlsafe(32)
    claimed = await db.execute(
        update(PhoneVerification)
        .where(PhoneVerification.phone == phone, PhoneVerification.code_hash == stored)
        .values(code_hash=None, proof_hash=keyed_hash("otp-proof", proof), expires_at=now + PROOF_TTL)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return proof if claimed.rowcount == 1 else None


async def consume_proof(db: AsyncSession, phone: str, proof: str) -> bool:
    """Use up the proof inside the caller's transaction (a rollback restores it)."""
    result = await db.execute(
        delete(PhoneVerification)
        .where(
            PhoneVerification.phone == phone,
            PhoneVerification.proof_hash == keyed_hash("otp-proof", proof),
            PhoneVerification.expires_at > datetime.now(timezone.utc),
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def require_phone(raw: str) -> str:
    """E.164 form, so one number always has one OTP and one rate limit."""
    phone = normalize_phone_number(raw)
    if not phone:
        raise HTTPException(status_code=400, detail="Please enter a valid phone number with its country code.")
    return phone


async def require_verified(db: AsyncSession, raw: str, proof: Optional[str], *trusted: Optional[str]) -> str:
    """Return the normalized phone if it is already trusted or a valid proof is given."""
    phone = require_phone(raw)
    if phone in {normalize_phone_number(number) for number in trusted}:
        return phone
    # Part of the caller's transaction: if the request fails later, the proof stays usable.
    if not await consume_proof(db, phone, proof or ""):
        raise HTTPException(
            status_code=400,
            detail={"detail": "Please verify this phone number first.", "code": "PHONE_NOT_VERIFIED"},
        )
    return phone
