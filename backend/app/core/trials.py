"""One trial per person. The end of the first trial is remembered for the phone number and the
email address, so another account with either of them gets that same end and no new trial."""
import hashlib
from datetime import datetime, timedelta
from typing import List

from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth_security import TrialClaim

TRIAL_DAYS = 14


def _identifiers(email: str, phone: str) -> List[str]:
    """Hashes, so that the table does not list contact data. They can be guessed for a phone
    number and stay personal data. The migration that adds the table calculates the same ones."""
    name, _, domain = email.strip().lower().rpartition("@")
    name = name.split("+")[0]  # asha+2@ is the mailbox of asha@
    if domain in ("gmail.com", "googlemail.com"):
        name, domain = name.replace(".", ""), "gmail.com"
    values = (f"trial:email:{name}@{domain}", f"trial:phone:{phone}")
    # Always in the same order, so that two signups cannot wait for each other.
    return sorted(hashlib.sha256(value.encode()).hexdigest() for value in values)


async def claim_trial(db: AsyncSession, email: str, phone: str, now: datetime) -> datetime:
    """When the trial of this new account ends. That can be in the past."""
    ends_at = now + timedelta(days=TRIAL_DAYS)
    identifiers = _identifiers(email, phone)
    for identifier in identifiers:
        stmt = insert(TrialClaim).values(identifier=identifier, trial_ends_at=ends_at)
        ends_at = (await db.execute(
            stmt.on_conflict_do_update(
                index_elements=[TrialClaim.identifier],
                set_={"trial_ends_at": func.least(TrialClaim.trial_ends_at, stmt.excluded.trial_ends_at)},
            ).returning(TrialClaim.trial_ends_at)
        )).scalar_one()
    await db.execute(
        update(TrialClaim).where(TrialClaim.identifier.in_(identifiers)).values(trial_ends_at=ends_at)
        .execution_options(synchronize_session=False)
    )
    return ends_at
