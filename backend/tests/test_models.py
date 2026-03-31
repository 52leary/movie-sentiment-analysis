from app.db.base import Base
from app.models import Movie, Review, Task  # noqa: F401


def test_phase_one_tables_registered():
    assert {"movies", "reviews", "tasks"}.issubset(set(Base.metadata.tables.keys()))


def test_tasks_table_has_external_task_uuid():
    task_table = Base.metadata.tables["tasks"]
    assert "task_uuid" in task_table.c
