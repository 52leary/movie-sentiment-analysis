import asyncio
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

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
    monkeypatch.setattr("app.services.nlp_service._has_active_nlp_worker", lambda: True)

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
    assert body["data"]["dispatch_mode"] == "celery"
    assert len(queued_calls) == 1
    assert queued_calls[0][1:] == (movie_id, 50, False)


def test_start_movie_analysis_falls_back_to_local_runner_when_worker_missing(monkeypatch):
    fallback_calls: list[tuple[str, int, int, bool]] = []

    def fake_local_runner(task_uuid: str, movie_id: int, batch_size: int, reprocess_failed: bool):
        fallback_calls.append((task_uuid, movie_id, batch_size, reprocess_failed))

    monkeypatch.setattr("app.services.nlp_service._has_active_nlp_worker", lambda: False)
    monkeypatch.setattr("app.services.nlp_service.launch_local_movie_reviews_task", fake_local_runner)

    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000001-local",
                title="本地兜底电影",
                poster_url=None,
                rating=8.0,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add(Review(movie_id=movie.id, author="A", content="第一条", rating_stars=4, nlp_status="PENDING"))
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.post(
        f"/api/v1/nlp/movies/{movie_id}/analyze",
        json={"batch_size": 20, "reprocess_failed": False},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["dispatch_mode"] == "local-fallback"
    assert len(fallback_calls) == 1
    assert fallback_calls[0][1:] == (movie_id, 20, False)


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


def test_start_movie_analysis_recovers_stale_job_and_resets_processing_rows(monkeypatch):
    fallback_calls: list[tuple[str, int, int, bool]] = []

    def fake_local_runner(task_uuid: str, movie_id: int, batch_size: int, reprocess_failed: bool):
        fallback_calls.append((task_uuid, movie_id, batch_size, reprocess_failed))

    monkeypatch.setattr("app.services.nlp_service._has_active_nlp_worker", lambda: False)
    monkeypatch.setattr("app.services.nlp_service.launch_local_movie_reviews_task", fake_local_runner)
    monkeypatch.setattr("app.services.nlp_service.settings.nlp_task_stale_timeout_seconds", 60)

    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000002-stale",
                title="卡死恢复电影",
                poster_url=None,
                rating=7.0,
                review_count=2,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(movie_id=movie.id, author="A", content="处理中评论", rating_stars=4, nlp_status="PROCESSING"),
                    Review(movie_id=movie.id, author="B", content="待分析评论", rating_stars=5, nlp_status="PENDING"),
                ]
            )
            session.add(
                Task(
                    task_uuid="stale-job",
                    movie_id=movie.id,
                    task_type="NLP_ANALYSIS",
                    status="STARTED",
                    queued_reviews=2,
                    processed_reviews=0,
                    failed_reviews=0,
                    message="loading analyzer",
                    created_at=datetime(2026, 4, 1, 8, 0, 0),
                    updated_at=datetime(2026, 4, 1, 8, 0, 0),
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

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["dispatch_mode"] == "local-fallback"
    assert len(fallback_calls) == 1
    assert fallback_calls[0][1:] == (movie_id, 20, False)

    async def _load_state():
        async with AsyncSessionLocal() as session:
            tasks = list(
                await session.scalars(
                    select(Task).where(Task.movie_id == movie_id).order_by(Task.id.asc())
                )
            )
            reviews = list(
                await session.scalars(
                    select(Review).where(Review.movie_id == movie_id).order_by(Review.id.asc())
                )
            )
            return tasks, reviews

    tasks, reviews = asyncio.run(_load_state())

    assert len(tasks) == 2
    assert tasks[0].task_uuid == "stale-job"
    assert tasks[0].status == "FAILURE"
    assert "stale task recovered" in str(tasks[0].message)
    assert tasks[1].status == "PENDING"
    assert [review.nlp_status for review in reviews] == ["PENDING", "PENDING"]
    assert reviews[0].nlp_error_message == "recovered from stale nlp task"


def test_movie_progress_recovers_stale_job_before_rendering(monkeypatch):
    monkeypatch.setattr("app.services.nlp_service.settings.nlp_task_stale_timeout_seconds", 60)

    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000002-progress-stale",
                title="进度恢复电影",
                poster_url=None,
                rating=7.0,
                review_count=2,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(movie_id=movie.id, author="A", content="处理中评论", rating_stars=4, nlp_status="PROCESSING"),
                    Review(movie_id=movie.id, author="B", content="待分析评论", rating_stars=5, nlp_status="PENDING"),
                ]
            )
            session.add(
                Task(
                    task_uuid="stale-progress-job",
                    movie_id=movie.id,
                    task_type="NLP_ANALYSIS",
                    status="STARTED",
                    queued_reviews=2,
                    processed_reviews=0,
                    failed_reviews=0,
                    message="loading analyzer",
                    created_at=datetime(2026, 4, 1, 8, 0, 0),
                    updated_at=datetime(2026, 4, 1, 8, 0, 0),
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get("/api/v1/nlp/movies/progress")
    body = response.json()

    assert response.status_code == 200
    movie_item = next(item for item in body["data"]["items"] if item["movie_id"] == movie_id)
    assert movie_item["current_job_status"] == "FAILURE"
    assert movie_item["active_task"]["status"] == "FAILURE"
    assert movie_item["processing_reviews"] == 0
    assert movie_item["pending_reviews"] == 2


def test_cancel_movie_analysis_job():
    async def _seed() -> str:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000002-cancel",
                title="取消任务电影",
                poster_url=None,
                rating=7.0,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            task = Task(
                task_uuid="cancel-job-1",
                movie_id=movie.id,
                task_type="NLP_ANALYSIS",
                status="STARTED",
                queued_reviews=5,
                processed_reviews=1,
                failed_reviews=0,
                message="processing",
            )
            session.add(task)
            await session.commit()
            return task.task_uuid

    job_id = asyncio.run(_seed())

    response = client.post(f"/api/v1/nlp/jobs/{job_id}/cancel")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"] == {
        "job_id": "cancel-job-1",
        "movie_id": 1,
        "status": "CANCELLED",
        "message": "cancelled by user",
    }

    detail_response = client.get(f"/api/v1/nlp/jobs/{job_id}")
    detail_body = detail_response.json()
    assert detail_body["data"]["status"] == "CANCELLED"
    assert detail_body["data"]["status_text"] == "已取消 1/5"


def test_nlp_backend_status_endpoint_returns_runtime_status(monkeypatch):
    async def fake_get_backend_status(_session):
        return {
            "requested_backend": "transformer",
            "active_backend": "transformer",
            "model_version": "transformer:v3-zh-binary-tiny",
            "healthy": True,
            "detail": "ready",
        }

    monkeypatch.setattr(
        "app.api.routes.nlp.nlp_progress_service.get_backend_status",
        fake_get_backend_status,
    )

    response = client.get("/api/v1/nlp/backend")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"] == {
        "requested_backend": "transformer",
        "active_backend": "transformer",
        "model_version": "transformer:v3-zh-binary-tiny",
        "healthy": True,
        "detail": "ready",
    }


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
    assert progress_body["data"]["items"][0]["active_task"] == {
        "job_id": "job-detail-1",
        "movie_id": 1,
        "status": "STARTED",
        "message": "running",
        "queued_reviews": 4,
        "processed_reviews": 1,
        "failed_reviews": 1,
        "progress_percent": 50,
        "status_text": "分析中 2/4，失败 1",
        "started_at": None,
        "finished_at": None,
        "updated_at": progress_body["data"]["items"][0]["active_task"]["updated_at"],
    }

    detail_response = client.get(f"/api/v1/nlp/jobs/{job_id}")
    detail_body = detail_response.json()
    assert detail_response.status_code == 200
    assert detail_body["code"] == 200
    assert detail_body["data"]["job_id"] == job_id
    assert detail_body["data"]["queued_reviews"] == 4
    assert detail_body["data"]["processed_reviews"] == 1
    assert detail_body["data"]["failed_reviews"] == 1
    assert detail_body["data"]["progress_percent"] == 50
    assert detail_body["data"]["status_text"] == "分析中 2/4，失败 1"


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
                        useful_count=2,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.91,
                        nlp_confidence=0.93,
                        nlp_model_version="transformer:v2-3class",
                        nlp_rule_hits='["rating:high"]',
                        nlp_keywords='["演技","配乐"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="偏负评论",
                        rating_stars=3,
                        useful_count=14,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.34,
                        nlp_confidence=0.68,
                        nlp_model_version="transformer:v3-binary",
                        nlp_rule_hits='["rating:mid"]',
                        nlp_keywords='["节奏"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 59, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="E",
                        content="同一时间戳评论",
                        rating_stars=4,
                        useful_count=3,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.2,
                        nlp_confidence=0.84,
                        nlp_model_version="fallback:snownlp",
                        nlp_rule_hits='["contrast:after_turn_negative"]',
                        nlp_keywords='["拖沓","配乐"]',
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

    response = client.get(f"/api/v1/nlp/movies/{movie_id}/results?page=1&page_size=10")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["message"] == "success"
    assert body["data"]["movie"] == {"movie_id": movie_id, "title": "结果抽屉电影"}
    assert body["data"]["filters"] == {
        "page": 1,
        "page_size": 10,
        "polarity": None,
        "status": None,
        "sort_by": "nlp_score",
        "sort_order": "desc",
        "score_min": None,
        "score_max": None,
    }
    assert body["data"]["summary"]["total_reviews"] == 5
    assert body["data"]["summary"]["done_reviews"] == 3
    assert body["data"]["summary"]["processing_reviews"] == 1
    assert body["data"]["summary"]["pending_reviews"] == 0
    assert body["data"]["summary"]["failed_reviews"] == 1
    assert body["data"]["summary"]["positive_reviews"] == 1
    assert body["data"]["summary"]["negative_reviews"] == 2
    assert "neutral_reviews" not in body["data"]["summary"]
    assert body["data"]["summary"]["average_score"] == 0.48
    assert body["data"]["summary"]["weighted_average_score"] == 0.45
    assert body["data"]["summary"]["overall_composite_score"] == 0.45
    assert body["data"]["summary"]["weighted_positive_reviews"] == 2.1
    assert body["data"]["summary"]["weighted_negative_reviews"] == 6.09
    assert body["data"]["summary"]["score_formula_version"] == "transformer-snownlp-stars-helpfulness-v4"
    assert body["data"]["summary"]["last_analyzed_at"] == "2026-04-01T18:00:00"
    assert body["data"]["summary"]["current_job_status"] == "STARTED"
    assert body["data"]["summary"]["keyword_stats"] == [
        {"keyword": "配乐", "count": 2},
        {"keyword": "拖沓", "count": 1},
        {"keyword": "演技", "count": 1},
        {"keyword": "节奏", "count": 1},
    ]
    assert body["data"]["summary"]["wordcloud"] == [
        {"name": "配乐", "value": 2},
        {"name": "拖沓", "value": 1},
        {"name": "演技", "value": 1},
        {"name": "节奏", "value": 1},
    ]
    assert [item["polarity"] for item in body["data"]["summary"]["representative_reviews"]] == [
        "POSITIVE",
        "NEGATIVE",
    ]
    assert body["data"]["summary"]["representative_reviews"][1]["author"] == "E"
    assert body["data"]["summary"]["representative_reviews"][1]["useful_count"] == 3
    assert body["data"]["pagination"] == {
        "page": 1,
        "page_size": 10,
        "total": 5,
        "total_pages": 1,
    }

    reviews = body["data"]["reviews"]
    assert len(reviews) == 5
    assert reviews[0]["author"] == "A"
    assert reviews[0]["nlp_keywords"] == ["演技", "配乐"]
    assert reviews[0]["nlp_confidence"] == 0.93
    assert reviews[0]["useful_count"] == 2
    assert reviews[0]["weighted_sentiment_score"] == 0.9839
    assert reviews[1]["author"] == "B"
    assert reviews[2]["author"] == "E"
    assert reviews[3]["author"] == "D"
    assert reviews[4]["nlp_error_message"] == "bad text"

    assert reviews[0].keys() == {
        "id",
        "author",
        "rating_stars",
        "content",
        "useful_count",
        "helpfulness_weight",
        "weighted_sentiment_score",
        "nlp_status",
        "nlp_polarity",
        "nlp_score",
        "nlp_confidence",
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
        f"/api/v1/nlp/movies/{movie_id}/results?page=1&page_size=10&polarity=NEGATIVE&status=DONE"
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert len(body["data"]["reviews"]) == 1
    assert body["data"]["reviews"][0]["author"] == "A"
    assert body["data"]["reviews"][0]["nlp_polarity"] == "NEGATIVE"
    assert body["data"]["reviews"][0]["nlp_status"] == "DONE"


def test_movie_results_endpoint_supports_score_range_and_sorting():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000012",
                title="排序电影",
                poster_url=None,
                rating=8.2,
                review_count=4,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="A",
                        content="高分评论",
                        rating_stars=5,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.92,
                        nlp_confidence=0.9,
                        nlp_keywords='["震撼"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="偏负评论",
                        rating_stars=3,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.31,
                        nlp_confidence=0.7,
                        nlp_keywords='["节奏"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="低分评论",
                        rating_stars=1,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.08,
                        nlp_confidence=0.95,
                        nlp_keywords='["难看"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 8, 0, 0),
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
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(
        f"/api/v1/nlp/movies/{movie_id}/results?page=1&page_size=10&status=DONE&sort_by=nlp_score&sort_order=asc&score_min=0.1&score_max=0.8"
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["filters"] == {
        "page": 1,
        "page_size": 10,
        "polarity": None,
        "status": "DONE",
        "sort_by": "nlp_score",
        "sort_order": "asc",
        "score_min": 0.1,
        "score_max": 0.8,
    }
    assert [item["author"] for item in body["data"]["reviews"]] == ["B"]
    assert body["data"]["pagination"] == {
        "page": 1,
        "page_size": 10,
        "total": 1,
        "total_pages": 1,
    }


def test_movie_results_representative_reviews_prefer_helpful_comments():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000013",
                title="帮助度代表评论电影",
                poster_url=None,
                rating=8.1,
                review_count=4,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="高分低帮助",
                        content="原始分更高，但没人点赞",
                        rating_stars=5,
                        useful_count=0,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.96,
                        nlp_confidence=0.9,
                        nlp_analyzed_at=datetime(2026, 4, 1, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="高帮助正向",
                        content="分数略低，但很有帮助",
                        rating_stars=5,
                        useful_count=80,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.89,
                        nlp_confidence=0.86,
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 59, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="更低分但低帮助",
                        content="更负面但影响有限",
                        rating_stars=1,
                        useful_count=0,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.05,
                        nlp_confidence=0.92,
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 58, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="高帮助负向",
                        content="负向且很有帮助",
                        rating_stars=1,
                        useful_count=60,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.12,
                        nlp_confidence=0.9,
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 57, 0),
                    ),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/nlp/movies/{movie_id}/results?page=1&page_size=10")
    body = response.json()

    assert response.status_code == 200
    representatives = body["data"]["summary"]["representative_reviews"]
    assert representatives[0]["author"] == "高帮助正向"
    assert representatives[0]["useful_count"] == 80
    assert representatives[1]["author"] == "高帮助负向"
    assert representatives[1]["useful_count"] == 60


def test_movie_results_summary_falls_back_from_legacy_neutral_polarity():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000014",
                title="历史中性兜底电影",
                poster_url=None,
                rating=7.8,
                review_count=2,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="旧正向",
                        content="旧数据正向",
                        rating_stars=4,
                        useful_count=10,
                        nlp_status="DONE",
                        nlp_polarity="NEUTRAL",
                        nlp_score=0.76,
                        nlp_confidence=0.71,
                        nlp_analyzed_at=datetime(2026, 4, 1, 8, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="旧负向",
                        content="旧数据负向",
                        rating_stars=2,
                        useful_count=6,
                        nlp_status="DONE",
                        nlp_polarity="NEUTRAL",
                        nlp_score=0.24,
                        nlp_confidence=0.74,
                        nlp_analyzed_at=datetime(2026, 4, 1, 8, 1, 0),
                    ),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/nlp/movies/{movie_id}/results?page=1&page_size=10")
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["summary"]["positive_reviews"] == 1
    assert body["data"]["summary"]["negative_reviews"] == 1
    assert {item["author"]: item["nlp_polarity"] for item in body["data"]["reviews"]} == {
        "旧正向": "POSITIVE",
        "旧负向": "NEGATIVE",
    }
