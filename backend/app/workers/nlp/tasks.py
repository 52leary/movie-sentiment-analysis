import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.review import Review
from app.models.task import Task
from app.workers.nlp.analyzers.base import BaseSentimentAnalyzer
from app.workers.nlp.analyzers.snownlp_analyzer import SnowNLPSentimentAnalyzer
from app.workers.nlp.celery_app import celery_app

logger = logging.getLogger(__name__)


def build_sentiment_analyzer() -> BaseSentimentAnalyzer:
    resources_dir = Path(__file__).resolve().parent / "resources"
    return SnowNLPSentimentAnalyzer(
        model_path=settings.nlp_model_path,
        dictionary_path=str(resources_dir / "movie_dict.txt"),
        top_k=settings.nlp_keyword_top_n,
        positive_threshold=settings.nlp_positive_threshold,
        neutral_threshold=settings.nlp_neutral_threshold,
    )


def _utcnow() -> datetime:
    return datetime.now(tz=UTC).replace(tzinfo=None)


async def process_movie_reviews(
    task_uuid: str,
    movie_id: int,
    batch_size: int,
    reprocess_failed: bool,
    session_factory=AsyncSessionLocal,
) -> None:
    async with session_factory() as session:
        task = await session.scalar(select(Task).where(Task.task_uuid == task_uuid))
        if task is None:
            return

        task.status = "STARTED"
        task.message = "processing"
        task.started_at = _utcnow()
        task.finished_at = None
        task.processed_reviews = 0
        task.failed_reviews = 0
        await session.commit()

        analyzer = build_sentiment_analyzer()
        eligible_statuses = ["PENDING"]
        if reprocess_failed:
            eligible_statuses.append("FAILED")

        processed_reviews = 0
        failed_reviews = 0

        try:
            while True:
                rows = list(
                    await session.scalars(
                        select(Review)
                        .where(
                            Review.movie_id == movie_id,
                            or_(Review.nlp_status.is_(None), Review.nlp_status.in_(eligible_statuses)),
                        )
                        .order_by(Review.id.asc())
                        .limit(batch_size)
                    )
                )
                if not rows:
                    break

                for review in rows:
                    review.nlp_status = "PROCESSING"
                    review.nlp_error_message = None
                await session.commit()

                for review in rows:
                    try:
                        result = analyzer.analyze(review.content)
                        review.nlp_status = "DONE"
                        review.nlp_score = result.score
                        review.nlp_polarity = result.polarity
                        review.nlp_keywords = json.dumps(result.keywords, ensure_ascii=False)
                        review.nlp_error_message = None
                        review.nlp_analyzed_at = _utcnow()
                        processed_reviews += 1

                        if result.corrections:
                            logger.info(
                                "nlp_bias_corrected review_id=%s raw_score=%.4f matched_terms=%s adjusted_score=%.4f final_polarity=%s",
                                review.id,
                                float(result.raw_score if result.raw_score is not None else result.score),
                                ",".join(result.corrections),
                                result.score,
                                result.polarity,
                            )
                    except Exception as exc:  # pragma: no cover - asserted via row status
                        review.nlp_status = "FAILED"
                        review.nlp_error_message = str(exc)
                        failed_reviews += 1

                task.processed_reviews = processed_reviews
                task.failed_reviews = failed_reviews
                task.message = f"processed={processed_reviews} failed={failed_reviews}"
                await session.commit()

            task.status = "SUCCESS"
            task.message = "completed"
            task.finished_at = _utcnow()
            await session.commit()
        except Exception as exc:
            task.status = "FAILURE"
            task.message = str(exc)
            task.finished_at = _utcnow()
            await session.commit()
            raise


@celery_app.task(name="app.workers.nlp.tasks.process_movie_reviews_task", queue="nlp")
def process_movie_reviews_task(
    task_uuid: str,
    movie_id: int,
    batch_size: int,
    reprocess_failed: bool = False,
) -> None:
    async def _runner() -> None:
        task_engine = create_async_engine(settings.database_url, echo=False, future=True)
        session_factory = async_sessionmaker(task_engine, expire_on_commit=False)
        try:
            await process_movie_reviews(
                task_uuid,
                movie_id,
                batch_size,
                reprocess_failed,
                session_factory=session_factory,
            )
        finally:
            await task_engine.dispose()

    asyncio.run(_runner())
