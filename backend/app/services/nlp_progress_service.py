from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.nlp_service import recover_stale_nlp_jobs
from app.utils.datetime import serialize_system_datetime


class NLPProgressService:
    @staticmethod
    def _infer_backend_from_model_version(model_version: str | None) -> str:
        normalized = str(model_version or "").strip().lower()
        if not normalized:
            return ""
        if normalized.startswith("transformer"):
            return "transformer"
        if "snownlp" in normalized:
            return "snownlp"
        return normalized

    @staticmethod
    def _build_job_progress_percent(task: Task | None) -> int:
        if task is None:
            return 0

        queued_reviews = max(0, int(task.queued_reviews or 0))
        completed_reviews = max(0, int(task.processed_reviews or 0)) + max(0, int(task.failed_reviews or 0))
        if queued_reviews <= 0:
            return 100 if task.status in {"SUCCESS", "CANCELLED"} else 0
        if task.status == "SUCCESS":
            return 100
        return max(0, min(100, int((completed_reviews / queued_reviews) * 100)))

    @classmethod
    def _build_job_status_text(cls, task: Task | None) -> str:
        if task is None:
            return "暂无分析任务"

        queued_reviews = max(0, int(task.queued_reviews or 0))
        processed_reviews = max(0, int(task.processed_reviews or 0))
        failed_reviews = max(0, int(task.failed_reviews or 0))
        completed_reviews = processed_reviews + failed_reviews
        failed_suffix = f"，失败 {failed_reviews}" if failed_reviews > 0 else ""
        message = str(task.message or "").strip().lower()

        if task.status == "PENDING":
            return f"等待分析 {completed_reviews}/{queued_reviews}{failed_suffix}".strip()
        if task.status == "STARTED":
            if completed_reviews == 0 and message == "loading analyzer":
                return f"加载模型中 0/{queued_reviews}".strip()
            return f"分析中 {completed_reviews}/{queued_reviews}{failed_suffix}".strip()
        if task.status == "SUCCESS":
            return f"分析完成 {completed_reviews}/{queued_reviews}{failed_suffix}".strip()
        if task.status == "CANCELLED":
            return f"已取消 {completed_reviews}/{queued_reviews}{failed_suffix}".strip()
        if task.status == "FAILURE":
            return f"分析失败 {completed_reviews}/{queued_reviews}{failed_suffix}".strip()
        return str(task.message or task.status or "处理中")

    @classmethod
    def _serialize_task(cls, task: Task | None) -> dict | None:
        if task is None:
            return None

        return {
            "job_id": task.task_uuid,
            "movie_id": task.movie_id,
            "status": task.status,
            "message": task.message,
            "queued_reviews": int(task.queued_reviews or 0),
            "processed_reviews": int(task.processed_reviews or 0),
            "failed_reviews": int(task.failed_reviews or 0),
            "progress_percent": cls._build_job_progress_percent(task),
            "status_text": cls._build_job_status_text(task),
            "started_at": serialize_system_datetime(task.started_at),
            "finished_at": serialize_system_datetime(task.finished_at),
            "updated_at": serialize_system_datetime(task.updated_at),
        }

    async def list_movie_progress(self, session: AsyncSession) -> dict:
        await recover_stale_nlp_jobs(session)

        rows = await session.execute(
            select(
                Movie.id,
                Movie.title,
                func.count(Review.id).label("total_reviews"),
                func.sum(case((Review.nlp_status == "DONE", 1), else_=0)).label("done_reviews"),
                func.sum(case((Review.nlp_status == "PROCESSING", 1), else_=0)).label("processing_reviews"),
                func.sum(case((Review.nlp_status == "FAILED", 1), else_=0)).label("failed_reviews"),
                func.sum(
                    case(
                        ((Review.nlp_status.is_(None)) | (Review.nlp_status == "PENDING"), 1),
                        else_=0,
                    )
                ).label("pending_reviews"),
            )
            .select_from(Movie)
            .join(Review, Review.movie_id == Movie.id, isouter=True)
            .group_by(Movie.id, Movie.title)
            .order_by(Movie.created_at.desc(), Movie.id.desc())
        )

        latest_tasks = list(
            await session.scalars(
                select(Task)
                .where(Task.task_type == "NLP_ANALYSIS")
                .order_by(Task.created_at.desc(), Task.id.desc())
            )
        )

        task_by_movie: dict[int, Task] = {}
        for task in latest_tasks:
            if task.movie_id is not None and task.movie_id not in task_by_movie:
                task_by_movie[task.movie_id] = task

        items = []
        for row in rows:
            total_reviews = int(row.total_reviews or 0)
            done_reviews = int(row.done_reviews or 0)
            processing_reviews = int(row.processing_reviews or 0)
            failed_reviews = int(row.failed_reviews or 0)
            pending_reviews = int(row.pending_reviews or 0)
            latest_task = task_by_movie.get(row.id)
            active_task = self._serialize_task(latest_task)
            items.append(
                {
                    "movie_id": row.id,
                    "title": row.title,
                    "total_reviews": total_reviews,
                    "done_reviews": done_reviews,
                    "processing_reviews": processing_reviews,
                    "pending_reviews": pending_reviews,
                    "failed_reviews": failed_reviews,
                    "progress_percent": int((done_reviews / total_reviews) * 100) if total_reviews else 0,
                    "current_job_status": latest_task.status if latest_task else "IDLE",
                    "active_task": active_task,
                    "last_analyzed_at": (
                        serialize_system_datetime(latest_task.finished_at)
                        if latest_task and latest_task.finished_at
                        else None
                    ),
                }
            )

        summary = {
            "pending_reviews": sum(item["pending_reviews"] for item in items),
            "done_reviews": sum(item["done_reviews"] for item in items),
            "worker_status": "busy"
            if any(item["current_job_status"] in {"PENDING", "STARTED"} for item in items)
            else "idle",
        }
        return {"summary": summary, "items": items}

    async def get_backend_status(self, session: AsyncSession) -> dict:
        await recover_stale_nlp_jobs(session)

        latest_task = await session.scalar(
            select(Task)
            .where(Task.task_type == "NLP_ANALYSIS")
            .order_by(Task.updated_at.desc(), Task.id.desc())
        )
        latest_model_version = await session.scalar(
            select(Review.nlp_model_version)
            .where(Review.nlp_model_version.is_not(None))
            .order_by(Review.nlp_analyzed_at.desc(), Review.id.desc())
        )

        active_backend = self._infer_backend_from_model_version(latest_model_version)
        model_version = str(latest_model_version or "")
        detail = "not_initialized"
        healthy = False

        if model_version:
            detail = "ready"
            healthy = True

        if latest_task is not None:
            task_message = str(latest_task.message or "").strip()
            if latest_task.status in {"PENDING", "STARTED"}:
                detail = task_message or "processing"
                healthy = True
                if not active_backend:
                    active_backend = settings.nlp_analyzer_backend
                if not model_version and active_backend == "transformer":
                    model_version = settings.nlp_transformer_model_version
            elif latest_task.status == "FAILURE":
                detail = task_message or "failed"
                healthy = bool(active_backend)
            elif latest_task.status == "SUCCESS":
                detail = "ready"
                healthy = bool(active_backend or model_version)

        return {
            "requested_backend": settings.nlp_analyzer_backend,
            "active_backend": active_backend,
            "model_version": model_version,
            "healthy": healthy,
            "detail": detail,
        }

    async def get_job_detail(self, session: AsyncSession, job_id: str) -> dict | None:
        task = await session.scalar(select(Task).where(Task.task_uuid == job_id))
        if task is None:
            return None

        return {
            "job_id": task.task_uuid,
            "movie_id": task.movie_id,
            "status": task.status,
            "queued_reviews": task.queued_reviews,
            "processed_reviews": task.processed_reviews,
            "failed_reviews": task.failed_reviews,
            "progress_percent": self._build_job_progress_percent(task),
            "status_text": self._build_job_status_text(task),
            "started_at": serialize_system_datetime(task.started_at),
            "finished_at": serialize_system_datetime(task.finished_at),
            "updated_at": serialize_system_datetime(task.updated_at),
            "error_message": task.message,
        }


nlp_progress_service = NLPProgressService()
