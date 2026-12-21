"""Row ids in requests. PostgreSQL integers end at 2^31-1; a larger one is a 422, not a crash."""
from typing import Annotated

from pydantic import Field

RowId = Annotated[int, Field(ge=1, le=2_147_483_647)]
