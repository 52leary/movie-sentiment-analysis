import asyncio
from datetime import datetime

from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task

client = TestClient(app)


def test_start_movie_analysis_creates_job_and_returns_contract(monkeypatch):
    queued_calls: list[tuple[str, int, int, bool]] = []

    def fake_delay(task_uuid: str, movie_id: int, batch_size: int, reprocess_failed: bool):
        queued_calls.append((task_uuid, movie_id, batch_size, reprocess_failed))

    monkeypatch.setattr("app.services.nlp_service.process_movie_reviews_task.delay", fake_delay)

    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000001",
                title="待分析电影",
                poster_url=None,
                rating=8.0,
                review_count=2,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(movie_id=movie.id, author="A", content="第一条", rating_stars=4, nlp_status="PENDING"),
                    Review(movie_id=movie.id, author="B", content="第二条", rating_stars=5, nlp_status="PENDING"),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.post(
        f"/api/v1/nlp/movies/{movie_id}/analyze",
        json={"batch_size": 50, "reprocess_failed": False},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["message"] == "success"
    assert body["data"]["movie_id"] == movie_id
    assert body["data"]["status"] == "PENDING"
    assert body["data"]["queued_reviews"] == 2
    assert len(queued_calls) == 1
    assert queued_calls[0][1:] == (movie_id, 50, False)


def test_start_movie_analysis_blocks_duplicate_running_job():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000002",
                title="重复任务电影",
                poster_url=None,
                rating=7.0,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add(Review(movie_id=movie.id, author="A", content="第一条", rating_stars=4, nlp_status="PENDING"))
            session.add(
                Task(
                    task_uuid="running-job",
                    movie_id=movie.id,
                    task_type="NLP_ANALYSIS",
                    status="STARTED",
                    queued_reviews=1,
                    processed_reviews=0,
                    failed_reviews=0,
                    message="running",
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.post(
        f"/api/v1/nlp/movies/{movie_id}/analyze",
        json={"batch_size": 20, "reprocess_failed": False},
    )
    body = response.json()

    assert response.status_code == 409
    assert body["code"] == 409
    assert body["message"] == "nlp task already running"
    assert body["data"] is None


def test_movie_progress_and_job_detail_return_real_counts():
    async def _seed() -> str:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000003",
                title="进度电影",
                poster_url=None,
                rating=8.8,
                review_count=4,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(movie_id=movie.id, author="A", content="1", rating_stars=5, nlp_status="DONE"),
                    Review(movie_id=movie.id, author="B", content="2", rating_stars=4, nlp_status="PROCESSING"),
                    Review(movie_id=movie.id, author="C", content="3", rating_stars=3, nlp_status="PENDING"),
                    Review(movie_id=movie.id, author="D", content="4", rating_stars=2, nlp_status="FAILED"),
                ]
            )
            task = Task(
                task_uuid="job-detail-1",
                movie_id=movie.id,
                task_type="NLP_ANALYSIS",
                status="STARTED",
                queued_reviews=4,
                processed_reviews=1,
                failed_reviews=1,
                message="running",
            )
            session.add(task)
            await session.commit()
            return task.task_uuid

    job_id = asyncio.run(_seed())

    progress_response = client.get("/api/v1/nlp/movies/progress")
    progress_body = progress_response.json()
    assert progress_response.status_code == 200
    assert progress_body["code"] == 200
    assert progress_body["data"]["summary"]["pending_reviews"] == 1
    assert progress_body["data"]["summary"]["done_reviews"] == 1
    assert progress_body["data"]["summary"]["worker_status"] == "busy"
    assert progress_body["data"]["items"][0]["processing_reviews"] == 1
    assert progress_body["data"]["items"][0]["failed_reviews"] == 1

    detail_response = client.get(f"/api/v1/nlp/jobs/{job_id}")
    detail_body = detail_response.json()
    assert detail_response.status_code == 200
    assert detail_body["code"] == 200
    assert detail_body["data"]["job_id"] == job_id
    assert detail_body["data"]["queued_reviews"] == 4
    assert detail_body["data"]["processed_reviews"] == 1
    assert detail_body["data"]["failed_reviews"] == 1


def test_movie_results_endpoint_returns_summary_and_reviews():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000010",
                title="结果抽屉电影",
                poster_url=None,
                rating=8.8,
                review_count=5,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()

            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="A",
                        content="正向评论",
                        rating_stars=5,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.91,
                        nlp_keywords='["演技","配乐"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="中性评论",
                        rating_stars=3,
                        nlp_status="DONE",
                        nlp_polarity="NEUTRAL",
                        nlp_score=0.54,
                        nlp_keywords='["节奏"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 59, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="E",
                        content="同一时间戳评论",
                        rating_stars=4,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.2,
                        nlp_keywords='["拖沓"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 59, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="失败评论",
                        rating_stars=2,
                        nlp_status="FAILED",
                        nlp_error_message="bad text",
                    ),
                    Review(
                        movie_id=movie.id,
                        author="D",
                        content="处理中评论",
                        rating_stars=4,
                        nlp_status="PROCESSING",
                    ),
                ]
            )
            session.add(
                Task(
                    task_uuid="result-job-1",
                    movie_id=movie.id,
                    task_type="NLP_ANALYSIS",
                    status="STARTED",
                    queued_reviews=5,
                    processed_reviews=3,
                    failed_reviews=1,
                    message="processing",
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/nlp/movies/{movie_id}/results?limit=10")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["message"] == "success"
    assert body["data"]["movie"] == {"movie_id": movie_id, "title": "结果抽屉电影"}
    assert body["data"]["summary"]["total_reviews"] == 5
    assert body["data"]["summary"]["done_reviews"] == 3
    assert body["data"]["summary"]["processing_reviews"] == 1
    assert body["data"]["summary"]["pending_reviews"] == 0
    assert body["data"]["summary"]["failed_reviews"] == 1
    assert body["data"]["summary"]["positive_reviews"] == 1
    assert body["data"]["summary"]["neutral_reviews"] == 1
    assert body["data"]["summary"]["negative_reviews"] == 1
    assert body["data"]["summary"]["average_score"] == 0.55
    assert body["data"]["summary"]["last_analyzed_at"] == "2026-04-01T10:00:00"
    assert body["data"]["summary"]["current_job_status"] == "STARTED"

    reviews = body["data"]["reviews"]
    assert len(reviews) == 5
    assert reviews[0]["author"] == "A"
    assert reviews[0]["nlp_keywords"] == ["演技", "配乐"]
    assert reviews[1]["author"] == "E"
    assert reviews[2]["author"] == "B"
    assert reviews[3]["author"] == "D"
    assert reviews[4]["nlp_error_message"] == "bad text"

    assert reviews[0].keys() == {
        "id",
        "author",
        "rating_stars",
        "content",
        "nlp_status",
        "nlp_polarity",
        "nlp_score",
        "nlp_keywords",
        "nlp_analyzed_at",
        "nlp_error_message",
    }


def test_movie_results_endpoint_returns_404_when_movie_missing():
    response = client.get("/api/v1/nlp/movies/999999/results")
    body = response.json()

    assert response.status_code == 404
    assert body["code"] == 404
    assert body["message"] == "movie not found"
    assert body["data"] is None


def test_movie_results_endpoint_filters_by_polarity_and_status():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000011",
                title="筛选电影",
                poster_url=None,
                rating=7.9,
                review_count=3,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="A",
                        content="负向完成",
                        rating_stars=1,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.1,
                        nlp_analyzed_at=datetime(2026, 4, 1, 12, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="负向处理中",
                        rating_stars=2,
                        nlp_status="PROCESSING",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.2,
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="正向完成",
                        rating_stars=5,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.9,
                        nlp_analyzed_at=datetime(2026, 4, 1, 11, 0, 0),
                    ),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(
        f"/api/v1/nlp/movies/{movie_id}/results?limit=10&polarity=NEGATIVE&status=DONE"
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert len(body["data"]["reviews"]) == 1
    assert body["data"]["reviews"][0]["author"] == "A"
    assert body["data"]["reviews"][0]["nlp_polarity"] == "NEGATIVE"
    assert body["data"]["reviews"][0]["nlp_status"] == "DONE"
