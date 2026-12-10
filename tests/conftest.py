import socket
from collections.abc import AsyncIterator
from pathlib import Path
from typing import NoReturn

import pytest

from destinies.db.connection import Database
from destinies.db.migrations import apply_migrations
from destinies.db.repository import Repository


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must never touch the real network; respx/fakes handle outbound calls."""

    def _blocked(*args: object, **kwargs: object) -> NoReturn:
        raise RuntimeError("network access is disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked)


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
