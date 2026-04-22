from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id"), index=True)
    author: Mapped[str] = mapped_column(String(128))
    content: Mapped[str] = mapped_column(Text)
    rating_stars: Mapped[int | None] = mapped_column(Integer, nullable=True)
    useful_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    crawler_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    comment_bucket: Mapped[str | None] = mapped_column(String(8), nullable=True)
    publish_time: Mapped[date | None] = mapped_column(Date, nullable=True)
    publish_datetime: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    publish_time_raw: Mapped[str | None] = mapped_column(String(255), nullable=True)
    nlp_status: Mapped[str | None] = mapped_column(String(32), nullable=True, default="PENDING")
    nlp_polarity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    nlp_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    nlp_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    nlp_model_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    nlp_rule_hits: Mapped[str | None] = mapped_column(Text, nullable=True)
    nlp_keywords: Mapped[str | None] = mapped_column(Text, nullable=True)
    nlp_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    nlp_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
