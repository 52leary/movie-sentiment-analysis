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
from app.workers.nlp.analyzers.base import BaseSentimentAnalyzer, RawSentimentResult
from app.workers.nlp.analyzers.snownlp_analyzer import SnowNLPSentimentAnalyzer
from app.workers.nlp.analyzers.transformer_analyzer import TransformerSentimentAnalyzer
from app.workers.nlp.calibration import calibrate_sentiment
from app.workers.nlp.celery_app import celery_app
from app.workers.nlp.keywords import KeywordExtractor
from app.workers.nlp.text_normalizer import normalize_review_text

logger = logging.getLogger(__name__)
_keyword_extractor: KeywordExtractor | None = None


def build_sentiment_analyzer() -> BaseSentimentAnalyzer:
    resources_dir = Path(__file__).resolve().parent / "resources"
    return SnowNLPSentimentAnalyzer(
        model_path=settings.nlp_model_path,
        dictionary_path=str(resources_dir / "movie_dict.txt"),
        top_k=settings.nlp_keyword_top_n,
        positive_threshold=settings.nlp_positive_threshold,
        neutral_threshold=settings.nlp_neutral_threshold,
    )


class _SnowNlpRawAdapter:
    def __init__(self, analyzer: BaseSentimentAnalyzer) -> None:
        self.analyzer = analyzer

    def analyze(self, text: str) -> RawSentimentResult:
        result = self.analyzer.analyze(text)
        positive = float(result.score)
        negative = max(0.0, 1.0 - positive)
        neutral = max(0.0, 1.0 - abs(positive - 0.5) * 2)
        total = positive + neutral + negative
        mapped = {
            "POSITIVE": positive / total if total else 0.0,
            "NEUTRAL": neutral / total if total else 1.0,
            "NEGATIVE": negative / total if total else 0.0,
        }
        raw_polarity = max(mapped.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(mapped[raw_polarity], 4),
            raw_probs={label: round(score, 4) for label, score in mapped.items()},
        )


def build_primary_analyzer():
    if settings.nlp_analyzer_backend == "transformer":
        try:
            return TransformerSentimentAnalyzer(
                model_name=settings.nlp_transformer_model_name,
                device=settings.nlp_transformer_device,
                batch_size=settings.nlp_transformer_batch_size,
            )
        except Exception as exc:  # pragma: no cover - fallback guard
            logger.warning("failed to init transformer analyzer, fallback to snownlp: %s", exc)
    return _SnowNlpRawAdapter(build_sentiment_analyzer())


def extract_keywords(text: str) -> list[str]:
    global _keyword_extractor
    if _keyword_extractor is None:
        resources_dir = Path(__file__).resolve().parent / "resources"
        _keyword_extractor = KeywordExtractor(
            dictionary_path=str(resources_dir / "movie_dict.txt"),
            top_k=settings.nlp_keyword_top_n,
        )
    return _keyword_extractor.extract(text)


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

        analyzer = build_primary_analyzer()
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
                        normalized_text = normalize_review_text(review.content)
                        raw_result = analyzer.analyze(normalized_text)
                        calibration = calibrate_sentiment(
                            text=normalized_text,
                            rating_stars=review.rating_stars,
                            raw_label=raw_result.raw_polarity,
                            raw_probs=raw_result.raw_probs,
                            low_confidence_threshold=settings.nlp_low_confidence_threshold,
                        )
                        keywords = extract_keywords(normalized_text)

                        review.nlp_status = "DONE"
                        review.nlp_score = calibration.final_score
                        review.nlp_polarity = calibration.final_label
                        review.nlp_confidence = calibration.confidence
                        review.nlp_model_version = f"hybrid:{settings.nlp_analyzer_backend}"
                        review.nlp_rule_hits = json.dumps(calibration.rule_hits, ensure_ascii=False)
                        review.nlp_keywords = json.dumps(keywords, ensure_ascii=False)
                        review.nlp_error_message = None
                        review.nlp_analyzed_at = _utcnow()
                        processed_reviews += 1

                        if calibration.rule_hits:
                            logger.info(
                                "nlp_hybrid_calibrated review_id=%s raw_polarity=%s raw_confidence=%.4f rule_hits=%s final_score=%.4f final_polarity=%s",
                                review.id,
                                raw_result.raw_polarity,
                                raw_result.raw_confidence,
                                ",".join(calibration.rule_hits),
                                calibration.final_score,
                                calibration.final_label,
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
