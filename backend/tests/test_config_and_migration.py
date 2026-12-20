"""Startup checks, and Alembic as the only source of the database schema."""
import asyncio
import os
import subprocess
import sys
import uuid

import pytest

from tests.conftest import BACKEND, SERVER, _admin_sql, alembic

BEFORE_CHUNK_1 = "f1c2d3e4a5b6"


def schema_differences(client):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from app.core.database import engine
    from app.models.base import Base

    def compare(connection):
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return [repr(d) for d in compare_metadata(context, Base.metadata)]

    async def run():
        async with engine.connect() as connection:
            return await connection.run_sync(compare)

    return client.portal.call(run)


def test_migrations_alone_build_exactly_the_models(client):
    """The test database is created empty and only ever touched by Alembic."""
    assert schema_differences(client) == []


def test_downgrade_and_upgrade_again(client, make_user, sql):
    make_user()
    alembic("downgrade", BEFORE_CHUNK_1)
    try:
        assert sql("SELECT status FROM locations")[0]["status"] == "Connected"
    finally:
        alembic("upgrade", "head")
    # Before Chunk 1 every location claimed to be connected; the migration corrects that.
    assert sql("SELECT status FROM locations")[0]["status"] == "Not connected"
    assert len(sql("SELECT session_key FROM users")[0]["session_key"]) == 32
    assert schema_differences(client) == []


def run_python(code, **env):
    return subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env={**os.environ, **env}, capture_output=True, text=True
    )


def test_backend_refuses_to_start_on_an_unmigrated_database():
    name = f"tickreply_test_{uuid.uuid4().hex[:10]}"
    asyncio.run(_admin_sql(f'CREATE DATABASE "{name}"'))
    try:
        result = run_python(
            "import asyncio\nfrom app.main import app\n"
            "async def main():\n    async with app.router.lifespan_context(app): pass\n"
            "asyncio.run(main())",
            DATABASE_URL=f"postgresql+asyncpg://{SERVER}/{name}",
        )
    finally:
        asyncio.run(_admin_sql(f'DROP DATABASE "{name}" WITH (FORCE)'))
    assert result.returncode != 0
    assert "alembic upgrade head" in result.stderr


@pytest.mark.parametrize("override,name", [
    ({"GOOGLE_TOKEN_ENCRYPTION_KEY": "leak-me"}, "GOOGLE_TOKEN_ENCRYPTION_KEY"),
    ({"FRONTEND_URL": ""}, "FRONTEND_URL"),
    ({"ENVIRONMENT": "production", "FRONTEND_URL": "http://localhost:5173"}, "FRONTEND_URL"),
    ({"SECRET_KEY": ""}, "SECRET_KEY"),
])
def test_bad_configuration_stops_startup_without_leaking(override, name):
    result = run_python("import app.core.config", **override)
    assert result.returncode != 0
    assert f"{name} " in result.stderr
    assert "leak-me" not in result.stderr
