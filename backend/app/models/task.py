from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    movie_id: Mapped[int | None] = mapped_column(ForeignKey("movies.id"), nullable=True)
    task_type: Mapped[str] = mapped_column(String(32))
    task_channel: Mapped[str] = mapped_column(String(32), default="auth_cookie")
    status: Mapped[str] = mapped_column(String(32), default="pending")
    strategy: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    fetch_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    queued_reviews: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processed_reviews: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inserted_reviews: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failed_reviews: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failed_pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bucket_progress_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    resumed: Mapped[bool] = mapped_column(Boolean, default=False)
    recovery_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
