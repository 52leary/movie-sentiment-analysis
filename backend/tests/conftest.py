import os
import asyncio
from pathlib import Path

os.environ["TESTING"] = "true"
if os.name != "nt" and Path("/app").exists():
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:////tmp/movie_demo_test.sqlite3"
else:
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./tests/test.sqlite3"

import pytest
from sqlalchemy import delete

from app.db.base import Base
from app.db.schema_sync import ensure_nlp_columns
from app.db.session import engine

COOKIE_PATH = Path(__file__).resolve().parents[1] / "runtime" / "crawler_cookie.json"


@pytest.fixture(autouse=True)
def reset_db():
    async def _prepare() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await ensure_nlp_columns(engine)
        async with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                await conn.execute(delete(table))
        if COOKIE_PATH.exists():
            COOKIE_PATH.unlink()

    asyncio.run(_prepare())
    yield
