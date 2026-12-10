from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from destinies.db.connection import Database
from destinies.db.migrations import apply_migrations
from destinies.db.repository import Repository


@pytest.fixture
async def database(tmp_path: Path) -> AsyncIterator[Database]:
    db = await Database.open(tmp_path / "test.db")
    try:
        yield db
    finally:
        await db.close()


@pytest.fixture
async def repository(database: Database) -> Repository:
    await apply_migrations(database)
    return Repository(database)
