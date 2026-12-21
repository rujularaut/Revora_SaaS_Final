"""Move the stored Google tokens to a new encryption key, without anybody having to reconnect.

1. Back up the database. Generate a key (see .env.example) and add it to
   GOOGLE_TOKEN_ENCRYPTION_KEY *behind* the old one: OLD,NEW. Restart every backend process.
   Each of them can now read both. (With a single process, start with step 2.)
2. Put the new key first: NEW,OLD. Restart again. New tokens now use the new key.
3. Inside backend/: `python -m app.rotate_google_key` counts what is left to do and changes
   nothing. `python -m app.rotate_google_key --apply` encrypts the remaining tokens again.
   The backend can keep running, and the command can be repeated at any time.
4. When it reports that every token uses the current key, remove the old key and restart.
   Keep it as long as backups that need it exist.

If a key may be known to others, also reconnect the Google accounts: whoever has the key and
an old copy of the database can still read the tokens in it.

Prints numbers and key ids only.
"""
import argparse
import asyncio
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.token_crypto import TokenDecryptionError, current_key_id, decrypt, encrypt, uses_current_key
from app.models.google import GoogleConnection, GoogleOAuthState

ENCRYPTED = (
    (GoogleConnection, ("refresh_token_encrypted", "access_token_encrypted")),
    (GoogleOAuthState, ("code_verifier_encrypted",)),
)


async def rotate(db: AsyncSession, apply: bool) -> Counter:
    """Counts of "current", "outdated", "rotated" and "unreadable" values. An unreadable value
    is left as it is: its key may still be found."""
    counts: Counter = Counter()
    for model, columns in ENCRYPTED:
        for row_id in list((await db.execute(select(model.id).order_by(model.id))).scalars()):
            # One short transaction per row, locked, so a token that is renewed or replaced
            # at the same moment is not overwritten.
            stmt = select(model).where(model.id == row_id).execution_options(populate_existing=True)
            row = (await db.execute(stmt.with_for_update() if apply else stmt)).scalar_one_or_none()
            for column in columns if row is not None else ():
                value = getattr(row, column)
                try:
                    plain = decrypt(value)
                except TokenDecryptionError:
                    counts["unreadable"] += 1
                    continue
                if uses_current_key(value):
                    counts["current"] += 1
                elif apply:
                    setattr(row, column, encrypt(plain))
                    counts["rotated"] += 1
                else:
                    counts["outdated"] += 1
            await db.commit()
    return counts


async def main(apply: bool) -> int:
    from app.core.database import AsyncSessionLocal, engine
    async with AsyncSessionLocal() as db:
        counts = await rotate(db, apply)
    await engine.dispose()
    print(f"Current key: {current_key_id()}")
    for name in ("current", "rotated", "outdated", "unreadable"):
        print(f"  {name}: {counts[name]}")
    if counts["unreadable"]:
        print("Some values need a key that is not configured. Do not remove any key.")
        return 1
    if counts["outdated"]:
        print("Nothing was changed. Run again with --apply. Do not remove the old key yet.")
        return 1
    print("Every token uses the current key. Older keys are no longer needed by this database.")
    return 0


if __name__ == "__main__":
    # SQL statements are printed in development; they would hide the result.
    import logging

    from app.core.database import engine as _engine
    _engine.echo = False
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description="Encrypt stored Google tokens with the current key")
    parser.add_argument("--apply", action="store_true", help="change the database; without it, only count")
    raise SystemExit(asyncio.run(main(parser.parse_args().apply)))
