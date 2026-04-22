import asyncio
import base64
import json
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.guest_spider_service import guest_spider_service
from app.services.spider_service import spider_service
from app.workers.crawler.engine import CrawlBatchResult

client = TestClient(app)


def _seed_auth(status: str = "AUTHORIZED", cookies: list[dict] | None = None) -> None:
    payload = {
        "cookies": cookies if cookies is not None else [{"name": "dbcl2", "value": "test-cookie"}],
        "updated_at": "2026-04-05T14:00:00+00:00",
        "validated_at": "2026-04-05T14:00:05+00:00",
        "auth_status": status,
        "message": "测试登录态",
    }
    spider_service._cookie_path.parent.mkdir(parents=True, exist_ok=True)
    spider_service._cookie_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_auth_status_endpoint_returns_saved_contract():
    _seed_auth()

    response = client.get("/api/v1/spider/auth/status")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["status"] == "AUTHORIZED"
    assert body["data"]["cookie_ready"] is True
    assert body["data"]["validated_at"] == "2026-04-05T22:00:05"


def test_auth_session_endpoint_returns_state_flow_structure(monkeypatch):
    async def fake_create_auth_session():
        return {
            "session_id": "auth-session-1",
            "status": "QRCODE_READY",
            "message": "二维码已就绪，请扫码。",
            "qrcode": "data:image/png;base64,ZmFrZQ==",
            "validated_at": None,
            "updated_at": "2026-04-05T14:10:00+00:00",
            "cookie_ready": False,
        }

    monkeypatch.setattr(spider_service, "create_auth_session", fake_create_auth_session)

    response = client.post("/api/v1/spider/auth/session")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["session_id"] == "auth-session-1"
    assert body["data"]["status"] == "QRCODE_READY"
    assert body["data"]["qrcode"].startswith("data:image/png;base64,")


def test_qrcode_endpoint_returns_renderable_base64(monkeypatch):
    async def fake_create_auth_session():
        qrcode = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("utf-8")
        return {
            "session_id": "auth-session-qrcode",
            "status": "QRCODE_READY",
            "message": "二维码已就绪，请扫码。",
            "qrcode": qrcode,
            "validated_at": None,
            "updated_at": "2026-04-05T14:12:00+00:00",
            "cookie_ready": False,
        }

    monkeypatch.setattr(spider_service, "create_auth_session", fake_create_auth_session)

    response = client.get("/api/v1/spider/qrcode")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"].startswith("data:image/png;base64,")
    payload = body["data"].split(",", 1)[1]
    image_bytes = base64.b64decode(payload)
    assert image_bytes.startswith(b"\x89PNG\r\n\x1a\n")


def test_cookie_file_contains_cookies_array_after_auth_success():
    asyncio.run(
        spider_service._write_cookie_payload(
            cookies=[{"name": "dbcl2", "value": "cookie-1"}],
            auth_status="AUTHORIZED",
            message="扫码登录成功",
        )
    )

    payload = json.loads(spider_service._cookie_path.read_text(encoding="utf-8"))
    assert payload["auth_status"] == "AUTHORIZED"
    assert payload["cookies"] == [{"name": "dbcl2", "value": "cookie-1"}]
    assert payload["validated_at"]


def test_create_spider_task_rejects_when_auth_invalid():
    response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 60},
    )
    body = response.json()

    assert response.status_code == 409
    assert body["code"] == 409
    assert body["message"] == "auth_required"
    assert body["data"]["status"] == "INVALID"


def test_create_guest_spider_task_returns_contract():
    response = client.post(
        "/api/v1/spider/guest/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/"},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["task_id"].startswith("guest-")
    assert body["data"]["status"] == "pending"
    assert body["data"]["phase"] == "pending"
    assert body["data"]["task_channel"] == "guest_tunnel"
    assert body["data"]["strategy"] == "proxy_guest_fixed_v1"
    assert body["data"]["target_count"] == 300
    assert len(body["data"]["bucket_progress"]) == 3
    assert body["data"]["bucket_progress"][0]["requested_pages"] == 5


def test_guest_task_status_returns_bucket_progress():
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1292052",
                title="肖申克的救赎",
                poster_url=None,
                rating=9.7,
                review_count=0,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            task = Task(
                task_uuid="guest-status-task",
                movie_id=movie.id,
                task_type="spider",
                task_channel="guest_tunnel",
                status="running",
                strategy="proxy_guest_fixed_v1",
                target_url="https://movie.douban.com/subject/1292052/",
                fetch_count=300,
                queued_reviews=300,
                processed_reviews=120,
                inserted_reviews=118,
                failed_pages=1,
                bucket_progress_json=json.dumps(
                    [
                        {"code": "h", "label": "好评", "requested_pages": 5, "finished_pages": 5},
                        {"code": "m", "label": "一般", "requested_pages": 5, "finished_pages": 1},
                        {"code": "l", "label": "差评", "requested_pages": 5, "finished_pages": 0},
                    ],
                    ensure_ascii=False,
                ),
                message="正在抓取免登录评论",
            )
            session.add(task)
            await session.commit()
            return task.task_uuid

    task_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/spider/guest/tasks/{task_id}")
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["task_id"] == task_id
    assert body["data"]["task_channel"] == "guest_tunnel"
    assert body["data"]["processed_reviews"] == 120
    assert body["data"]["inserted_count"] == 118
    assert body["data"]["failed_pages"] == 1
    assert body["data"]["bucket_progress"][1]["finished_pages"] == 1


def test_guest_task_events_stream_returns_terminal_event(monkeypatch):
    async def fake_stream_events(_task_id):
        yield {
            "task_id": "guest-stream-task",
            "status": "success",
            "phase": "finished",
            "message": "免登录抓取完成",
        }

    monkeypatch.setattr(guest_spider_service, "stream_events", fake_stream_events)

    with client.stream("GET", "/api/v1/spider/guest/tasks/guest-stream-task/events?max_events=5") as response:
        payload = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: guest_spider_update" in payload
    assert "\"phase\": \"finished\"" in payload


def test_create_spider_task_creates_movie_and_returns_contract():
    _seed_auth()

    response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 60},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["status"] == "pending"
    assert body["data"]["phase"] == "pending"
    assert body["data"]["merged_into_existing_task"] is False
    assert body["data"]["progress_percent"] == 0
    assert body["data"]["inserted_count"] == 0
    assert body["data"]["failed_count"] == 0
    assert body["data"]["status_text"].startswith("等待")
    assert isinstance(body["data"]["movie_id"], int)
    assert isinstance(body["data"]["task_id"], str)

    movies_response = client.get("/api/v1/movies?page=1&size=20")
    movies_body = movies_response.json()
    assert movies_response.status_code == 200
    assert movies_body["data"]["total"] == 1
    assert movies_body["data"]["items"][0]["douban_id"] == "1292052"
    assert movies_body["data"]["items"][0]["active_task"]["task_id"] == body["data"]["task_id"]
    assert movies_body["data"]["items"][0]["active_task"]["progress_percent"] == 0


def test_movies_list_returns_active_task_and_active_guest_task():
    _seed_auth()

    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1666000",
                title="双任务电影",
                poster_url=None,
                rating=8.9,
                review_count=0,
                spider_status="running",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Task(
                        task_uuid="auth-task-1",
                        movie_id=movie.id,
                        task_type="spider",
                        task_channel="auth_cookie",
                        status="running",
                        strategy="auth_cookie_incremental_v1",
                        target_url="https://movie.douban.com/subject/1666000/",
                        fetch_count=80,
                        queued_reviews=80,
                        processed_reviews=20,
                        inserted_reviews=20,
                        failed_reviews=0,
                        message="正在抓取评论",
                    ),
                    Task(
                        task_uuid="guest-task-1",
                        movie_id=movie.id,
                        task_type="spider",
                        task_channel="guest_tunnel",
                        status="running",
                        strategy="proxy_guest_fixed_v1",
                        target_url="https://movie.douban.com/subject/1666000/",
                        fetch_count=300,
                        queued_reviews=300,
                        processed_reviews=120,
                        inserted_reviews=118,
                        failed_pages=2,
                        bucket_progress_json=json.dumps(
                            [
                                {"code": "h", "label": "好评", "requested_pages": 5, "finished_pages": 5},
                                {"code": "m", "label": "一般", "requested_pages": 5, "finished_pages": 1},
                                {"code": "l", "label": "差评", "requested_pages": 5, "finished_pages": 0},
                            ],
                            ensure_ascii=False,
                        ),
                        message="正在抓取免登录评论",
                    ),
                ]
            )
            await session.commit()

    asyncio.run(_seed())

    response = client.get("/api/v1/movies?page=1&size=20")
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["items"][0]["active_task"]["task_id"] == "auth-task-1"
    assert body["data"]["items"][0]["active_guest_task"]["task_id"] == "guest-task-1"
    assert body["data"]["items"][0]["active_guest_task"]["failed_pages"] == 2


def test_reviews_endpoint_returns_pagination_and_required_fields():
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1888888",
                title="测试电影",
                poster_url="https://example.com/poster.jpg",
                rating=8.8,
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
                        content="第一条评论",
                        rating_stars=5,
                        useful_count=3,
                        publish_time=datetime(2024, 1, 1).date(),
                        publish_datetime=datetime(2024, 1, 1, 8, 9, 10),
                        publish_time_raw="2024-01-01 08:09:10",
                        created_at=datetime(2026, 4, 5, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="第二条评论",
                        rating_stars=4,
                        useful_count=6,
                        publish_time=datetime(2024, 1, 2).date(),
                        publish_datetime=datetime(2024, 1, 2, 9, 10, 11),
                        publish_time_raw="2024-01-02 09:10:11",
                        created_at=datetime(2026, 4, 5, 11, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="第三条评论",
                        rating_stars=3,
                        useful_count=9,
                        publish_time=datetime(2024, 1, 3).date(),
                        publish_datetime=datetime(2024, 1, 3, 10, 11, 12),
                        publish_time_raw="2024-01-03 10:11:12",
                        created_at=datetime(2026, 4, 5, 12, 0, 0),
                    ),
                ]
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/movies/{movie_id}/reviews?page=1&size=2")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["pagination"] == {"page": 1, "size": 2, "total": 3, "total_pages": 2}
    assert body["data"]["items"][0]["content"] == "第三条评论"
    assert body["data"]["items"][0]["rating_stars"] == 3
    assert body["data"]["items"][0]["useful_count"] == 9
    assert body["data"]["items"][0]["publish_time"] == "2024-01-03"
    assert body["data"]["items"][0]["publish_datetime"] == "2024-01-03T10:11:12"
    assert body["data"]["items"][0]["publish_time_raw"] == "2024-01-03 10:11:12"
    assert body["data"]["items"][0]["crawled_at"].startswith("2026-04-05T20:00:00")


def test_reviews_endpoint_keeps_legacy_date_only_review_compatible():
    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1888899",
                title="历史数据电影",
                poster_url="https://example.com/poster-legacy.jpg",
                rating=8.4,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add(
                Review(
                    movie_id=movie.id,
                    author="旧用户",
                    content="旧评论",
                    rating_stars=4,
                    useful_count=0,
                    publish_time=datetime(2024, 2, 3).date(),
                    publish_datetime=None,
                    publish_time_raw="2024-02-03",
                    created_at=datetime(2026, 4, 5, 9, 0, 0),
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/movies/{movie_id}/reviews?page=1&size=20")
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["items"][0]["publish_time"] == "2024-02-03"
    assert body["data"]["items"][0]["publish_datetime"] is None
    assert body["data"]["items"][0]["publish_time_raw"] == "2024-02-03"
    assert body["data"]["items"][0]["useful_count"] == 0


def test_append_spider_task_works_without_url():
    _seed_auth()

    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1666666",
                title="可追加电影",
                poster_url=None,
                rating=8.1,
                review_count=0,
                spider_status="idle",
                next_comment_start=40,
            )
            session.add(movie)
            await session.commit()
            await session.refresh(movie)
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.post(f"/api/v1/spider/movies/{movie_id}/append", json={"fetch_count": 80})
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["movie_id"] == movie_id
    assert body["data"]["merged_into_existing_task"] is False
    assert body["data"]["next_start_offset"] == 40
    assert body["data"]["resumed"] is True
    assert body["data"]["status_text"].startswith("等待恢复续爬")


def test_append_merges_existing_running_task_instead_of_starting_parallel_one():
    _seed_auth()

    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1777777",
                title="合并测试电影",
                poster_url=None,
                rating=8.2,
                review_count=40,
                spider_status="running",
                next_comment_start=40,
            )
            session.add(movie)
            await session.flush()
            task = Task(
                task_uuid="running-task-uuid",
                movie_id=movie.id,
                task_type="spider",
                status="running",
                target_url="https://movie.douban.com/subject/1777777/",
                fetch_count=100,
                queued_reviews=100,
                processed_reviews=40,
                failed_reviews=0,
                message="正在抓取评论",
            )
            session.add(task)
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.post(f"/api/v1/spider/movies/{movie_id}/append", json={"fetch_count": 60})
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["task_id"] == "running-task-uuid"
    assert body["data"]["merged_into_existing_task"] is True

    async def _load_tasks():
        async with AsyncSessionLocal() as session:
            return list(await session.scalars(select(Task).where(Task.movie_id == movie_id)))

    tasks = asyncio.run(_load_tasks())
    assert len(tasks) == 1
    assert tasks[0].fetch_count == 160


def test_retry_failed_spider_task_reuses_remaining_reviews_and_offset():
    _seed_auth()

    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1888000",
                title="失败重试电影",
                poster_url=None,
                rating=8.1,
                review_count=60,
                spider_status="error",
                next_comment_start=60,
            )
            session.add(movie)
            await session.flush()
            failed_task = Task(
                task_uuid="failed-task-uuid",
                movie_id=movie.id,
                task_type="spider",
                status="failed",
                target_url="https://movie.douban.com/subject/1888000/",
                fetch_count=120,
                queued_reviews=120,
                processed_reviews=60,
                failed_reviews=2,
                resumed=False,
                recovery_mode=True,
                message="抓取无法继续推进，停在远端偏移 60",
            )
            session.add(failed_task)
            await session.commit()
            return movie.id, failed_task.task_uuid

    movie_id, task_id = asyncio.run(_seed())

    response = client.post(f"/api/v1/spider/tasks/{task_id}/retry")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["movie_id"] == movie_id
    assert body["data"]["target_count"] == 60
    assert body["data"]["next_start_offset"] == 60
    assert body["data"]["resumed"] is True
    assert body["data"]["status_text"].startswith("等待恢复续爬")

    async def _load_tasks():
        async with AsyncSessionLocal() as session:
            return list(
                await session.scalars(
                    select(Task).where(Task.movie_id == movie_id).order_by(Task.created_at.asc(), Task.id.asc())
                )
            )

    tasks = asyncio.run(_load_tasks())
    assert len(tasks) == 2
    assert tasks[0].task_uuid == task_id
    assert tasks[0].status == "failed"
    assert tasks[1].status == "pending"
    assert tasks[1].fetch_count == 60
    assert tasks[1].resumed is True


def test_run_task_continues_from_saved_offset_and_updates_cursor(monkeypatch):
    _seed_auth()

    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1999998",
                title="续爬电影",
                poster_url=None,
                rating=8.6,
                review_count=40,
                spider_status="pending",
                next_comment_start=40,
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author=f"history-{index}",
                        content=f"历史评论-{index}",
                        rating_stars=5,
                        publish_time=datetime(2024, 1, 1).date(),
                    )
                    for index in range(40)
                ]
            )
            task = Task(
                task_uuid="append-run-task",
                movie_id=movie.id,
                task_type="spider",
                status="pending",
                target_url="https://movie.douban.com/subject/1999998/",
                fetch_count=40,
                queued_reviews=40,
                processed_reviews=0,
                failed_reviews=0,
                message="任务已创建，等待执行",
            )
            session.add(task)
            await session.commit()
            return movie.id, task.task_uuid

    movie_id, task_id = asyncio.run(_seed())
    seen_offsets = []

    async def fake_crawl_review_batch(target_url, fetch_count, start_offset=0, concurrency=None):
        seen_offsets.append(start_offset)
        rows = [
            {
                "author": f"user-{index}",
                "content": f"offset-{start_offset + index}",
                "rating_stars": 5,
                "publish_time": "2024-01-01",
            }
            for index in range(fetch_count)
        ]
        return CrawlBatchResult(
            rows=rows,
            requested_count=fetch_count,
            start_offset=start_offset,
            next_start_offset=start_offset + 40,
            page_count=2,
            successful_pages=2,
            failed_pages=0,
            exhausted=False,
        )

    async def fake_fetch_movie_profile(_):
        return {"title": "续爬电影", "poster_url": None, "rating": 8.6}

    monkeypatch.setattr(spider_service._engine, "crawl_review_batch", fake_crawl_review_batch)
    monkeypatch.setattr(spider_service._engine, "fetch_movie_profile", fake_fetch_movie_profile)

    asyncio.run(spider_service._run_task(task_id))

    assert seen_offsets == [40]

    async def _load_movie():
        async with AsyncSessionLocal() as session:
            return await session.get(Movie, movie_id)

    movie = asyncio.run(_load_movie())
    assert movie is not None
    assert movie.next_comment_start == 80
    assert movie.review_count == 80


def test_large_request_auto_resumes_after_partial_failure(monkeypatch):
    _seed_auth()

    create_response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 120},
    )
    task_id = create_response.json()["data"]["task_id"]
    offsets = []

    async def fake_crawl_review_batch(target_url, fetch_count, start_offset=0, concurrency=None):
        offsets.append(start_offset)
        rows = [
            {
                "author": f"user-{start_offset + index}",
                "content": f"评论-{start_offset + index}",
                "rating_stars": 4,
                "publish_time": "2024-02-01",
            }
            for index in range(60)
        ]
        if start_offset == 0:
            return CrawlBatchResult(
                rows=rows,
                requested_count=fetch_count,
                start_offset=start_offset,
                next_start_offset=60,
                page_count=5,
                successful_pages=3,
                failed_pages=2,
                exhausted=False,
            )
        return CrawlBatchResult(
            rows=rows,
            requested_count=fetch_count,
            start_offset=start_offset,
            next_start_offset=120,
            page_count=3,
            successful_pages=3,
            failed_pages=0,
            exhausted=False,
        )

    async def fake_fetch_movie_profile(_):
        return {"title": "肖申克的救赎", "poster_url": None, "rating": 9.7}

    monkeypatch.setattr(spider_service._engine, "crawl_review_batch", fake_crawl_review_batch)
    monkeypatch.setattr(spider_service._engine, "fetch_movie_profile", fake_fetch_movie_profile)

    asyncio.run(spider_service._run_task(task_id))

    assert offsets == [0, 60]

    status_response = client.get(f"/api/v1/spider/tasks/{task_id}")
    status_body = status_response.json()
    assert status_body["data"]["status"] == "success"
    assert status_body["data"]["phase"] == "finished"
    assert status_body["data"]["processed_reviews"] == 120
    assert status_body["data"]["inserted_count"] == 120
    assert status_body["data"]["failed_reviews"] == 2
    assert status_body["data"]["failed_count"] == 2
    assert status_body["data"]["progress_percent"] == 100
    assert status_body["data"]["status_text"].startswith("抓取完成")

    with client.stream("GET", f"/api/v1/spider/tasks/{task_id}/events?max_events=20") as response:
        payload = "".join(response.iter_text())
    assert response.status_code == 200
    assert '"progress_percent": 100' in payload.lower()
    assert '"failed_count": 2' in payload.lower()
    assert '"status_text"' in payload.lower()


def test_status_endpoint_returns_recovery_fields_when_task_active():
    _seed_auth()

    async def _seed():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1234567",
                title="恢复模式电影",
                poster_url=None,
                rating=8.5,
                review_count=40,
                spider_status="running",
                next_comment_start=40,
            )
            session.add(movie)
            await session.flush()
            task = Task(
                task_uuid="recovery-task-uuid",
                movie_id=movie.id,
                task_type="spider",
                status="running",
                target_url="https://movie.douban.com/subject/1234567/",
                fetch_count=100,
                queued_reviews=100,
                processed_reviews=40,
                failed_reviews=2,
                resumed=True,
                recovery_mode=True,
                message="批次仍未推进，切换为单页低速恢复模式",
            )
            session.add(task)
            await session.commit()
            return task.task_uuid, movie.id

    task_id, movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/spider/tasks/{task_id}")
    body = response.json()

    assert response.status_code == 200
    assert body["data"]["task_id"] == task_id
    assert body["data"]["movie_id"] == movie_id
    assert body["data"]["resumed"] is True
    assert body["data"]["recovery_mode"] is True
    assert body["data"]["progress_percent"] == 40
    assert body["data"]["status_text"].startswith("低速恢复中")


def test_write_reviews_deduplicates_by_fingerprint():
    async def _exercise():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1444444",
                title="去重电影",
                poster_url=None,
                rating=8.0,
                review_count=0,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            inserted = await spider_service._write_reviews(
                session,
                movie,
                [
                    {
                        "author": "同一用户",
                        "content": "重复评论",
                        "rating_stars": 5,
                        "useful_count": 10,
                        "publish_time": "2024-01-01",
                        "publish_datetime": "2024-01-01T08:00:00",
                        "publish_time_raw": "2024-01-01 08:00:00",
                    },
                    {
                        "author": "同一用户",
                        "content": "重复评论",
                        "rating_stars": 5,
                        "useful_count": 10,
                        "publish_time": "2024-01-01",
                        "publish_datetime": "2024-01-01T08:00:00",
                        "publish_time_raw": "2024-01-01 08:00:00",
                    },
                    {
                        "author": "另一用户",
                        "content": "不同评论",
                        "rating_stars": 4,
                        "useful_count": 0,
                        "publish_time": "2024-01-01",
                        "publish_datetime": None,
                        "publish_time_raw": "2024-01-01",
                    },
                ],
            )
            await session.commit()
            return movie.id, inserted

    movie_id, inserted = asyncio.run(_exercise())
    assert inserted == 2

    response = client.get(f"/api/v1/movies/{movie_id}/reviews?page=1&size=20")
    body = response.json()
    assert body["data"]["pagination"]["total"] == 2


def test_guest_review_write_keeps_source_traceability():
    async def _exercise():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1333333",
                title="免登录来源电影",
                poster_url=None,
                rating=8.4,
                review_count=0,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            inserted = await guest_spider_service._write_reviews(
                session,
                movie,
                [
                    {
                        "author": "guest-user",
                        "content": "公开短评",
                        "rating_stars": 4,
                        "useful_count": 6,
                        "publish_time": "2024-02-01",
                        "publish_datetime": "2024-02-01T09:10:11",
                        "publish_time_raw": "2024-02-01 09:10:11",
                        "crawler_source": "guest_tunnel",
                        "comment_bucket": "h",
                    }
                ],
            )
            await session.commit()
            review = await session.scalar(select(Review).where(Review.movie_id == movie.id))
            return inserted, review

    inserted, review = asyncio.run(_exercise())

    assert inserted == 1
    assert review is not None
    assert review.crawler_source == "guest_tunnel"
    assert review.comment_bucket == "h"


def test_write_reviews_deduplicates_full_datetime_against_legacy_date_only_row():
    async def _exercise():
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="1555555",
                title="兼容去重电影",
                poster_url=None,
                rating=8.3,
                review_count=1,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add(
                Review(
                    movie_id=movie.id,
                    author="历史用户",
                    content="同一条评论",
                    rating_stars=5,
                    useful_count=1,
                    publish_time=datetime(2024, 1, 1).date(),
                    publish_datetime=None,
                    publish_time_raw="2024-01-01",
                )
            )
            await session.flush()
            inserted = await spider_service._write_reviews(
                session,
                movie,
                [
                    {
                        "author": "历史用户",
                        "content": "同一条评论",
                        "rating_stars": 5,
                        "useful_count": 8,
                        "publish_time": "2024-01-01",
                        "publish_datetime": "2024-01-01T08:00:00",
                        "publish_time_raw": "2024-01-01 08:00:00",
                    }
                ],
            )
            await session.commit()
            total = await session.scalar(select(func.count(Review.id)).where(Review.movie_id == movie.id))
            return inserted, total

    inserted, total = asyncio.run(_exercise())

    assert inserted == 0
    assert total == 1


def test_run_task_completes_when_remote_target_reached_but_one_review_is_deduplicated(monkeypatch):
    _seed_auth()

    create_response = client.post(
        "/api/v1/spider/tasks",
        json={"target_url": "https://movie.douban.com/subject/1292052/", "fetch_count": 100},
    )
    task_id = create_response.json()["data"]["task_id"]

    async def fake_crawl_review_batch(target_url, fetch_count, start_offset=0, concurrency=None):
        rows = [
            {
                "author": f"user-{index}",
                "content": f"评论-{index}",
                "rating_stars": 4,
                "publish_time": "2024-02-01",
                "publish_datetime": f"2024-02-01T08:{index:02d}:00",
                "publish_time_raw": f"2024-02-01 08:{index:02d}:00",
            }
            for index in range(start_offset, start_offset + fetch_count)
        ]
        if start_offset == 80 and rows:
            rows[-1] = rows[0]
        return CrawlBatchResult(
            rows=rows,
            requested_count=fetch_count,
            start_offset=start_offset,
            next_start_offset=start_offset + fetch_count,
            page_count=max(1, fetch_count // 20),
            successful_pages=max(1, fetch_count // 20),
            failed_pages=0,
            exhausted=False,
        )

    async def fake_fetch_movie_profile(_):
        return {"title": "肖申克的救赎", "poster_url": None, "rating": 9.7}

    monkeypatch.setattr(spider_service._engine, "crawl_review_batch", fake_crawl_review_batch)
    monkeypatch.setattr(spider_service._engine, "fetch_movie_profile", fake_fetch_movie_profile)

    asyncio.run(spider_service._run_task(task_id))

    status_response = client.get(f"/api/v1/spider/tasks/{task_id}")
    body = status_response.json()

    assert status_response.status_code == 200
    assert body["data"]["status"] == "success"
    assert body["data"]["phase"] == "finished"
    assert body["data"]["processed_reviews"] == 99
    assert body["data"]["next_start_offset"] == 100
    assert "跳过 1 条重复或无效评论" in body["data"]["message"]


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
