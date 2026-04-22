import asyncio
import json
import logging
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.review import Review
from app.models.task import Task
from app.services.sentiment_weighting import compute_review_base_score
from app.workers.nlp.analyzers.base import (
    BaseSentimentAnalyzer,
    RawSentimentAnalyzer,
    RawSentimentResult,
)
from app.workers.nlp.analyzers.snownlp_analyzer import SnowNLPSentimentAnalyzer
from app.workers.nlp.analyzers.transformer_analyzer import TransformerSentimentAnalyzer
from app.workers.nlp.calibration import calibrate_sentiment
from app.workers.nlp.celery_app import celery_app
from app.workers.nlp.keywords import KeywordExtractor
from app.workers.nlp.paths import resolve_runtime_path
from app.workers.nlp.text_normalizer import normalize_review_text

logger = logging.getLogger(__name__)
_keyword_extractor: KeywordExtractor | None = None
_primary_analyzer: RawSentimentAnalyzer | None = None
_primary_analyzer_lock = threading.Lock()
_primary_analyzer_prewarm_thread: threading.Thread | None = None
_primary_analyzer_last_attempt_monotonic: float = 0.0
_primary_analyzer_status: dict[str, object] = {
    "requested_backend": settings.nlp_analyzer_backend,
    "active_backend": "",
    "model_version": "",
    "healthy": False,
    "detail": "not_initialized",
}


def build_sentiment_analyzer() -> BaseSentimentAnalyzer:
    resources_dir = Path(__file__).resolve().parent / "resources"
    return SnowNLPSentimentAnalyzer(
        model_path=settings.nlp_model_path,
        dictionary_path=str(resources_dir / "movie_dict.txt"),
        top_k=settings.nlp_keyword_top_n,
        positive_threshold=settings.nlp_positive_threshold,
        neutral_threshold=settings.nlp_neutral_threshold,
    )


def _ensure_transformer_cache_dir() -> Path:
    cache_dir = resolve_runtime_path(settings.nlp_transformer_cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _should_retry_transformer_locked() -> bool:
    if settings.nlp_analyzer_backend != "transformer":
        return False
    if _primary_analyzer is None:
        return False
    if str(_primary_analyzer_status.get("active_backend") or "").lower() != "snownlp":
        return False

    elapsed = time.monotonic() - _primary_analyzer_last_attempt_monotonic
    return elapsed >= max(1.0, float(settings.nlp_transformer_retry_cooldown_seconds))


class _SnowNlpRawAdapter:
    model_version = "fallback:snownlp"

    def __init__(self, analyzer: BaseSentimentAnalyzer) -> None:
        self.analyzer = analyzer

    def analyze(self, text: str) -> RawSentimentResult:
        result = self.analyzer.analyze(text)
        positive = float(result.score)
        negative = max(0.0, 1.0 - positive)
        total = positive + negative
        mapped = {
            "POSITIVE": positive / total if total else 0.0,
            "NEGATIVE": negative / total if total else 0.0,
        }
        raw_polarity = max(mapped.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(mapped[raw_polarity], 4),
            raw_probs={label: round(score, 4) for label, score in mapped.items()},
        )


def build_primary_analyzer() -> RawSentimentAnalyzer:
    global _primary_analyzer, _primary_analyzer_last_attempt_monotonic, _primary_analyzer_status
    with _primary_analyzer_lock:
        if _primary_analyzer is not None:
            if not _should_retry_transformer_locked():
                return _primary_analyzer
            logger.info("retrying transformer analyzer initialization after fallback cooldown")
            _primary_analyzer = None

        _primary_analyzer_status = {
            "requested_backend": settings.nlp_analyzer_backend,
            "active_backend": "",
            "model_version": "",
            "healthy": False,
            "detail": "warming_up",
        }
        _primary_analyzer_last_attempt_monotonic = time.monotonic()

        if settings.nlp_analyzer_backend == "transformer":
            try:
                cache_dir = _ensure_transformer_cache_dir()
                analyzer = TransformerSentimentAnalyzer(
                    model_name=settings.nlp_transformer_model_name,
                    device=settings.nlp_transformer_device,
                    batch_size=settings.nlp_transformer_batch_size,
                    label_map=settings.nlp_transformer_label_map,
                    local_files_only=settings.nlp_transformer_local_files_only,
                    cache_dir=str(cache_dir),
                    init_timeout_seconds=settings.nlp_transformer_init_timeout_seconds,
                    inference_timeout_seconds=settings.nlp_transformer_inference_timeout_seconds,
                )
                analyzer.model_version = settings.nlp_transformer_model_version
                _primary_analyzer = analyzer
                _primary_analyzer_status = {
                    "requested_backend": settings.nlp_analyzer_backend,
                    "active_backend": "transformer",
                    "model_version": analyzer.model_version,
                    "healthy": True,
                    "detail": "ready",
                }
                return analyzer
            except Exception as exc:  # pragma: no cover - fallback guard
                logger.warning("failed to init transformer analyzer, fallback to snownlp: %s", exc)
                _primary_analyzer_status = {
                    "requested_backend": settings.nlp_analyzer_backend,
                    "active_backend": "snownlp",
                    "model_version": "fallback:snownlp",
                    "healthy": True,
                    "detail": f"transformer unavailable: {exc}",
                }
        _primary_analyzer = _SnowNlpRawAdapter(build_sentiment_analyzer())
        fallback_detail = _primary_analyzer_status.get("detail") or "ready"
        _primary_analyzer_status = {
            "requested_backend": settings.nlp_analyzer_backend,
            "active_backend": "snownlp",
            "model_version": _primary_analyzer.model_version,
            "healthy": True,
            "detail": fallback_detail,
        }
        return _primary_analyzer


def get_primary_analyzer_status() -> dict[str, object]:
    with _primary_analyzer_lock:
        return dict(_primary_analyzer_status)


def prewarm_primary_analyzer_async() -> None:
    global _primary_analyzer_prewarm_thread, _primary_analyzer_status
    with _primary_analyzer_lock:
        if _primary_analyzer is not None:
            return
        if _primary_analyzer_prewarm_thread and _primary_analyzer_prewarm_thread.is_alive():
            return
        _primary_analyzer_status = {
            "requested_backend": settings.nlp_analyzer_backend,
            "active_backend": "",
            "model_version": "",
            "healthy": False,
            "detail": "warming_up",
        }

    def _runner() -> None:
        global _primary_analyzer_prewarm_thread
        try:
            build_primary_analyzer()
        except Exception:  # pragma: no cover - guarded in builder
            logger.exception("failed to prewarm primary nlp analyzer")
        finally:
            _primary_analyzer_prewarm_thread = None

    _primary_analyzer_prewarm_thread = threading.Thread(
        target=_runner,
        name="nlp-prewarm",
        daemon=True,
    )
    _primary_analyzer_prewarm_thread.start()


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

        claimed = await session.execute(
            update(Task)
            .where(Task.task_uuid == task_uuid, Task.status == "PENDING")
            .values(
                status="STARTED",
                message="processing",
                started_at=_utcnow(),
                finished_at=None,
                processed_reviews=0,
                failed_reviews=0,
            )
        )
        await session.commit()

        if int(claimed.rowcount or 0) == 0:
            await session.refresh(task)
            if task.status != "PENDING":
                return

        task.message = "loading analyzer"
        await session.commit()

        await session.refresh(task)
        if task.status == "CANCELLED":
            task.message = "cancelled by user"
            task.finished_at = task.finished_at or _utcnow()
            await session.commit()
            return

        analyzer = build_primary_analyzer()
        assistant_analyzer = build_sentiment_analyzer()
        task.message = "processing"
        await session.commit()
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
                    await session.refresh(task)
                    if task.status == "CANCELLED":
                        task.message = "cancelled by user"
                        task.finished_at = task.finished_at or _utcnow()
                        await session.commit()
                        return

                    review.nlp_status = "PROCESSING"
                    review.nlp_error_message = None
                    await session.commit()

                    try:
                        normalized_text = normalize_review_text(review.content)
                        raw_result = analyzer.analyze(normalized_text)
                        assistant_result = assistant_analyzer.analyze(normalized_text)
                        calibration = calibrate_sentiment(
                            text=normalized_text,
                            rating_stars=review.rating_stars,
                            raw_label=raw_result.raw_polarity,
                            raw_probs=raw_result.raw_probs,
                            low_confidence_threshold=settings.nlp_low_confidence_threshold,
                        )
                        primary_score = (
                            calibration.final_score
                            if not str(getattr(analyzer, "model_version", "")).startswith("fallback:snownlp")
                            else None
                        )
                        review_score = compute_review_base_score(
                            transformer_score=primary_score,
                            snownlp_score=assistant_result.score,
                            rating_stars=review.rating_stars,
                            transformer_confidence=calibration.confidence,
                        )
                        keywords = extract_keywords(normalized_text)

                        review.nlp_status = "DONE"
                        review.nlp_score = review_score if review_score is not None else calibration.final_score
                        review.nlp_polarity = (
                            "POSITIVE" if float(review.nlp_score or 0.5) >= 0.5 else "NEGATIVE"
                        )
                        review.nlp_confidence = calibration.confidence
                        review.nlp_model_version = getattr(
                            analyzer,
                            "model_version",
                            f"fallback:{settings.nlp_analyzer_backend}",
                        )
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
                        if settings.nlp_analyzer_backend == "transformer":
                            logger.warning(
                                "transformer analyze failed for review %s, fallback to snownlp: %s",
                                review.id,
                                exc,
                            )
                            fallback_analyzer = _SnowNlpRawAdapter(build_sentiment_analyzer())
                            try:
                                normalized_text = normalize_review_text(review.content)
                                raw_result = fallback_analyzer.analyze(normalized_text)
                                assistant_result = assistant_analyzer.analyze(normalized_text)
                                calibration = calibrate_sentiment(
                                    text=normalized_text,
                                    rating_stars=review.rating_stars,
                                    raw_label=raw_result.raw_polarity,
                                    raw_probs=raw_result.raw_probs,
                                    low_confidence_threshold=settings.nlp_low_confidence_threshold,
                                )
                                review_score = compute_review_base_score(
                                    transformer_score=None,
                                    snownlp_score=assistant_result.score,
                                    rating_stars=review.rating_stars,
                                    transformer_confidence=None,
                                )
                                keywords = extract_keywords(normalized_text)
                                review.nlp_status = "DONE"
                                review.nlp_score = (
                                    review_score if review_score is not None else calibration.final_score
                                )
                                review.nlp_polarity = (
                                    "POSITIVE" if float(review.nlp_score or 0.5) >= 0.5 else "NEGATIVE"
                                )
                                review.nlp_confidence = calibration.confidence
                                review.nlp_model_version = fallback_analyzer.model_version
                                review.nlp_rule_hits = json.dumps(calibration.rule_hits, ensure_ascii=False)
                                review.nlp_keywords = json.dumps(keywords, ensure_ascii=False)
                                review.nlp_error_message = None
                                review.nlp_analyzed_at = _utcnow()
                                processed_reviews += 1
                            except Exception as fallback_exc:  # pragma: no cover - asserted via row status
                                review.nlp_status = "FAILED"
                                review.nlp_error_message = str(fallback_exc)
                                failed_reviews += 1
                        else:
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
            await session.refresh(task)
            if task.status == "CANCELLED":
                task.message = "cancelled by user"
                task.finished_at = task.finished_at or _utcnow()
                await session.commit()
                return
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


def launch_local_movie_reviews_task(
    task_uuid: str,
    movie_id: int,
    batch_size: int,
    reprocess_failed: bool = False,
    delay_seconds: float = 0.0,
) -> threading.Thread:
    def _runner() -> None:
        if delay_seconds > 0:
            time.sleep(delay_seconds)
        try:
            process_movie_reviews_task(task_uuid, movie_id, batch_size, reprocess_failed)
        except Exception:  # pragma: no cover - background safety guard
            logger.exception("local nlp fallback runner failed for task %s", task_uuid)

    thread = threading.Thread(
        target=_runner,
        name=f"nlp-local-{task_uuid[:8]}",
        daemon=True,
    )
    thread.start()
    return thread
