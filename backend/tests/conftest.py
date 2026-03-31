import os
import asyncio

os.environ["TESTING"] = "true"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./tests/test.sqlite3"

import pytest
from sqlalchemy import delete

from app.db.base import Base
from app.db.session import engine


@pytest.fixture(autouse=True)
def reset_db():
    async def _prepare() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                await conn.execute(delete(table))

    asyncio.run(_prepare())
    yield
