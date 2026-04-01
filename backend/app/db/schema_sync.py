from collections.abc import Iterable

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine


REVIEW_COLUMN_SQL: tuple[tuple[str, str], ...] = (
    ("nlp_status", "ALTER TABLE reviews ADD COLUMN nlp_status VARCHAR(32) NULL"),
    ("nlp_keywords", "ALTER TABLE reviews ADD COLUMN nlp_keywords TEXT NULL"),
    ("nlp_error_message", "ALTER TABLE reviews ADD COLUMN nlp_error_message TEXT NULL"),
    ("nlp_analyzed_at", "ALTER TABLE reviews ADD COLUMN nlp_analyzed_at DATETIME NULL"),
    ("nlp_confidence", "ALTER TABLE reviews ADD COLUMN nlp_confidence FLOAT NULL"),
    ("nlp_model_version", "ALTER TABLE reviews ADD COLUMN nlp_model_version VARCHAR(255) NULL"),
    ("nlp_rule_hits", "ALTER TABLE reviews ADD COLUMN nlp_rule_hits TEXT NULL"),
)

TASK_COLUMN_SQL: tuple[tuple[str, str], ...] = (
    ("queued_reviews", "ALTER TABLE tasks ADD COLUMN queued_reviews INTEGER NULL"),
    ("processed_reviews", "ALTER TABLE tasks ADD COLUMN processed_reviews INTEGER NULL"),
    ("failed_reviews", "ALTER TABLE tasks ADD COLUMN failed_reviews INTEGER NULL"),
    ("started_at", "ALTER TABLE tasks ADD COLUMN started_at DATETIME NULL"),
    ("finished_at", "ALTER TABLE tasks ADD COLUMN finished_at DATETIME NULL"),
)


async def _sync_table_columns(
    engine: AsyncEngine,
    table_name: str,
    statements: Iterable[tuple[str, str]],
) -> None:
    async with engine.begin() as conn:
        column_names = await conn.run_sync(
            lambda sync_conn: {column["name"] for column in inspect(sync_conn).get_columns(table_name)}
        )
        for column_name, statement in statements:
            if column_name not in column_names:
                await conn.execute(text(statement))


async def ensure_nlp_columns(engine: AsyncEngine) -> None:
    await _sync_table_columns(engine, "reviews", REVIEW_COLUMN_SQL)
    await _sync_table_columns(engine, "tasks", TASK_COLUMN_SQL)
