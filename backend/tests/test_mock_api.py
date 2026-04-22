from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task

client = TestClient(app)


def test_login_response_matches_contract():
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "password123", "role": "admin"},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["user"]["role"] == "admin"


def test_user_login_response_matches_contract():
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "user", "password": "password123", "role": "user"},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["user"]["role"] == "user"
    assert body["data"]["token"] == "mock-user-jwt-token"


def test_movies_response_matches_contract():
    response = client.get("/api/v1/movies?page=1&size=20")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert "total" in body["data"]
    assert "items" in body["data"]


def test_report_wordcloud_returns_404_for_missing_movie():
    response = client.get("/api/v1/reports/movies/1001/wordcloud")
    body = response.json()
    assert response.status_code == 404
    assert body["code"] == 404
    assert body["data"] is None


def test_report_endpoints_use_real_nlp_aggregates():
    import asyncio

    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4999001",
                title="报表电影",
                poster_url="https://example.com/poster.jpg",
                rating=8.6,
                release_year=1994,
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
                        content="震撼又细腻",
                        rating_stars=5,
                        useful_count=6,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.92,
                        nlp_confidence=0.95,
                        nlp_keywords='["震撼","细腻"]',
                        nlp_analyzed_at=datetime(2026, 4, 2, 9, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="后半段有点拖沓",
                        rating_stars=4,
                        useful_count=1,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.72,
                        nlp_confidence=0.79,
                        nlp_keywords='["节奏","细腻"]',
                        nlp_analyzed_at=datetime(2026, 4, 2, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="难看拖沓",
                        rating_stars=1,
                        useful_count=18,
                        nlp_status="DONE",
                        nlp_polarity="NEGATIVE",
                        nlp_score=0.1,
                        nlp_confidence=0.91,
                        nlp_keywords='["拖沓"]',
                        nlp_analyzed_at=datetime(2026, 4, 2, 11, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="D",
                        content="分析失败",
                        rating_stars=2,
                        nlp_status="FAILED",
                        nlp_error_message="timeout",
                    ),
                    Review(movie_id=movie.id, author="E", content="未完成", rating_stars=4, nlp_status="PROCESSING"),
                ]
            )
            session.add(
                Task(
                    task_uuid="report-overview-job-1",
                    movie_id=movie.id,
                    task_type="NLP_ANALYSIS",
                    status="SUCCESS",
                    queued_reviews=5,
                    processed_reviews=3,
                    failed_reviews=1,
                    message="done",
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    sentiment_response = client.get(f"/api/v1/reports/movies/{movie_id}/sentiment")
    sentiment_body = sentiment_response.json()
    assert sentiment_response.status_code == 200
    assert sentiment_body["data"] == {"positive": 66.67, "negative": 33.33}

    wordcloud_response = client.get(f"/api/v1/reports/movies/{movie_id}/wordcloud")
    wordcloud_body = wordcloud_response.json()
    assert wordcloud_response.status_code == 200
    assert wordcloud_body["data"] == [
        {"name": "细腻", "value": 2},
        {"name": "拖沓", "value": 1},
        {"name": "节奏", "value": 1},
        {"name": "震撼", "value": 1},
    ]

    overview_response = client.get(f"/api/v1/reports/movies/{movie_id}/overview")
    overview_body = overview_response.json()
    assert overview_response.status_code == 200
    assert overview_body["code"] == 200
    assert overview_body["message"] == "success"
    assert overview_body["data"]["movie"] == {
        "movie_id": movie_id,
        "title": "报表电影",
        "douban_id": "4999001",
        "poster_url": "https://example.com/poster.jpg",
        "rating": 8.6,
        "release_year": 1994,
    }
    assert overview_body["data"]["summary"] == {
        "total_reviews": 5,
        "done_reviews": 3,
        "pending_reviews": 0,
        "processing_reviews": 1,
        "failed_reviews": 1,
        "positive_reviews": 2,
        "negative_reviews": 1,
        "average_score": 0.58,
        "weighted_average_score": 0.5,
        "overall_composite_score": 0.5,
        "weighted_positive_reviews": 4.64,
        "weighted_negative_reviews": 3.94,
        "score_formula_version": "transformer-snownlp-stars-helpfulness-v4",
        "last_analyzed_at": "2026-04-02T19:00:00",
        "current_job_status": "SUCCESS",
    }
    assert overview_body["data"]["sentiment_distribution"] == {
        "positive": {"count": 2, "ratio": 66.67},
        "negative": {"count": 1, "ratio": 33.33},
    }
    assert overview_body["data"]["wordcloud"] == [
        {"name": "细腻", "value": 2},
        {"name": "拖沓", "value": 1},
        {"name": "节奏", "value": 1},
        {"name": "震撼", "value": 1},
    ]
    assert overview_body["data"]["representative_reviews"]["positive"] == {
        "id": 1,
        "author": "A",
        "content": "震撼又细腻",
        "rating_stars": 5,
        "polarity": "POSITIVE",
        "nlp_score": 0.92,
        "weighted_sentiment_score": 1.0,
        "nlp_confidence": 0.95,
        "useful_count": 6,
        "helpfulness_weight": 2.9459,
        "nlp_analyzed_at": "2026-04-02T17:00:00",
    }
    assert overview_body["data"]["representative_reviews"]["negative"] == {
        "id": 3,
        "author": "C",
        "content": "难看拖沓",
        "rating_stars": 1,
        "polarity": "NEGATIVE",
        "nlp_score": 0.1,
        "weighted_sentiment_score": 0.0,
        "nlp_confidence": 0.91,
        "useful_count": 18,
        "helpfulness_weight": 3.9444,
        "nlp_analyzed_at": "2026-04-02T19:00:00",
    }


def test_dashboard_endpoints_use_real_aggregates():
    import asyncio

    now = datetime.utcnow()

    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4999002",
                title="Dashboard 电影",
                poster_url="https://example.com/poster.jpg",
                rating=8.2,
                release_year=2025,
                review_count=3,
                spider_status="running",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="A",
                        content="第一条评论",
                        rating_stars=5,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_analyzed_at=now - timedelta(days=1),
                        created_at=now - timedelta(days=2),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="第二条评论",
                        rating_stars=4,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_analyzed_at=now,
                        created_at=now - timedelta(days=1),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="第三条评论",
                        rating_stars=2,
                        nlp_status="PROCESSING",
                        created_at=now,
                    ),
                ]
            )
            session.add_all(
                [
                    Task(task_uuid="spider-pending-1", movie_id=movie.id, task_type="spider", status="pending"),
                    Task(task_uuid="spider-running-1", movie_id=movie.id, task_type="spider", status="running"),
                    Task(task_uuid="spider-finished-1", movie_id=movie.id, task_type="spider", status="finished"),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    stats_response = client.get("/api/v1/dashboard/stats")
    stats_body = stats_response.json()
    assert stats_response.status_code == 200
    assert stats_body["data"] == {
        "total_movies": 1,
        "total_reviews": 3,
        "analyzed_reviews": 2,
        "pending_tasks": 2,
    }

    trend_response = client.get("/api/v1/dashboard/trend")
    trend_body = trend_response.json()
    assert trend_response.status_code == 200
    assert len(trend_body["data"]["dates"]) == 7
    assert trend_body["data"]["series"][0]["name"] == "新增评价数"
    assert sum(trend_body["data"]["series"][0]["data"]) == 3
    assert sum(trend_body["data"]["series"][1]["data"]) == 2

    recent_response = client.get("/api/v1/dashboard/recent?limit=5")
    recent_body = recent_response.json()
    assert recent_response.status_code == 200
    assert recent_body["data"]["items"][0]["id"] == movie_id
    assert recent_body["data"]["items"][0]["title"] == "Dashboard 电影"
