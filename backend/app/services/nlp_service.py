import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.core.config import settings
from app.workers.nlp.celery_app import celery_app
from app.workers.nlp.tasks import launch_local_movie_reviews_task, process_movie_reviews_task

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(tz=UTC).replace(tzinfo=None)


def _has_active_nlp_worker() -> bool:
    try:
        inspector = celery_app.control.inspect(timeout=1.0)
        active_queues = inspector.active_queues() or {}
        for queues in active_queues.values():
            for queue in queues or []:
                if str(queue.get("name") or "").lower() == "nlp":
                    return True

        ping = inspector.ping() or {}
        return bool(ping)
    except Exception as exc:  # pragma: no cover - depends on runtime broker state
        logger.warning("failed to inspect celery nlp workers, falling back to local runner: %s", exc)
        return False


def _dispatch_movie_job(
    task_uuid: str,
    movie_id: int,
    batch_size: int,
    reprocess_failed: bool,
) -> str:
    if _has_active_nlp_worker():
        try:
            process_movie_reviews_task.delay(task_uuid, movie_id, batch_size, reprocess_failed)
            return "celery"
        except Exception as exc:  # pragma: no cover - depends on broker health
            logger.warning("failed to enqueue nlp task to celery, using local fallback: %s", exc)

    launch_local_movie_reviews_task(
        task_uuid=task_uuid,
        movie_id=movie_id,
        batch_size=batch_size,
        reprocess_failed=reprocess_failed,
    )
    return "local-fallback"


async def recover_stale_nlp_jobs(session: AsyncSession, movie_id: int | None = None) -> int:
    stale_timeout_seconds = max(60, int(settings.nlp_task_stale_timeout_seconds))
    stale_before = _utcnow() - timedelta(seconds=stale_timeout_seconds)
    query = (
        select(Task)
        .where(
            Task.task_type == "NLP_ANALYSIS",
            Task.status.in_(["PENDING", "STARTED"]),
            Task.updated_at < stale_before,
        )
        .order_by(Task.created_at.asc(), Task.id.asc())
    )
    if movie_id is not None:
        query = query.where(Task.movie_id == movie_id)

    stale_tasks = list(
        await session.scalars(query)
    )
    if not stale_tasks:
        return 0

    recovered_at = _utcnow()
    recovery_message = f"stale task recovered after {stale_timeout_seconds}s without progress"
    for task in stale_tasks:
        task.status = "FAILURE"
        task.message = recovery_message
        task.finished_at = task.finished_at or recovered_at

    stale_movie_ids = sorted(
        {int(task.movie_id) for task in stale_tasks if task.movie_id is not None}
    )
    reset_count = 0
    if stale_movie_ids:
        processing_reset = await session.execute(
            update(Review)
            .where(Review.movie_id.in_(stale_movie_ids), Review.nlp_status == "PROCESSING")
            .values(
                nlp_status="PENDING",
                nlp_error_message="recovered from stale nlp task",
            )
        )
        reset_count = int(processing_reset.rowcount or 0)
    await session.commit()

    logger.warning(
        "recovered %s stale nlp tasks for movies %s and reset %s processing reviews",
        len(stale_tasks),
        stale_movie_ids,
        reset_count,
    )
    return len(stale_tasks)


class NLPServiceError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class NLPService:
    async def enqueue_movie_job(
        self,
        session: AsyncSession,
        movie_id: int,
        batch_size: int,
        reprocess_failed: bool,
    ) -> dict:
        movie = await session.get(Movie, movie_id)
        if movie is None:
            raise NLPServiceError(404, "movie not found")

        await recover_stale_nlp_jobs(session, movie_id)

        running_job_count = await session.scalar(
            select(func.count(Task.id)).where(
                Task.movie_id == movie_id,
                Task.task_type == "NLP_ANALYSIS",
                Task.status.in_(["PENDING", "STARTED"]),
            )
        )
        if running_job_count:
            raise NLPServiceError(409, "nlp task already running")

        eligible_statuses = ["PENDING"]
        if reprocess_failed:
            eligible_statuses.append("FAILED")

        queued_reviews = await session.scalar(
            select(func.count(Review.id)).where(
                Review.movie_id == movie_id,
                or_(Review.nlp_status.is_(None), Review.nlp_status.in_(eligible_statuses)),
            )
        )
        queued_count = int(queued_reviews or 0)
        if queued_count == 0:
            raise NLPServiceError(400, "no reviews available for analysis")

        task_uuid = str(uuid4())
        task = Task(
            task_uuid=task_uuid,
            movie_id=movie_id,
            task_type="NLP_ANALYSIS",
            status="PENDING",
            queued_reviews=queued_count,
            processed_reviews=0,
            failed_reviews=0,
            message="queued",
        )
        session.add(task)
        await session.commit()

        dispatch_mode = _dispatch_movie_job(task_uuid, movie_id, batch_size, reprocess_failed)
        return {
            "job_id": task_uuid,
            "movie_id": movie_id,
            "status": "PENDING",
            "queued_reviews": queued_count,
            "message": "queued",
            "dispatch_mode": dispatch_mode,
        }

    async def cancel_job(self, session: AsyncSession, job_id: str) -> dict:
        task = await session.scalar(
            select(Task).where(Task.task_uuid == job_id, Task.task_type == "NLP_ANALYSIS")
        )
        if task is None:
            raise NLPServiceError(404, "job not found")
        if task.status in {"SUCCESS", "FAILURE", "CANCELLED"}:
            raise NLPServiceError(409, "job is not cancellable")

        task.status = "CANCELLED"
        task.message = "cancelled by user"
        task.finished_at = task.finished_at or _utcnow()
        await session.commit()

        return {
            "job_id": task.task_uuid,
            "movie_id": task.movie_id,
            "status": task.status,
            "message": task.message,
        }


nlp_service = NLPService()
