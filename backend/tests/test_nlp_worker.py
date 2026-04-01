import asyncio
import json
import logging

from app.db.session import AsyncSessionLocal
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.workers.nlp.analyzers.base import SentimentAnalysisResult
from app.workers.nlp.tasks import process_movie_reviews, process_movie_reviews_task


def test_process_movie_reviews_updates_rows_and_logs_bias(monkeypatch, caplog):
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
        def analyze(self, text: str) -> SentimentAnalysisResult:
            if "异常" in text:
                raise RuntimeError("bad review")
            return SentimentAnalysisResult(
                score=0.72,
                polarity="POSITIVE",
                keywords=["运镜", "配乐"],
                corrections=["恐怖", "血腥"] if "恐怖" in text else [],
            )

    monkeypatch.setattr("app.workers.nlp.tasks.build_sentiment_analyzer", lambda: FakeAnalyzer())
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
            untouched = await session.get(Review, untouched_review_id)
            task = await session.scalar(select(Task).where(Task.task_uuid == task_uuid))
            failed_rows = list(
                await session.scalars(
                    select(Review).where(Review.movie_id == movie_id, Review.nlp_status == "FAILED")
                )
            )
            return processed, untouched, task, failed_rows

    from sqlalchemy import select

    processed, untouched, task, failed_rows = asyncio.run(_load())

    assert processed is not None
    assert processed.nlp_status == "DONE"
    assert processed.nlp_polarity == "POSITIVE"
    assert json.loads(processed.nlp_keywords) == ["运镜", "配乐"]
    assert processed.nlp_analyzed_at is not None

    assert len(failed_rows) == 1
    assert failed_rows[0].nlp_error_message == "bad review"
    assert untouched is not None
    assert untouched.nlp_status == "PENDING"

    assert task is not None
    assert task.status == "SUCCESS"
    assert task.processed_reviews == 1
    assert task.failed_reviews == 1
    assert task.started_at is not None
    assert task.finished_at is not None
    assert "nlp_bias_corrected" in caplog.text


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
        def analyze(self, text: str) -> SentimentAnalysisResult:
            return SentimentAnalysisResult(
                score=0.66,
                polarity="POSITIVE",
                keywords=["配乐"],
                corrections=[],
            )

    monkeypatch.setattr("app.workers.nlp.tasks.build_sentiment_analyzer", lambda: FakeAnalyzer())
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
