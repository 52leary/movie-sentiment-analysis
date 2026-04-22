import asyncio
import json
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.utils.datetime import serialize_system_datetime
from app.workers.crawler.engine import AuthBrowserSession, DoubanCrawlerEngine, parse_douban_id


ACTIVE_SPIDER_STATUSES = {"pending", "running"}
ACTIVE_AUTH_STATUSES = {"QRCODE_READY", "WAITING_SCAN"}
FINAL_AUTH_STATUSES = {"AUTHORIZED", "EXPIRED", "INVALID", "FAILED"}
FINAL_SPIDER_PHASES = {"finished", "failed", "cancelled"}
AUTH_TASK_CHANNEL = "auth_cookie"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
logger = logging.getLogger(__name__)


class SpiderAuthRequiredError(Exception):
    def __init__(self, snapshot: dict[str, Any]) -> None:
        self.snapshot = snapshot
        super().__init__("请先扫码登录豆瓣后再开始爬取。")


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
        self._runtime_dir = Path(__file__).resolve().parents[2] / "runtime"
        self._cookie_path = self._runtime_dir / "crawler_cookie.json"
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._auth_sessions: dict[str, dict[str, Any]] = {}
        self._task_batch_size = 80
        self._max_batch_retries = 6
        self._max_recovery_attempts = 8
        self._auth_poll_interval_seconds = 2.0
        self._auth_ready_timeout_seconds = 20.0
        self._auth_session_timeout_seconds = 180.0

    async def recover_stale_tasks(self, session: AsyncSession, movie_id: int | None = None) -> int:
        stale_timeout_seconds = max(60, int(settings.spider_task_stale_timeout_seconds))
        stale_before = self._naive_utcnow() - timedelta(seconds=stale_timeout_seconds)
        query = (
            select(Task)
            .where(
                Task.task_type == "spider",
                or_(Task.task_channel == AUTH_TASK_CHANNEL, Task.task_channel.is_(None)),
                Task.status.in_(ACTIVE_SPIDER_STATUSES),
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
        recovered_ids = {task.task_uuid for task in stale_tasks}
        for task_id in recovered_ids:
            runtime_task = self._tasks.pop(task_id, None)
            if runtime_task is not None and not runtime_task.done():
                runtime_task.cancel()

        movie_ids = {task.movie_id for task in stale_tasks if task.movie_id is not None}
        movies_by_id: dict[int, Movie] = {}
        for stale_movie_id in movie_ids:
            movie = await session.get(Movie, stale_movie_id)
            if movie is not None:
                movie.spider_status = "error"
                movies_by_id[stale_movie_id] = movie

        for task in stale_tasks:
            task.status = "failed"
            task.finished_at = task.finished_at or recovered_at
            task.message = f"stale spider task recovered after {stale_timeout_seconds}s without progress"

        await session.commit()

        for task in stale_tasks:
            movie = movies_by_id.get(task.movie_id) if task.movie_id is not None else None
            await self._events.publish(
                task.task_uuid,
                self._task_event_payload(
                    task,
                    movie,
                    phase="failed",
                    message="抓取失败",
                    error=task.message,
                ),
            )

        logger.warning(
            "recovered %s stale spider tasks for movies %s",
            len(stale_tasks),
            sorted(movie_ids),
        )
        return len(stale_tasks)

    async def create_task(
        self,
        session: AsyncSession,
        target_url: str,
        fetch_count: int,
    ) -> dict[str, Any]:
        await self.recover_stale_tasks(session)
        await self.ensure_auth_ready()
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
                next_comment_start=0,
            )
            session.add(movie)
            await session.flush()
        return await self._create_or_merge_task(
            session=session,
            movie=movie,
            target_url=target_url,
            fetch_count=fetch_count,
            trigger="create",
        )

    async def append_task(
        self,
        session: AsyncSession,
        movie_id: int,
        fetch_count: int,
    ) -> dict[str, Any]:
        await self.recover_stale_tasks(session, movie_id)
        await self.ensure_auth_ready()
        movie = await session.get(Movie, movie_id)
        if movie is None:
            raise LookupError("movie not found")
        target_url = self._build_target_url(movie.douban_id)
        return await self._create_or_merge_task(
            session=session,
            movie=movie,
            target_url=target_url,
            fetch_count=fetch_count,
            trigger="append",
        )

    async def retry_task(
        self,
        session: AsyncSession,
        task_id: str,
    ) -> dict[str, Any]:
        await self.recover_stale_tasks(session)
        await self.ensure_auth_ready()

        task = await session.scalar(
            select(Task).where(
                Task.task_uuid == task_id,
                Task.task_type == "spider",
                or_(Task.task_channel == AUTH_TASK_CHANNEL, Task.task_channel.is_(None)),
            )
        )
        if task is None:
            raise LookupError("task not found")
        if str(task.status or "").lower() not in {"failed", "cancelled"}:
            raise ValueError("only failed or cancelled spider tasks can be retried")

        movie = await session.get(Movie, task.movie_id) if task.movie_id else None
        if movie is None:
            raise LookupError("movie not found")

        remaining_count = max(int(task.fetch_count or 0) - int(task.processed_reviews or 0), 0)
        if remaining_count <= 0:
            raise ValueError("task has no remaining reviews to retry")

        target_url = task.target_url or self._build_target_url(movie.douban_id)
        return await self._create_or_merge_task(
            session=session,
            movie=movie,
            target_url=target_url,
            fetch_count=remaining_count,
            trigger="retry",
        )

    async def _create_or_merge_task(
        self,
        session: AsyncSession,
        movie: Movie,
        target_url: str,
        fetch_count: int,
        trigger: str,
    ) -> dict[str, Any]:
        active_task = await self._get_active_task(session, movie.id)
        if active_task is not None:
            active_task.fetch_count = int(active_task.fetch_count or 0) + fetch_count
            active_task.queued_reviews = int(active_task.fetch_count or 0)
            active_task.message = (
                f"已合并新的{fetch_count}条抓取目标，当前总目标 {active_task.fetch_count} 条"
            )
            movie.spider_status = active_task.status
            await session.commit()
            await self._events.publish(
                active_task.task_uuid,
                self._task_event_payload(
                    active_task,
                    movie,
                    phase=self._task_phase(active_task.status),
                    message=active_task.message,
                    merged=True,
                ),
            )
            return self._serialize_task(active_task, movie, merged=True)

        movie.spider_status = "pending"
        resumed = bool(movie.next_comment_start)
        task_uuid = str(uuid4())
        task = Task(
            task_uuid=task_uuid,
            movie_id=movie.id,
            task_type="spider",
            task_channel=AUTH_TASK_CHANNEL,
            status="pending",
            strategy="auth_cookie_incremental_v1",
            target_url=target_url,
            fetch_count=fetch_count,
            queued_reviews=fetch_count,
            processed_reviews=0,
            inserted_reviews=0,
            failed_reviews=0,
            resumed=resumed,
            recovery_mode=False,
            message="任务已创建，等待执行",
        )
        session.add(task)
        await session.commit()

        await self._events.publish(
            task_uuid,
            self._task_event_payload(task, movie, phase="pending", message="任务已创建，等待执行"),
        )

        if not settings.testing:
            worker_task = asyncio.create_task(self._run_task(task_uuid))
            self._tasks[task_uuid] = worker_task

        return self._serialize_task(task, movie, merged=False)

    async def stream_events(self, task_id: str):
        queue = await self._events.subscribe(task_id)
        try:
            while True:
                item = await queue.get()
                yield item
        finally:
            await self._events.unsubscribe(task_id, queue)

    async def get_task_status(self, session: AsyncSession, task_id: str) -> dict[str, Any] | None:
        await self.recover_stale_tasks(session)
        task = await session.scalar(
            select(Task).where(
                Task.task_uuid == task_id,
                or_(Task.task_channel == AUTH_TASK_CHANNEL, Task.task_channel.is_(None)),
            )
        )
        if task is None:
            return None
        movie = await session.get(Movie, task.movie_id) if task.movie_id else None
        return self._serialize_task(task, movie, merged=False)

    async def create_auth_session(self) -> dict[str, Any]:
        active_session = self._get_latest_auth_session(include_final=False)
        if active_session is not None:
            return self._serialize_auth_session(active_session)

        session_id = str(uuid4())
        ready_event = asyncio.Event()
        snapshot: dict[str, Any] = {
            "session_id": session_id,
            "status": "IDLE",
            "message": "正在启动豆瓣扫码登录会话",
            "qrcode": "",
            "created_at": datetime.now(tz=UTC).isoformat(),
            "updated_at": datetime.now(tz=UTC).isoformat(),
            "validated_at": None,
            "_ready_event": ready_event,
            "_runtime": None,
        }
        self._auth_sessions[session_id] = snapshot
        asyncio.create_task(self._run_auth_session(session_id))

        try:
            await asyncio.wait_for(ready_event.wait(), timeout=self._auth_ready_timeout_seconds)
        except TimeoutError:
            pass
        return self._serialize_auth_session(self._auth_sessions[session_id])

    async def get_auth_session(self, session_id: str) -> dict[str, Any] | None:
        snapshot = self._auth_sessions.get(session_id)
        if snapshot is None:
            return None
        return self._serialize_auth_session(snapshot)

    async def get_auth_status(self, force_refresh: bool = False) -> dict[str, Any]:
        active_session = self._get_latest_auth_session(include_final=True)
        payload = self._read_cookie_payload()
        if payload is None:
            if active_session is not None:
                return self._serialize_auth_session(active_session)
            return self._auth_payload(
                status="INVALID",
                message="未检测到可用豆瓣登录态，请先扫码登录。",
                qrcode="",
                validated_at=None,
                updated_at=None,
            )

        cookies = payload.get("cookies") if isinstance(payload, dict) else None
        updated_at = payload.get("updated_at") if isinstance(payload, dict) else None
        validated_at = payload.get("validated_at") if isinstance(payload, dict) else None

        if settings.testing:
            status = str(payload.get("auth_status") or "INVALID").upper()
            message = str(payload.get("message") or self._default_auth_message(status))
            if status != "AUTHORIZED" and active_session is not None:
                return self._serialize_auth_session(active_session)
            return self._auth_payload(
                status=status if status in FINAL_AUTH_STATUSES else "INVALID",
                message=message,
                qrcode="",
                validated_at=validated_at,
                updated_at=updated_at,
            )

        try:
            validation = await self._engine.validate_cookies(cookies if isinstance(cookies, list) else [])
        except Exception as exc:
            logger.warning("validate_cookies failed, falling back to FAILED auth status: %s", exc)
            validation = {"status": "FAILED", "message": f"登录态校验失败，请重新扫码。{exc}"}
        status = str(validation.get("status") or "INVALID").upper()
        message = str(validation.get("message") or self._default_auth_message(status))
        logger.info(
            "validate_cookies result: status=%s cookie_count=%s message=%s",
            status,
            len(cookies) if isinstance(cookies, list) else 0,
            message,
        )
        await self._write_cookie_payload(
            cookies=cookies if isinstance(cookies, list) else [],
            auth_status=status,
            message=message,
            updated_at=updated_at,
            preserve_existing=True,
        )
        refreshed = self._read_cookie_payload() or {}
        if status != "AUTHORIZED" and active_session is not None:
            return self._serialize_auth_session(active_session)
        return self._auth_payload(
            status=status,
            message=message,
            qrcode="",
            validated_at=refreshed.get("validated_at"),
            updated_at=refreshed.get("updated_at"),
        )

    async def ensure_auth_ready(self) -> dict[str, Any]:
        snapshot = await self.get_auth_status(force_refresh=True)
        if snapshot.get("status") != "AUTHORIZED":
            raise SpiderAuthRequiredError(snapshot)
        return snapshot

    async def _run_auth_session(self, session_id: str) -> None:
        snapshot = self._auth_sessions.get(session_id)
        if snapshot is None:
            return

        ready_event: asyncio.Event = snapshot["_ready_event"]
        runtime: AuthBrowserSession | None = None
        try:
            runtime = await self._engine.start_auth_session()
            snapshot["_runtime"] = runtime
            ready_message = "二维码已就绪，请使用豆瓣 App 扫码登录。"
            waiting_message = "等待扫码确认，请在豆瓣 App 中完成授权。"
            if runtime.warning:
                ready_message = (
                    "二维码已就绪，但豆瓣提示当前账号或设备需要安全校验，"
                    "请优先在常用设备的豆瓣 App 内完成扫码与确认。"
                )
                waiting_message = (
                    "等待扫码确认；若手机端提示安全校验或短信验证，"
                    "请先在常用设备的豆瓣 App 内完成后再返回。"
                )
            self._update_auth_session(
                session_id,
                status="QRCODE_READY",
                message=ready_message,
                qrcode=runtime.qrcode_data,
            )
            ready_event.set()
            self._update_auth_session(
                session_id,
                status="WAITING_SCAN",
                message=waiting_message,
            )

            started_at = asyncio.get_running_loop().time()
            while True:
                page_state = await self._engine.detect_auth_page_state(runtime.page)
                if page_state == "FAILED":
                    self._update_auth_session(
                        session_id,
                        status="FAILED",
                        message="豆瓣登录页返回异常，请关闭后重试。",
                    )
                    break
                if page_state == "EXPIRED":
                    self._update_auth_session(
                        session_id,
                        status="EXPIRED",
                        message="二维码已失效，请重新获取。",
                    )
                    break

                cookies = await self._engine.extract_context_cookies(runtime.context)
                if cookies:
                    validation = await self._validate_runtime_cookies(cookies)
                    if validation.get("status") == "AUTHORIZED":
                        await self._write_cookie_payload(
                            cookies=cookies,
                            auth_status="AUTHORIZED",
                            message=str(validation.get("message") or "豆瓣登录成功。"),
                        )
                        saved_payload = self._read_cookie_payload() or {}
                        self._update_auth_session(
                            session_id,
                            status="AUTHORIZED",
                            message=str(validation.get("message") or "豆瓣登录成功。"),
                            validated_at=saved_payload.get("validated_at"),
                        )
                        break

                elapsed = asyncio.get_running_loop().time() - started_at
                if elapsed >= self._auth_session_timeout_seconds:
                    self._update_auth_session(
                        session_id,
                        status="EXPIRED",
                        message="二维码等待超时，请重新获取。",
                    )
                    break
                await asyncio.sleep(self._auth_poll_interval_seconds)
        except Exception as exc:
            self._update_auth_session(session_id, status="FAILED", message=str(exc))
        finally:
            if not ready_event.is_set():
                ready_event.set()
            if runtime is not None:
                await self._engine.close_auth_session(runtime)

    async def _run_task(self, task_id: str) -> None:
        async with AsyncSessionLocal() as session:
            task = await session.scalar(
                select(Task).where(
                    Task.task_uuid == task_id,
                    or_(Task.task_channel == AUTH_TASK_CHANNEL, Task.task_channel.is_(None)),
                )
            )
            if task is None:
                return
            movie = await session.get(Movie, task.movie_id) if task.movie_id else None
            if movie is None:
                return

            try:
                auth_snapshot = await self.ensure_auth_ready()
                base_offset = max(int(movie.next_comment_start or 0), 0)
                task.status = "running"
                task.started_at = task.started_at or self._naive_utcnow()
                task.finished_at = None
                task.resumed = bool(base_offset)
                task.recovery_mode = False
                task.message = "正在抓取评论"
                movie.spider_status = "running"
                await session.commit()

                target_url = task.target_url or self._build_target_url(movie.douban_id)
                current_offset = base_offset
                inserted_total = int(task.processed_reviews or 0)
                failed_pages_total = int(task.failed_reviews or 0)
                processed_total = 0
                exhausted_before_target = False

                await self._events.publish(
                    task_id,
                    self._task_event_payload(
                        task,
                        movie,
                        phase="running",
                        message="开始抓取评论",
                        auth_status=auth_snapshot.get("status"),
                    ),
                )

                while True:
                    await session.refresh(task)
                    await session.refresh(movie)

                    target_count = int(task.fetch_count or 0)
                    if processed_total >= target_count:
                        break

                    batch_count = min(self._task_batch_size, target_count - processed_total)
                    batch_result, entered_recovery_mode = await self._crawl_batch_with_retry(
                        task_id=task_id,
                        task=task,
                        movie=movie,
                        target_url=target_url,
                        start_offset=current_offset,
                        fetch_count=batch_count,
                        target_count=target_count,
                        processed_count=processed_total,
                        inserted_count=inserted_total,
                        resumed=bool(base_offset) or current_offset > base_offset,
                    )

                    advanced_offset = batch_result.next_start_offset - current_offset
                    if advanced_offset <= 0:
                        failed_pages_total += max(batch_result.failed_pages, 1)
                        task.failed_reviews = failed_pages_total
                        task.message = f"抓取无法继续推进，停在远端偏移 {current_offset}"
                        await session.commit()
                        raise RuntimeError(task.message)

                    inserted_batch = await self._write_reviews(session, movie, batch_result.rows)
                    processed_total += advanced_offset
                    inserted_total += inserted_batch
                    failed_pages_total += batch_result.failed_pages
                    current_offset = batch_result.next_start_offset

                    movie.next_comment_start = current_offset
                    task.queued_reviews = target_count
                    task.processed_reviews = inserted_total
                    task.inserted_reviews = inserted_total
                    task.failed_reviews = failed_pages_total
                    task.resumed = bool(base_offset)
                    task.recovery_mode = bool(task.recovery_mode or entered_recovery_mode)
                    skipped_total = max(processed_total - inserted_total, 0)
                    task.message = (
                        f"已处理 {min(processed_total, target_count)}/{target_count} 条，"
                        f"入库 {inserted_total} 条"
                    )
                    if skipped_total > 0:
                        task.message += f"，跳过 {skipped_total} 条重复或无效评论"
                    await session.commit()

                    await self._events.publish(
                        task_id,
                        self._task_event_payload(task, movie, phase="running", message="正在抓取评论"),
                    )

                    if batch_result.exhausted and processed_total < target_count:
                        exhausted_before_target = True
                        break

                profile = self._engine.last_movie_profile or {}
                if not profile:
                    try:
                        profile = await self._engine.fetch_movie_profile(target_url)
                    except Exception:
                        profile = {}

                title = str(profile.get("title") or "").strip()
                poster_url = str(profile.get("poster_url") or "").strip()
                if title and title not in {"豆瓣", "豆瓣电影"}:
                    movie.title = title
                if poster_url:
                    movie.poster_url = poster_url
                if profile.get("rating") is not None:
                    movie.rating = profile["rating"]

                skipped_total = max(processed_total - inserted_total, 0)
                task.status = "success"
                if exhausted_before_target:
                    task.message = (
                        f"抓取完成，远端评论不足目标 {target_count} 条，"
                        f"本次推进 {processed_total} 条，新增 {inserted_total} 条"
                    )
                elif skipped_total > 0:
                    task.message = (
                        f"抓取完成，新增 {inserted_total} 条，"
                        f"跳过 {skipped_total} 条重复或无效评论"
                    )
                else:
                    task.message = f"抓取完成，新增 {inserted_total} 条"
                task.finished_at = self._naive_utcnow()
                movie.spider_status = "idle"
                movie.last_crawled_at = self._naive_utcnow()
                await session.commit()

                await self._events.publish(
                    task_id,
                    self._task_event_payload(
                        task,
                        movie,
                        phase="finished",
                        message="抓取完成",
                        auth_status=auth_snapshot.get("status"),
                    ),
                )
            except asyncio.CancelledError:
                task.status = "cancelled"
                task.finished_at = self._naive_utcnow()
                task.message = "抓取任务已取消或中断"
                movie.spider_status = "idle"
                await session.commit()
                await self._events.publish(
                    task_id,
                    self._task_event_payload(
                        task,
                        movie,
                        phase="cancelled",
                        message="任务已取消",
                    ),
                )
                raise
            except Exception as exc:  # pragma: no cover
                task.status = "failed"
                task.finished_at = self._naive_utcnow()
                task.message = str(exc)
                movie.spider_status = "error"
                await session.commit()
                await self._events.publish(
                    task_id,
                    self._task_event_payload(task, movie, phase="failed", message="抓取失败", error=str(exc)),
                )
            finally:
                self._tasks.pop(task_id, None)

    async def _crawl_batch_with_retry(
        self,
        task_id: str,
        task: Task,
        movie: Movie,
        target_url: str,
        start_offset: int,
        fetch_count: int,
        target_count: int,
        processed_count: int,
        inserted_count: int,
        resumed: bool,
    ):
        current_concurrency = self._engine.config.max_concurrency
        last_result = None
        last_error: str | None = None

        for attempt in range(1, self._max_batch_retries + 1):
            try:
                result = await self._engine.crawl_review_batch(
                    target_url=target_url,
                    fetch_count=fetch_count,
                    start_offset=start_offset,
                    concurrency=current_concurrency,
                )
                last_result = result
                if result.next_start_offset > start_offset or result.exhausted:
                    return result, False
                last_error = "crawler batch did not make progress"
            except Exception as exc:  # pragma: no cover
                last_error = str(exc)

            await self._events.publish(
                task_id,
                self._task_event_payload(
                    task,
                    movie,
                    phase="running",
                    message="批次抓取受阻，正在保守重试",
                    retry_attempt=attempt,
                    resumed=True if attempt > 1 else resumed,
                    recovery_mode=False,
                ),
            )
            current_concurrency = max(1, current_concurrency - 1)
            await asyncio.sleep(1.5 * attempt)

        recovery_fetch_count = min(fetch_count, self._engine.config.page_size)
        for recovery_attempt in range(1, self._max_recovery_attempts + 1):
            try:
                result = await self._engine.crawl_review_batch(
                    target_url=target_url,
                    fetch_count=recovery_fetch_count,
                    start_offset=start_offset,
                    concurrency=1,
                )
                last_result = result
                if result.next_start_offset > start_offset or result.exhausted:
                    return result, True
                last_error = "crawler recovery mode did not make progress"
            except Exception as exc:  # pragma: no cover
                last_error = str(exc)

            await self._events.publish(
                task_id,
                self._task_event_payload(
                    task,
                    movie,
                    phase="running",
                    message="批次仍未推进，切换为单页低速恢复模式",
                    retry_attempt=recovery_attempt,
                    resumed=True,
                    recovery_mode=True,
                ),
            )
            await asyncio.sleep(min(4 + recovery_attempt, 12))

        if last_result is not None:
            return last_result, True
        raise RuntimeError(last_error or "crawler batch failed")

    async def _validate_runtime_cookies(self, cookies: list[dict[str, Any]]) -> dict[str, Any]:
        if settings.testing:
            return {
                "status": "AUTHORIZED" if cookies else "INVALID",
                "message": "测试环境下使用伪登录态。",
            }
        return await self._engine.validate_cookies(cookies)

    async def _write_cookie_payload(
        self,
        cookies: list[dict[str, Any]],
        auth_status: str,
        message: str,
        updated_at: str | None = None,
        preserve_existing: bool = False,
    ) -> None:
        self._cookie_path.parent.mkdir(parents=True, exist_ok=True)
        existing = self._read_cookie_payload() if preserve_existing else {}
        payload = existing if isinstance(existing, dict) else {}
        payload.update(
            {
                "cookies": cookies if cookies else payload.get("cookies", []),
                "updated_at": updated_at or payload.get("updated_at") or datetime.now(tz=UTC).isoformat(),
                "validated_at": datetime.now(tz=UTC).isoformat(),
                "auth_status": auth_status,
                "message": message,
            }
        )
        self._cookie_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(
            "saved crawler cookies: count=%s names=%s auth_status=%s",
            len(payload.get("cookies") or []),
            [item.get("name") for item in payload.get("cookies") or [] if isinstance(item, dict)],
            auth_status,
        )

    def _read_cookie_payload(self) -> dict[str, Any] | None:
        if not self._cookie_path.exists():
            return None
        try:
            payload = json.loads(self._cookie_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        return payload if isinstance(payload, dict) else None

    def _get_latest_auth_session(self, include_final: bool) -> dict[str, Any] | None:
        ordered = sorted(
            self._auth_sessions.values(),
            key=lambda item: (item.get("updated_at") or "", item.get("created_at") or ""),
            reverse=True,
        )
        for snapshot in ordered:
            status = str(snapshot.get("status") or "IDLE").upper()
            if include_final or status not in FINAL_AUTH_STATUSES:
                return snapshot
        return None

    def _update_auth_session(
        self,
        session_id: str,
        status: str,
        message: str,
        qrcode: str | None = None,
        validated_at: str | None = None,
    ) -> None:
        snapshot = self._auth_sessions.get(session_id)
        if snapshot is None:
            return
        snapshot["status"] = status
        snapshot["message"] = message
        snapshot["updated_at"] = datetime.now(tz=UTC).isoformat()
        if qrcode is not None:
            snapshot["qrcode"] = qrcode
        if validated_at is not None:
            snapshot["validated_at"] = validated_at

    def _serialize_auth_session(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        return self._auth_payload(
            status=str(snapshot.get("status") or "IDLE").upper(),
            message=str(snapshot.get("message") or self._default_auth_message(str(snapshot.get("status") or "IDLE"))),
            qrcode=str(snapshot.get("qrcode") or ""),
            validated_at=snapshot.get("validated_at"),
            updated_at=snapshot.get("updated_at"),
            session_id=snapshot.get("session_id"),
        )

    def _auth_payload(
        self,
        status: str,
        message: str,
        qrcode: str,
        validated_at: str | None,
        updated_at: str | None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        return {
            "session_id": session_id,
            "status": status,
            "message": message,
            "qrcode": qrcode,
            "validated_at": serialize_system_datetime(validated_at),
            "updated_at": serialize_system_datetime(updated_at),
            "cookie_ready": status == "AUTHORIZED",
        }

    def _default_auth_message(self, status: str) -> str:
        messages = {
            "IDLE": "尚未启动扫码登录。",
            "QRCODE_READY": "二维码已就绪，请扫码。",
            "WAITING_SCAN": "等待扫码确认。",
            "AUTHORIZED": "豆瓣登录态有效。",
            "EXPIRED": "二维码已失效，请重新获取。",
            "INVALID": "当前 cookies 不可用，请重新扫码登录。",
            "FAILED": "扫码认证失败，请稍后重试。",
        }
        return messages.get(str(status or "IDLE").upper(), "扫码认证状态未知。")

    async def _write_reviews(
        self,
        session: AsyncSession,
        movie: Movie,
        rows: list[dict[str, Any]],
    ) -> int:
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
                )
            )
            if publish_datetime is None and date_fingerprint is not None:
                legacy_missing_time_seen.add(date_fingerprint)
            inserted += 1

        await session.flush()
        total = await session.scalar(select(func.count(Review.id)).where(Review.movie_id == movie.id))
        movie.review_count = int(total or 0)
        return inserted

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

    def serialize_task_snapshot(self, task: Task, movie: Movie | None, merged: bool = False, **overrides: Any) -> dict[str, Any]:
        return self._serialize_task(task, movie, merged=merged, **overrides)

    def _serialize_task(
        self,
        task: Task,
        movie: Movie | None,
        merged: bool,
        *,
        phase: str | None = None,
        message: str | None = None,
        resumed: bool | None = None,
        recovery_mode: bool | None = None,
        updated_at: str | None = None,
    ) -> dict[str, Any]:
        target_count = max(int(task.fetch_count or task.queued_reviews or 0), 0)
        inserted_count = max(int(task.processed_reviews or 0), 0)
        inserted_count = max(int(task.inserted_reviews or inserted_count), 0)
        failed_count = max(int(task.failed_reviews or 0), 0)
        resolved_phase = str(phase or self._task_phase(task.status)).lower()
        resolved_resumed = bool(task.resumed if resumed is None else resumed)
        resolved_recovery_mode = bool(task.recovery_mode if recovery_mode is None else recovery_mode)
        updated_value = serialize_system_datetime(updated_at or task.updated_at or datetime.now(tz=UTC))
        payload = {
            "task_id": task.task_uuid,
            "status": str(task.status or "").lower(),
            "phase": resolved_phase,
            "movie_id": task.movie_id,
            "task_channel": str(task.task_channel or AUTH_TASK_CHANNEL),
            "strategy": str(task.strategy or "auth_cookie_incremental_v1"),
            "message": message or task.message,
            "status_text": self._task_status_text(
                phase=resolved_phase,
                target_count=target_count,
                inserted_count=inserted_count,
                failed_count=failed_count,
                resumed=resolved_resumed,
                recovery_mode=resolved_recovery_mode,
            ),
            "target_count": target_count,
            "processed_reviews": inserted_count,
            "inserted_count": inserted_count,
            "failed_reviews": failed_count,
            "failed_count": failed_count,
            "progress_percent": self._progress_percent(target_count, inserted_count, resolved_phase),
            "next_start_offset": movie.next_comment_start if movie else 0,
            "resumed": resolved_resumed,
            "recovery_mode": resolved_recovery_mode,
            "merged_into_existing_task": merged,
            "updated_at": updated_value,
            "started_at": serialize_system_datetime(task.started_at),
            "finished_at": serialize_system_datetime(task.finished_at),
        }
        return payload

    async def _get_active_task(self, session: AsyncSession, movie_id: int) -> Task | None:
        return await session.scalar(
            select(Task)
            .where(
                Task.movie_id == movie_id,
                Task.task_type == "spider",
                or_(Task.task_channel == AUTH_TASK_CHANNEL, Task.task_channel.is_(None)),
                Task.status.in_(ACTIVE_SPIDER_STATUSES),
            )
            .order_by(Task.created_at.desc(), Task.id.desc())
        )

    def _build_target_url(self, douban_id: str) -> str:
        return f"https://movie.douban.com/subject/{douban_id}/"

    def _task_event_payload(
        self,
        task: Task,
        movie: Movie | None,
        *,
        phase: str,
        message: str,
        merged: bool = False,
        resumed: bool | None = None,
        recovery_mode: bool | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        timestamp = serialize_system_datetime(datetime.now(tz=UTC))
        payload = self._serialize_task(
            task,
            movie,
            merged=merged,
            phase=phase,
            message=message,
            resumed=resumed,
            recovery_mode=recovery_mode,
            updated_at=timestamp,
        )
        payload["timestamp"] = timestamp
        payload.update(extra)
        return payload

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

    def _progress_percent(self, target_count: int, inserted_count: int, phase: str) -> int:
        if target_count <= 0:
            return 100 if phase == "finished" else 0
        if phase == "finished":
            return 100
        return max(0, min(100, round((inserted_count / target_count) * 100)))

    def _task_status_text(
        self,
        *,
        phase: str,
        target_count: int,
        inserted_count: int,
        failed_count: int,
        resumed: bool,
        recovery_mode: bool,
    ) -> str:
        labels = {
            "pending": "等待执行",
            "running": "抓取中",
            "finished": "抓取完成",
            "failed": "抓取失败",
            "cancelled": "任务已取消",
        }
        if phase == "running" and recovery_mode:
            base = "低速恢复中"
        elif phase == "running" and resumed:
            base = "续爬抓取中"
        elif phase == "pending" and resumed:
            base = "等待恢复续爬"
        else:
            base = labels.get(phase, "任务处理中")

        progress = f"{inserted_count}/{target_count}" if target_count > 0 else f"{inserted_count}"
        failed_text = f"，失败页 {failed_count}" if failed_count > 0 else ""
        return f"{base} {progress}{failed_text}".strip()

    def _naive_utcnow(self) -> datetime:
        return datetime.now(tz=UTC).replace(tzinfo=None)

    async def cancel_tasks_for_movie(self, session: AsyncSession, movie_id: int) -> None:
        task_ids = list(await session.scalars(select(Task.task_uuid).where(Task.movie_id == movie_id)))
        for task_id in task_ids:
            task = self._tasks.pop(task_id, None)
            if task is not None and not task.done():
                task.cancel()
                await self._events.publish(
                    task_id,
                    {
                        "task_id": task_id,
                        "phase": "cancelled",
                        "status": "cancelled",
                        "message": "电影已删除，任务取消",
                        "status_text": "任务已取消",
                        "timestamp": serialize_system_datetime(datetime.now(tz=UTC)),
                    },
                )


spider_service = SpiderService()
