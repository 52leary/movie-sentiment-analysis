import asyncio
import json
import logging
from pathlib import Path

from app.db.session import AsyncSessionLocal
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.workers.nlp.analyzers.base import RawSentimentResult
from app.workers.nlp.calibration import CalibrationResult
from app.workers.nlp.tasks import (
    _SnowNlpRawAdapter,
    build_primary_analyzer,
    process_movie_reviews,
    process_movie_reviews_task,
)


def test_process_movie_reviews_persists_explicit_model_versions(monkeypatch, caplog):
    async def _seed() -> tuple[str, int, int, int]:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="3000001",
                title="恐怖电影",
                poster_url=None,
                rating=8.1,
                review_count=3,
                spider_status="idle",
            )
            other_movie = Movie(
                douban_id="3000002",
                title="其他电影",
                poster_url=None,
                rating=7.1,
                review_count=1,
                spider_status="idle",
            )
            session.add_all([movie, other_movie])
            await session.flush()

            pending_review = Review(
                movie_id=movie.id,
                author="A",
                content="恐怖又血腥，氛围太到位了",
                rating_stars=5,
                nlp_status="PENDING",
            )
            failed_review = Review(
                movie_id=movie.id,
                author="B",
                content="这条会异常",
                rating_stars=2,
                nlp_status="PENDING",
            )
            untouched_review = Review(
                movie_id=other_movie.id,
                author="C",
                content="别的电影评论",
                rating_stars=4,
                nlp_status="PENDING",
            )
            session.add_all([pending_review, failed_review, untouched_review])
            await session.flush()

            task = Task(
                task_uuid="job-nlp-1",
                movie_id=movie.id,
                task_type="NLP_ANALYSIS",
                status="PENDING",
                queued_reviews=2,
                processed_reviews=0,
                failed_reviews=0,
                message="queued",
            )
            session.add(task)
            await session.commit()
            return task.task_uuid, movie.id, pending_review.id, untouched_review.id

    class FakeAnalyzer:
        model_version = "transformer:v3-binary"

        def analyze(self, text: str) -> RawSentimentResult:
            if "异常" in text:
                raise RuntimeError("bad review")
            return RawSentimentResult(
                raw_polarity="NEGATIVE",
                raw_confidence=0.52,
                raw_probs={"POSITIVE": 0.18, "NEGATIVE": 0.82},
            )

    monkeypatch.setattr("app.workers.nlp.tasks.build_primary_analyzer", lambda: FakeAnalyzer())
    monkeypatch.setattr("app.workers.nlp.tasks.extract_keywords", lambda text: ["运镜", "配乐"])
    monkeypatch.setattr(
        "app.workers.nlp.tasks.calibrate_sentiment",
        lambda **kwargs: CalibrationResult(
            final_label="NEGATIVE",
            final_score=0.18,
            confidence=0.91,
            rule_hits=["negation:not_like", "rating:low"],
            adjusted_probs={"POSITIVE": 0.18, "NEGATIVE": 0.82},
        ),
    )

    task_uuid, movie_id, pending_review_id, untouched_review_id = asyncio.run(_seed())

    with caplog.at_level(logging.INFO):
        asyncio.run(
            process_movie_reviews(
                task_uuid=task_uuid,
                movie_id=movie_id,
                batch_size=50,
                reprocess_failed=False,
            )
        )

    async def _load():
        async with AsyncSessionLocal() as session:
            processed = await session.get(Review, pending_review_id)
            fallback_review = await session.scalar(
                select(Review).where(Review.movie_id == movie_id, Review.author == "B")
            )
            untouched = await session.get(Review, untouched_review_id)
            task = await session.scalar(select(Task).where(Task.task_uuid == task_uuid))
            failed_rows = list(
                await session.scalars(
                    select(Review).where(Review.movie_id == movie_id, Review.nlp_status == "FAILED")
                )
            )
            return processed, fallback_review, untouched, task, failed_rows

    from sqlalchemy import select

    processed, fallback_review, untouched, task, failed_rows = asyncio.run(_load())

    assert processed is not None
    assert processed.nlp_status == "DONE"
    assert processed.nlp_polarity in {"POSITIVE", "NEGATIVE"}
    assert 0.0 <= processed.nlp_score <= 1.0
    assert processed.nlp_confidence == 0.91
    assert processed.nlp_model_version == "transformer:v3-binary"
    assert json.loads(processed.nlp_rule_hits) == ["negation:not_like", "rating:low"]
    assert json.loads(processed.nlp_keywords) == ["运镜", "配乐"]
    assert processed.nlp_analyzed_at is not None

    assert fallback_review is not None
    assert fallback_review.nlp_status == "DONE"
    assert fallback_review.nlp_model_version == "fallback:snownlp"
    assert len(failed_rows) == 0
    assert untouched is not None
    assert untouched.nlp_status == "PENDING"

    assert task is not None
    assert task.status == "SUCCESS"
    assert task.processed_reviews == 2
    assert task.failed_reviews == 0
    assert task.started_at is not None
    assert task.finished_at is not None
    assert "nlp_hybrid_calibrated" in caplog.text


def test_process_movie_reviews_can_reprocess_failed_rows(monkeypatch):
    async def _seed() -> tuple[str, int, int]:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="3000003",
                title="补跑电影",
                poster_url=None,
                rating=7.5,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            review = Review(
                movie_id=movie.id,
                author="A",
                content="配乐不错",
                rating_stars=4,
                nlp_status="FAILED",
                nlp_error_message="old error",
            )
            task = Task(
                task_uuid="job-nlp-2",
                movie_id=movie.id,
                task_type="NLP_ANALYSIS",
                status="PENDING",
                queued_reviews=1,
                processed_reviews=0,
                failed_reviews=0,
                message="queued",
            )
            session.add_all([review, task])
            await session.commit()
            await session.refresh(review)
            return task.task_uuid, movie.id, review.id

    class FakeAnalyzer:
        model_version = "fallback:snownlp"

        def analyze(self, text: str) -> RawSentimentResult:
            return RawSentimentResult(
                raw_polarity="POSITIVE",
                raw_confidence=0.88,
                raw_probs={"POSITIVE": 0.88, "NEGATIVE": 0.12},
            )

    monkeypatch.setattr("app.workers.nlp.tasks.build_primary_analyzer", lambda: FakeAnalyzer())
    monkeypatch.setattr("app.workers.nlp.tasks.extract_keywords", lambda text: ["配乐"])
    monkeypatch.setattr(
        "app.workers.nlp.tasks.calibrate_sentiment",
        lambda **kwargs: CalibrationResult(
            final_label="POSITIVE",
            final_score=0.88,
            confidence=0.88,
            rule_hits=["rating:high"],
            adjusted_probs={"POSITIVE": 0.88, "NEGATIVE": 0.12},
        ),
    )
    task_uuid, movie_id, review_id = asyncio.run(_seed())

    asyncio.run(
        process_movie_reviews(
            task_uuid=task_uuid,
            movie_id=movie_id,
            batch_size=20,
            reprocess_failed=True,
        )
    )

    async def _load():
        async with AsyncSessionLocal() as session:
            return await session.get(Review, review_id)

    review = asyncio.run(_load())
    assert review is not None
    assert review.nlp_status == "DONE"
    assert review.nlp_model_version == "fallback:snownlp"
    assert review.nlp_error_message is None


def test_process_movie_reviews_task_uses_task_local_session_factory(monkeypatch):
    events = []

    class FakeEngine:
        async def dispose(self):
            events.append("disposed")

    monkeypatch.setattr(
        "app.workers.nlp.tasks.create_async_engine",
        lambda *args, **kwargs: FakeEngine(),
        raising=False,
    )
    monkeypatch.setattr(
        "app.workers.nlp.tasks.async_sessionmaker",
        lambda engine, expire_on_commit=False: "task-session-factory",
        raising=False,
    )

    async def fake_process(task_uuid, movie_id, batch_size, reprocess_failed, session_factory=None):
        events.append(session_factory)

    monkeypatch.setattr("app.workers.nlp.tasks.process_movie_reviews", fake_process)

    process_movie_reviews_task("job-local-engine", 7, 20, False)

    assert events == ["task-session-factory", "disposed"]


def test_build_primary_analyzer_reuses_cached_instance(monkeypatch):
    created = []

    class FakeTransformerAnalyzer:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr("app.workers.nlp.tasks._primary_analyzer", None)
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_analyzer_backend", "transformer")
    monkeypatch.setattr(
        "app.workers.nlp.tasks.TransformerSentimentAnalyzer",
        FakeTransformerAnalyzer,
    )

    first = build_primary_analyzer()
    second = build_primary_analyzer()

    assert first is second
    assert len(created) == 1


def test_build_primary_analyzer_uses_transformer_version(monkeypatch):
    created = []
    monkeypatch.setattr("app.workers.nlp.tasks._primary_analyzer", None)

    class FakeTransformerAnalyzer:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(
        "app.workers.nlp.tasks.TransformerSentimentAnalyzer",
        FakeTransformerAnalyzer,
    )
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_analyzer_backend", "transformer")
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_transformer_model_name", "fake-model")
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_transformer_device", "cpu")
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_transformer_batch_size", 16)
    monkeypatch.setattr(
        "app.workers.nlp.tasks.settings.nlp_transformer_label_map",
        {"LABEL_0": "NEGATIVE", "LABEL_1": "POSITIVE"},
    )
    monkeypatch.setattr(
        "app.workers.nlp.tasks.settings.nlp_transformer_model_version",
        "transformer:v3-binary",
    )

    analyzer = build_primary_analyzer()

    assert created == [
        {
            "model_name": "fake-model",
            "device": "cpu",
            "batch_size": 16,
            "label_map": {"LABEL_0": "NEGATIVE", "LABEL_1": "POSITIVE"},
            "local_files_only": True,
            "cache_dir": str(Path(__file__).resolve().parents[1] / "runtime" / "nlp" / "huggingface"),
            "init_timeout_seconds": 20.0,
            "inference_timeout_seconds": 8.0,
        }
    ]
    assert getattr(analyzer, "model_version") == "transformer:v3-binary"


def test_build_primary_analyzer_falls_back_to_snownlp(monkeypatch):
    class FakeSnowAnalyzer:
        def analyze(self, text: str):
            raise AssertionError("should not be called in this test")

    monkeypatch.setattr("app.workers.nlp.tasks._primary_analyzer", None)
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_analyzer_backend", "transformer")
    monkeypatch.setattr(
        "app.workers.nlp.tasks.TransformerSentimentAnalyzer",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("missing model")),
    )
    monkeypatch.setattr("app.workers.nlp.tasks.build_sentiment_analyzer", lambda: FakeSnowAnalyzer())

    analyzer = build_primary_analyzer()

    assert isinstance(analyzer, _SnowNlpRawAdapter)
    assert analyzer.model_version == "fallback:snownlp"


def test_build_primary_analyzer_retries_transformer_after_fallback_cooldown(monkeypatch):
    attempts = []
    monotonic_values = iter([1.0, 3.5, 3.5])

    class FakeTransformerAnalyzer:
        def __init__(self, **kwargs):
            attempts.append(kwargs)
            if len(attempts) == 1:
                raise RuntimeError("cache not ready")

    monkeypatch.setattr("app.workers.nlp.tasks._primary_analyzer", None)
    monkeypatch.setattr("app.workers.nlp.tasks._primary_analyzer_last_attempt_monotonic", 0.0)
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_analyzer_backend", "transformer")
    monkeypatch.setattr("app.workers.nlp.tasks.settings.nlp_transformer_retry_cooldown_seconds", 1.0)
    monkeypatch.setattr("app.workers.nlp.tasks.time.monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(
        "app.workers.nlp.tasks.TransformerSentimentAnalyzer",
        FakeTransformerAnalyzer,
    )

    class FakeSnowAnalyzer:
        def analyze(self, text: str):
            raise AssertionError("snow analyzer should not run in this test")

    monkeypatch.setattr("app.workers.nlp.tasks.build_sentiment_analyzer", lambda: FakeSnowAnalyzer())

    first = build_primary_analyzer()
    second = build_primary_analyzer()

    assert isinstance(first, _SnowNlpRawAdapter)
    assert second is not first
    assert len(attempts) == 2
