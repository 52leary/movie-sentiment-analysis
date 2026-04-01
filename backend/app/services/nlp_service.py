from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.workers.nlp.tasks import process_movie_reviews_task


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

        process_movie_reviews_task.delay(task_uuid, movie_id, batch_size, reprocess_failed)
        return {
            "job_id": task_uuid,
            "movie_id": movie_id,
            "status": "PENDING",
            "queued_reviews": queued_count,
            "message": "queued",
        }


nlp_service = NLPService()
