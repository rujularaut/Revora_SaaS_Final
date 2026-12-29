"""Text in requests that is stored in the database."""
from pydantic import AfterValidator


def _storable(value: str) -> str:
    """PostgreSQL stores neither NUL characters nor half of a surrogate pair, such as a cut emoji."""
    if "\x00" in value:
        raise ValueError("must not contain NUL characters")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("must be valid Unicode text") from None
    return value


Storable = AfterValidator(_storable)
