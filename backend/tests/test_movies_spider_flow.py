import asyncio
import base64

from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models.movie import Movie
from app.models.review import Review

client = TestClient(app)


def test_create_spider_task_creates_movie_and_returns_contract():
    response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 60},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["status"] == "pending"
    assert isinstance(body["data"]["movie_id"], int)
    assert isinstance(body["data"]["task_id"], str)

    movies_response = client.get("/api/v1/movies?page=1&size=20")
    movies_body = movies_response.json()
    assert movies_response.status_code == 200
    assert movies_body["data"]["total"] == 1
    assert movies_body["data"]["items"][0]["douban_id"] == "1292052"


def test_qrcode_endpoint_returns_renderable_base64():
    response = client.get("/api/v1/spider/qrcode")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"].startswith("data:image/png;base64,")
    payload = body["data"].split(",", 1)[1]
    image_bytes = base64.b64decode(payload)
    assert image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(body["data"]) > 50


def test_reviews_endpoint_uses_real_database_rows():
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1888888",
                title="测试电影",
                poster_url="https://example.com/poster.jpg",
                rating=8.8,
                review_count=2,
                spider_status="idle",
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
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="第二条评论",
                        rating_stars=4,
                    ),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/movies/{movie_id}/reviews?page=1&size=50")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["total"] == 2
    assert {item["content"] for item in body["data"]["items"]} == {"第一条评论", "第二条评论"}


def test_task_events_endpoint_returns_sse_stream():
    create_response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 20},
    )
    task_id = create_response.json()["data"]["task_id"]

    with client.stream("GET", f"/api/v1/spider/tasks/{task_id}/events?max_events=2") as response:
        payload = "".join(response.iter_text())
    assert response.status_code == 200
    assert "event: spider_update" in payload
    assert "qrcode" in payload or "cookie" in payload
