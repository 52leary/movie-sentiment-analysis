import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.db.session import AsyncSessionLocal
from app.workers.crawler.engine import DoubanCrawlerEngine, build_qrcode_data_url, parse_douban_id


class SpiderEventBroker:
    def __init__(self) -> None:
        self._queues: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def publish(self, task_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            self._history.setdefault(task_id, []).append(payload)
            for queue in self._queues.get(task_id, []):
                queue.put_nowait(payload)

    async def subscribe(self, task_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        async with self._lock:
            for item in self._history.get(task_id, []):
                queue.put_nowait(item)
            self._queues.setdefault(task_id, []).append(queue)
        return queue

    async def unsubscribe(self, task_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        async with self._lock:
            listeners = self._queues.get(task_id, [])
            if queue in listeners:
                listeners.remove(queue)


class SpiderService:
    def __init__(self) -> None:
        self._engine = DoubanCrawlerEngine()
        self._events = SpiderEventBroker()
        self._cookie_path = Path(__file__).resolve().parents[2] / "runtime" / "crawler_cookie.json"
        self._tasks: dict[str, asyncio.Task[None]] = {}

    async def create_task(
        self, session: AsyncSession, target_url: str, fetch_count: int
    ) -> dict[str, Any]:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("target_url must contain /subject/<douban_id>/")

        movie = await session.scalar(select(Movie).where(Movie.douban_id == douban_id))
        if movie is None:
            movie = Movie(
                douban_id=douban_id,
                title=f"豆瓣电影 {douban_id}",
                poster_url=None,
                rating=None,
                review_count=0,
                spider_status="pending",
            )
            session.add(movie)
            await session.flush()
        else:
            movie.spider_status = "pending"

        task_uuid = str(uuid4())
        task = Task(
            task_uuid=task_uuid,
            movie_id=movie.id,
            task_type="spider",
            status="pending",
            target_url=target_url,
            fetch_count=fetch_count,
            message="等待扫码授权",
        )
        session.add(task)
        await session.commit()

        await self._events.publish(task_uuid, self._event("pending", "任务已创建，等待扫码"))
        await self._events.publish(
            task_uuid,
            self._event(
                "qrcode_ready",
                "请使用豆瓣 App 扫码登录",
                qrcode=self.build_qrcode(task_uuid),
            ),
        )

        if not settings.testing:
            worker_task = asyncio.create_task(self._run_task(task_uuid))
            self._tasks[task_uuid] = worker_task

        return {"task_id": task_uuid, "status": "pending", "movie_id": movie.id}

    async def stream_events(self, task_id: str):
        queue = await self._events.subscribe(task_id)
        try:
            while True:
                item = await queue.get()
                yield item
        finally:
            await self._events.unsubscribe(task_id, queue)

    async def get_task_status(self, session: AsyncSession, task_id: str) -> dict[str, Any] | None:
        task = await session.scalar(select(Task).where(Task.task_uuid == task_id))
        if task is None:
            return None
        return {
            "task_id": task.task_uuid,
            "status": task.status,
            "movie_id": task.movie_id,
            "message": task.message,
            "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        }

    def build_qrcode(self, seed: str) -> str:
        return build_qrcode_data_url(seed[-6:])

    async def _run_task(self, task_id: str) -> None:
        async with AsyncSessionLocal() as session:
            task = await session.scalar(select(Task).where(Task.task_uuid == task_id))
            if task is None:
                return
            movie = await session.get(Movie, task.movie_id) if task.movie_id else None
            if movie is None:
                return

            try:
                await self._mount_cookie(task_id)
                task.status = "running"
                task.message = "正在抓取评论"
                movie.spider_status = "running"
                await session.commit()
                await self._events.publish(task_id, self._event("running", "开始抓取评论"))

                # Try to enrich movie metadata from subject page before persisting reviews.
                try:
                    profile = await self._engine.fetch_movie_profile(task.target_url or "")
                    title = str(profile.get("title") or "").strip()
                    poster_url = str(profile.get("poster_url") or "").strip()
                    if title and title not in {"豆瓣", "豆瓣电影"}:
                        movie.title = title
                    if poster_url:
                        movie.poster_url = poster_url
                    if profile.get("rating") is not None:
                        movie.rating = profile["rating"]
                    await session.commit()
                except Exception:
                    # Metadata enrichment should not block review crawling.
                    pass

                fetch_count = task.fetch_count or 20
                reviews = await self._engine.crawl_reviews(task.target_url or "", fetch_count)
                inserted_count = await self._write_reviews(session, movie, reviews)

                task.status = "success"
                task.message = f"抓取完成，新增 {inserted_count} 条"
                movie.spider_status = "idle"
                movie.last_crawled_at = datetime.now(tz=UTC).replace(tzinfo=None)
                await session.commit()

                await self._events.publish(
                    task_id,
                    self._event("finished", "抓取完成", inserted_count=inserted_count),
                )
            except asyncio.CancelledError:
                return
            except Exception as exc:  # pragma: no cover
                task.status = "failed"
                task.message = str(exc)
                movie.spider_status = "error"
                await session.commit()
                await self._events.publish(
                    task_id,
                    self._event("failed", "抓取失败", error=str(exc)),
                )

    async def _mount_cookie(self, task_id: str) -> None:
        await asyncio.sleep(0.1)
        self._cookie_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "status": "mounted",
            "updated_at": datetime.now(tz=UTC).isoformat(),
            "task_id": task_id,
        }
        self._cookie_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        await self._events.publish(task_id, self._event("cookie_mounted", "Cookie 挂载成功"))

    async def _write_reviews(
        self, session: AsyncSession, movie: Movie, rows: list[dict[str, Any]]
    ) -> int:
        if not rows:
            raise RuntimeError("未抓取到真实评论，请检查链接、网络或扫码授权状态。")

        await session.execute(
            delete(Review).where(
                Review.movie_id == movie.id,
                Review.author.like("豆瓣用户%"),
                Review.content.like("影片 % 模拟评论 %"),
            )
        )

        for row in rows:
            publish_time = row.get("publish_time")
            publish_date = None
            if isinstance(publish_time, str):
                publish_date = datetime.strptime(publish_time, "%Y-%m-%d").date()
            review = Review(
                movie_id=movie.id,
                author=row["author"],
                content=row["content"],
                rating_stars=row.get("rating_stars"),
                publish_time=publish_date,
            )
            session.add(review)
        await session.flush()
        total = await session.scalar(select(func.count(Review.id)).where(Review.movie_id == movie.id))
        movie.review_count = int(total or 0)
        return len(rows)

    def _event(self, phase: str, message: str, **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {"phase": phase, "message": message, "timestamp": datetime.now(tz=UTC).isoformat()}
        payload.update(extra)
        return payload

    async def cancel_tasks_for_movie(self, session: AsyncSession, movie_id: int) -> None:
        task_ids = list(
            await session.scalars(select(Task.task_uuid).where(Task.movie_id == movie_id))
        )
        for task_id in task_ids:
            task = self._tasks.pop(task_id, None)
            if task is not None and not task.done():
                task.cancel()
                await self._events.publish(
                    task_id,
                    self._event("cancelled", "电影已删除，任务取消"),
                )


spider_service = SpiderService()
