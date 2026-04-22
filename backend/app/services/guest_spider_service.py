import asyncio
import json
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.utils.datetime import serialize_system_datetime
from app.workers.crawler.engine import parse_douban_id
from app.workers.crawler.guest_engine import (
    GUEST_BUCKETS,
    GuestTunnelCrawlerEngine,
)


ACTIVE_GUEST_STATUSES = {"pending", "running"}
GUEST_TASK_CHANNEL = "guest_tunnel"
GUEST_TASK_STRATEGY = "proxy_guest_fixed_v1"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
logger = logging.getLogger(__name__)


class GuestSpiderEventBroker:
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


class GuestSpiderService:
    def __init__(self) -> None:
        self._engine = GuestTunnelCrawlerEngine()
        self._events = GuestSpiderEventBroker()
        self._tasks: dict[str, asyncio.Task[None]] = {}

    async def recover_stale_tasks(self, session: AsyncSession, movie_id: int | None = None) -> int:
        stale_timeout_seconds = max(60, int(settings.spider_task_stale_timeout_seconds))
        stale_before = self._naive_utcnow() - timedelta(seconds=stale_timeout_seconds)
        query = (
            select(Task)
            .where(
                Task.task_type == "spider",
                Task.task_channel == GUEST_TASK_CHANNEL,
                Task.status.in_(ACTIVE_GUEST_STATUSES),
                Task.updated_at < stale_before,
            )
            .order_by(Task.created_at.asc(), Task.id.asc())
        )
        if movie_id is not None:
            query = query.where(Task.movie_id == movie_id)

        stale_tasks = list(await session.scalars(query))
        if not stale_tasks:
            return 0

        recovered_at = self._naive_utcnow()
        for task in stale_tasks:
            runtime_task = self._tasks.pop(task.task_uuid, None)
            if runtime_task is not None and not runtime_task.done():
                runtime_task.cancel()
            task.status = "failed"
            task.finished_at = task.finished_at or recovered_at
            task.message = f"免登录任务超过 {stale_timeout_seconds}s 未推进，已标记失败"

        await session.commit()

        for task in stale_tasks:
            await self._events.publish(
                task.task_uuid,
                self._task_event_payload(task, phase="failed", message="免登录抓取失败"),
            )

        return len(stale_tasks)

    async def create_task(self, session: AsyncSession, target_url: str) -> dict[str, Any]:
        await self.recover_stale_tasks(session)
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
                spider_status="idle",
                next_comment_start=0,
            )
            try:
                profile = await self._engine.fetch_movie_profile(target_url)
            except Exception as exc:
                logger.warning("guest prefetch movie profile failed for %s: %s", target_url, exc)
                profile = {}
            self._apply_movie_profile(movie, profile)
            session.add(movie)
            await session.flush()

        active_task = await self._get_active_task(session, movie.id)
        if active_task is not None:
            return self._serialize_task(active_task)

        task_uuid = f"guest-{uuid4()}"
        task = Task(
            task_uuid=task_uuid,
            movie_id=movie.id,
            task_type="spider",
            task_channel=GUEST_TASK_CHANNEL,
            status="pending",
            strategy=GUEST_TASK_STRATEGY,
            target_url=target_url,
            fetch_count=self._target_count(),
            queued_reviews=self._target_count(),
            processed_reviews=0,
            inserted_reviews=0,
            failed_pages=0,
            bucket_progress_json=json.dumps(self._initial_bucket_progress(), ensure_ascii=False),
            message="免登录任务已创建，等待执行",
        )
        session.add(task)
        await session.commit()

        await self._events.publish(
            task_uuid,
            self._task_event_payload(task, phase="pending", message="免登录任务已创建，等待执行"),
        )

        if not settings.testing:
            runtime_task = asyncio.create_task(self._run_task(task_uuid))
            self._tasks[task_uuid] = runtime_task

        return self._serialize_task(task)

    async def get_task_status(self, session: AsyncSession, task_id: str) -> dict[str, Any] | None:
        await self.recover_stale_tasks(session)
        task = await session.scalar(
            select(Task).where(
                Task.task_uuid == task_id,
                Task.task_type == "spider",
                Task.task_channel == GUEST_TASK_CHANNEL,
            )
        )
        if task is None:
            return None
        return self._serialize_task(task)

    async def stream_events(self, task_id: str):
        queue = await self._events.subscribe(task_id)
        try:
            while True:
                item = await queue.get()
                yield item
        finally:
            await self._events.unsubscribe(task_id, queue)

    async def cancel_tasks_for_movie(self, session: AsyncSession, movie_id: int) -> None:
        task_ids = list(
            await session.scalars(
                select(Task.task_uuid).where(
                    Task.movie_id == movie_id,
                    Task.task_channel == GUEST_TASK_CHANNEL,
                )
            )
        )
        for task_id in task_ids:
            runtime_task = self._tasks.pop(task_id, None)
            if runtime_task is not None and not runtime_task.done():
                runtime_task.cancel()
                await self._events.publish(
                    task_id,
                    {
                        "task_id": task_id,
                        "phase": "cancelled",
                        "status": "cancelled",
                        "message": "电影已删除，免登录任务取消",
                        "status_text": "免登录任务已取消",
                        "timestamp": serialize_system_datetime(datetime.now(tz=UTC)),
                    },
                )

    async def _run_task(self, task_id: str) -> None:
        async with AsyncSessionLocal() as session:
            task = await session.scalar(
                select(Task).where(Task.task_uuid == task_id, Task.task_channel == GUEST_TASK_CHANNEL)
            )
            if task is None:
                return
            movie = await session.get(Movie, task.movie_id) if task.movie_id else None
            if movie is None:
                return

            try:
                task.status = "running"
                task.started_at = task.started_at or self._naive_utcnow()
                task.finished_at = None
                task.message = "正在抓取免登录评论"
                await session.commit()

                await self._events.publish(
                    task_id,
                    self._task_event_payload(task, phase="running", message="开始抓取免登录评论"),
                )

                target_url = task.target_url or f"https://movie.douban.com/subject/{movie.douban_id}/"
                result = await self._engine.crawl_fixed_guest_batch(target_url)
                if not result.rows:
                    raise RuntimeError("免登录代理链路未抓到任何评论，当前环境可能已被豆瓣要求登录或拦截。")

                inserted_count = await self._write_reviews(session, movie, result.rows)
                self._apply_movie_profile(movie, result.movie_profile)
                movie.last_crawled_at = self._naive_utcnow()

                skipped_count = max(int(result.processed_reviews) - inserted_count, 0)
                task.status = "success"
                task.processed_reviews = int(result.processed_reviews)
                task.inserted_reviews = int(inserted_count)
                task.failed_pages = int(result.failed_pages)
                task.bucket_progress_json = json.dumps(result.bucket_progress, ensure_ascii=False)
                task.finished_at = self._naive_utcnow()
                task.message = f"免登录抓取完成，新增 {inserted_count} 条评论"
                if skipped_count > 0:
                    task.message += f"，跳过 {skipped_count} 条重复或无效评论"
                await session.commit()

                await self._events.publish(
                    task_id,
                    self._task_event_payload(task, phase="finished", message="免登录抓取完成"),
                )
            except asyncio.CancelledError:
                task.status = "cancelled"
                task.finished_at = self._naive_utcnow()
                task.message = "免登录任务已取消或中断"
                await session.commit()
                await self._events.publish(
                    task_id,
                    self._task_event_payload(task, phase="cancelled", message="免登录任务已取消"),
                )
                raise
            except Exception as exc:  # pragma: no cover
                task.status = "failed"
                task.finished_at = self._naive_utcnow()
                task.message = str(exc)
                await session.commit()
                await self._events.publish(
                    task_id,
                    self._task_event_payload(task, phase="failed", message="免登录抓取失败", error=str(exc)),
                )
            finally:
                self._tasks.pop(task_id, None)

    async def _get_active_task(self, session: AsyncSession, movie_id: int) -> Task | None:
        return await session.scalar(
            select(Task)
            .where(
                Task.movie_id == movie_id,
                Task.task_type == "spider",
                Task.task_channel == GUEST_TASK_CHANNEL,
                Task.status.in_(ACTIVE_GUEST_STATUSES),
            )
            .order_by(Task.created_at.desc(), Task.id.desc())
        )

    async def _write_reviews(self, session: AsyncSession, movie: Movie, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0

        existing_rows = await session.execute(
            select(
                Review.author,
                Review.content,
                Review.publish_time,
                Review.publish_datetime,
                Review.rating_stars,
            ).where(Review.movie_id == movie.id)
        )
        existing_review_rows = existing_rows.all()
        exact_seen = {
            self._review_fingerprint(
                movie.id,
                author,
                content,
                publish_time,
                publish_datetime,
                rating_stars,
            )
            for author, content, publish_time, publish_datetime, rating_stars in existing_review_rows
        }
        date_compat_seen = {
            self._review_date_compat_fingerprint(movie.id, author, content, publish_time, rating_stars)
            for author, content, publish_time, publish_datetime, rating_stars in existing_review_rows
            if publish_time is not None
        }
        legacy_missing_time_seen = {
            self._review_date_compat_fingerprint(movie.id, author, content, publish_time, rating_stars)
            for author, content, publish_time, publish_datetime, rating_stars in existing_review_rows
            if publish_datetime is None and publish_time is not None
        }

        inserted = 0
        for row in rows:
            publish_date = self._parse_publish_date(row.get("publish_time"))
            publish_datetime = self._parse_publish_datetime(row.get("publish_datetime"))
            fingerprint = self._review_fingerprint(
                movie.id,
                row.get("author"),
                row.get("content"),
                publish_date,
                publish_datetime,
                row.get("rating_stars"),
            )
            date_fingerprint = self._review_date_compat_fingerprint(
                movie.id,
                row.get("author"),
                row.get("content"),
                publish_date,
                row.get("rating_stars"),
            )
            if fingerprint in exact_seen:
                continue
            if publish_datetime is None and date_fingerprint is not None and date_fingerprint in date_compat_seen:
                continue
            if publish_datetime is not None and date_fingerprint is not None and date_fingerprint in legacy_missing_time_seen:
                continue

            exact_seen.add(fingerprint)
            if date_fingerprint is not None:
                date_compat_seen.add(date_fingerprint)

            session.add(
                Review(
                    movie_id=movie.id,
                    author=str(row.get("author") or "").strip(),
                    content=str(row.get("content") or "").strip(),
                    rating_stars=row.get("rating_stars"),
                    useful_count=max(0, int(row.get("useful_count") or 0)),
                    publish_time=publish_date,
                    publish_datetime=publish_datetime,
                    publish_time_raw=str(row.get("publish_time_raw") or "").strip() or None,
                    crawler_source=str(row.get("crawler_source") or GUEST_TASK_CHANNEL),
                    comment_bucket=str(row.get("comment_bucket") or "").strip() or None,
                )
            )
            if publish_datetime is None and date_fingerprint is not None:
                legacy_missing_time_seen.add(date_fingerprint)
            inserted += 1

        await session.flush()
        total = await session.scalar(select(func.count(Review.id)).where(Review.movie_id == movie.id))
        movie.review_count = int(total or 0)
        return inserted

    def serialize_task_snapshot(self, task: Task | None) -> dict[str, Any] | None:
        if task is None:
            return None
        return self._serialize_task(task)

    def _serialize_task(self, task: Task) -> dict[str, Any]:
        phase = self._task_phase(task.status)
        target_count = int(task.fetch_count or self._target_count())
        processed_reviews = max(int(task.processed_reviews or 0), 0)
        inserted_count = max(int(task.inserted_reviews or 0), 0)
        failed_pages = max(int(task.failed_pages or 0), 0)
        return {
            "task_id": task.task_uuid,
            "status": str(task.status or "").lower(),
            "phase": phase,
            "movie_id": task.movie_id,
            "task_channel": str(task.task_channel or GUEST_TASK_CHANNEL),
            "strategy": str(task.strategy or GUEST_TASK_STRATEGY),
            "message": task.message,
            "status_text": self._task_status_text(
                phase=phase,
                target_count=target_count,
                processed_reviews=processed_reviews,
                failed_pages=failed_pages,
            ),
            "target_count": target_count,
            "processed_reviews": processed_reviews,
            "inserted_count": inserted_count,
            "failed_pages": failed_pages,
            "progress_percent": self._progress_percent(target_count, processed_reviews, phase),
            "bucket_progress": self._deserialize_bucket_progress(task.bucket_progress_json),
            "started_at": serialize_system_datetime(task.started_at),
            "finished_at": serialize_system_datetime(task.finished_at),
            "updated_at": serialize_system_datetime(task.updated_at or datetime.now(tz=UTC)),
        }

    def _task_event_payload(
        self,
        task: Task,
        *,
        phase: str,
        message: str,
        **extra: Any,
    ) -> dict[str, Any]:
        timestamp = serialize_system_datetime(datetime.now(tz=UTC))
        payload = self._serialize_task(task)
        payload["phase"] = phase
        payload["status"] = str(task.status or phase).lower()
        payload["message"] = message
        payload["status_text"] = self._task_status_text(
            phase=phase,
            target_count=int(task.fetch_count or self._target_count()),
            processed_reviews=max(int(task.processed_reviews or 0), 0),
            failed_pages=max(int(task.failed_pages or 0), 0),
        )
        payload["updated_at"] = timestamp
        payload["timestamp"] = timestamp
        payload.update(extra)
        return payload

    def _initial_bucket_progress(self) -> list[dict[str, Any]]:
        return [
            {
                "code": code,
                "label": label,
                "requested_pages": max(1, int(settings.guest_spider_pages_per_bucket or 5)),
                "finished_pages": 0,
            }
            for code, label in GUEST_BUCKETS
        ]

    def _deserialize_bucket_progress(self, raw_value: str | None) -> list[dict[str, Any]]:
        if not raw_value:
            return self._initial_bucket_progress()
        try:
            parsed = json.loads(raw_value)
        except Exception:
            return self._initial_bucket_progress()
        return parsed if isinstance(parsed, list) else self._initial_bucket_progress()

    def _apply_movie_profile(self, movie: Movie, profile: dict[str, Any] | None) -> None:
        if not profile:
            return
        title = str(profile.get("title") or "").strip()
        poster_url = str(profile.get("poster_url") or "").strip()
        rating = profile.get("rating")
        if title and title not in {"豆瓣", "豆瓣电影"}:
            movie.title = title
        if poster_url:
            movie.poster_url = poster_url
        if rating is not None:
            movie.rating = rating

    def _task_phase(self, status: str | None) -> str:
        normalized = str(status or "pending").lower()
        mapping = {
            "pending": "pending",
            "running": "running",
            "success": "finished",
            "failed": "failed",
            "cancelled": "cancelled",
        }
        return mapping.get(normalized, normalized)

    def _task_status_text(
        self,
        *,
        phase: str,
        target_count: int,
        processed_reviews: int,
        failed_pages: int,
    ) -> str:
        labels = {
            "pending": "免登录等待执行",
            "running": "免登录抓取中",
            "finished": "免登录抓取完成",
            "failed": "免登录抓取失败",
            "cancelled": "免登录任务已取消",
        }
        progress = f"{processed_reviews}/{target_count}" if target_count > 0 else f"{processed_reviews}"
        failed_text = f"，失败页 {failed_pages}" if failed_pages > 0 else ""
        return f"{labels.get(phase, '免登录任务处理中')} {progress}{failed_text}".strip()

    def _progress_percent(self, target_count: int, processed_reviews: int, phase: str) -> int:
        if target_count <= 0:
            return 100 if phase == "finished" else 0
        if phase == "finished":
            return 100
        return max(0, min(100, round((processed_reviews / target_count) * 100)))

    def _target_count(self) -> int:
        return max(1, int(settings.guest_spider_pages_per_bucket or 5)) * 3 * max(
            1, int(settings.guest_spider_page_size or 20)
        )

    def _review_fingerprint(
        self,
        movie_id: int,
        author: Any,
        content: Any,
        publish_time: date | None,
        publish_datetime: datetime | None,
        rating_stars: Any,
    ) -> tuple[int, str, str, str | None, int | None]:
        rating = int(rating_stars) if rating_stars is not None else None
        publish_key = publish_datetime.isoformat(timespec="seconds") if publish_datetime else None
        if publish_key is None and publish_time is not None:
            publish_key = publish_time.isoformat()
        return (
            movie_id,
            str(author or "").strip(),
            str(content or "").strip(),
            publish_key,
            rating,
        )

    def _review_date_compat_fingerprint(
        self,
        movie_id: int,
        author: Any,
        content: Any,
        publish_time: date | None,
        rating_stars: Any,
    ) -> tuple[int, str, str, str, int | None] | None:
        if publish_time is None:
            return None
        rating = int(rating_stars) if rating_stars is not None else None
        return (
            movie_id,
            str(author or "").strip(),
            str(content or "").strip(),
            publish_time.isoformat(),
            rating,
        )

    def _parse_publish_date(self, value: Any) -> date | None:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str) and value:
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
            except ValueError:
                try:
                    return datetime.strptime(value, "%Y-%m-%d").date()
                except ValueError:
                    return None
        return None

    def _parse_publish_datetime(self, value: Any) -> datetime | None:
        if isinstance(value, datetime):
            return self._normalize_storage_datetime(value)
        if isinstance(value, str) and value:
            try:
                return self._normalize_storage_datetime(datetime.fromisoformat(value.replace("Z", "+00:00")))
            except ValueError:
                return None
        return None

    def _normalize_storage_datetime(self, value: datetime) -> datetime:
        if value.tzinfo is not None:
            return value.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
        return value

    def _naive_utcnow(self) -> datetime:
        return datetime.now(tz=UTC).replace(tzinfo=None)


guest_spider_service = GuestSpiderService()
