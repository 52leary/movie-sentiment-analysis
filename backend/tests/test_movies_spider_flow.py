import asyncio
import base64

from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.spider_service import spider_service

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

    start_response = client.get(f"/api/v1/movies/{movie_id}/reviews?page=1&size=1&start_from_latest=2")
    start_body = start_response.json()
    assert start_response.status_code == 200
    assert start_body["data"]["items"][0]["content"] == "第一条评论"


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


def test_delete_movie_cascades_reviews_and_tasks():
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1999999",
                title="待删除电影",
                poster_url="https://example.com/a.jpg",
                rating=8.0,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add(
                Review(
                    movie_id=movie.id,
                    author="delete-user",
                    content="to be removed",
                    rating_stars=5,
                )
            )
            session.add(
                Task(
                    task_uuid="delete-task-uuid",
                    movie_id=movie.id,
                    task_type="spider",
                    status="success",
                    target_url="https://movie.douban.com/subject/1999999/",
                    fetch_count=20,
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.delete(f"/api/v1/movies/{movie_id}")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["movie_id"] == movie_id

    list_response = client.get("/api/v1/movies?page=1&size=20")
    list_body = list_response.json()
    assert list_body["data"]["total"] == 0

    reviews_response = client.get(f"/api/v1/movies/{movie_id}/reviews?page=1&size=20")
    reviews_body = reviews_response.json()
    assert reviews_body["data"]["total"] == 0


def test_task_run_updates_movie_title_and_poster(monkeypatch):
    create_response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 20},
    )
    body = create_response.json()
    task_id = body["data"]["task_id"]
    movie_id = body["data"]["movie_id"]

    async def fake_fetch_movie_profile(_: str):
        return {
            "title": "肖申克的救赎",
            "poster_url": "https://img.example.com/poster.jpg",
            "rating": 9.7,
        }

    async def fake_crawl_reviews(_: str, __: int):
        return [
            {
                "author": "测试用户",
                "content": "真实评论",
                "rating_stars": 5,
                "publish_time": "2020-01-01",
            }
        ]

    monkeypatch.setattr(spider_service._engine, "fetch_movie_profile", fake_fetch_movie_profile)
    monkeypatch.setattr(spider_service._engine, "crawl_reviews", fake_crawl_reviews)

    asyncio.run(spider_service._run_task(task_id))

    movies_response = client.get("/api/v1/movies?page=1&size=20")
    movies_body = movies_response.json()
    movie_item = next(item for item in movies_body["data"]["items"] if item["id"] == movie_id)
    assert movie_item["title"] == "肖申克的救赎"
    assert movie_item["poster_url"] == "https://img.example.com/poster.jpg"


def test_movie_poster_proxy_returns_image_bytes(monkeypatch):
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1777777",
                title="海报测试电影",
                poster_url="https://img.example.com/poster.jpg",
                rating=8.5,
                review_count=0,
                spider_status="idle",
            )
            session.add(movie)
            await session.commit()
            await session.refresh(movie)
            return movie.id

    movie_id = asyncio.run(_seed())

    class _FakeResponse:
        status_code = 200
        headers = {"content-type": "image/jpeg"}
        content = b"\xff\xd8\xff\xd9"

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, *args, **kwargs):
            return _FakeResponse()

    import app.api.routes.movies as movies_route_module

    monkeypatch.setattr(movies_route_module.httpx, "AsyncClient", lambda *args, **kwargs: _FakeClient())

    response = client.get(f"/api/v1/movies/{movie_id}/poster")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/jpeg")
    assert response.content == b"\xff\xd8\xff\xd9"


def test_movie_poster_proxy_backfills_missing_poster(monkeypatch):
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1292052",
                title="待补全海报电影",
                poster_url=None,
                rating=9.6,
                review_count=0,
                spider_status="idle",
            )
            session.add(movie)
            await session.commit()
            await session.refresh(movie)
            return movie.id

    movie_id = asyncio.run(_seed())

    class _FakeResponse:
        status_code = 200
        headers = {"content-type": "image/jpeg"}
        content = b"\xff\xd8\xff\xd9"

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, *args, **kwargs):
            return _FakeResponse()

    async def _fake_fetch_movie_profile(_: str):
        return {
            "title": "肖申克的救赎",
            "poster_url": "https://img.example.com/backfill.jpg",
            "rating": 9.7,
        }

    import app.api.routes.movies as movies_route_module

    monkeypatch.setattr(movies_route_module.httpx, "AsyncClient", lambda *args, **kwargs: _FakeClient())
    monkeypatch.setattr(movies_route_module.spider_service._engine, "fetch_movie_profile", _fake_fetch_movie_profile)

    response = client.get(f"/api/v1/movies/{movie_id}/poster")
    assert response.status_code == 200

    async def _load_movie():
        async with AsyncSessionLocal() as session:
            return await session.get(Movie, movie_id)

    movie = asyncio.run(_load_movie())
    assert movie is not None
    assert movie.poster_url == "https://img.example.com/backfill.jpg"
