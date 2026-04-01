from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task


class NLPProgressService:
    async def list_movie_progress(self, session: AsyncSession) -> dict:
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
                    "last_analyzed_at": (
                        latest_task.finished_at.isoformat()
                        if latest_task and latest_task.finished_at
                        else None
                    ),
                }
            )

        summary = {
            "pending_reviews": sum(item["pending_reviews"] for item in items),
            "done_reviews": sum(item["done_reviews"] for item in items),
            "worker_status": "busy"
            if any(item["current_job_status"] == "STARTED" for item in items)
            else "idle",
        }
        return {"summary": summary, "items": items}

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
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "finished_at": task.finished_at.isoformat() if task.finished_at else None,
            "error_message": task.message,
        }


nlp_progress_service = NLPProgressService()
