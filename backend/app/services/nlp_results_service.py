import json

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.nlp_service import NLPServiceError


def _to_int(value: object) -> int:
    return int(value or 0)


def _decode_keywords(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if isinstance(parsed, list):
        return [str(item) for item in parsed]
    return []


class NLPResultsService:
    async def get_movie_results(
        self,
        session: AsyncSession,
        movie_id: int,
        limit: int = 50,
        polarity: str | None = None,
        status: str | None = None,
    ) -> dict:
        movie = await session.get(Movie, movie_id)
        if movie is None:
            raise NLPServiceError(404, "movie not found")

        summary_row = (
            await session.execute(
                select(
                    func.count(Review.id).label("total_reviews"),
                    func.sum(case((Review.nlp_status == "DONE", 1), else_=0)).label("done_reviews"),
                    func.sum(case((Review.nlp_status == "PROCESSING", 1), else_=0)).label(
                        "processing_reviews"
                    ),
                    func.sum(case((Review.nlp_status == "FAILED", 1), else_=0)).label("failed_reviews"),
                    func.sum(
                        case(
                            ((Review.nlp_status.is_(None)) | (Review.nlp_status == "PENDING"), 1),
                            else_=0,
                        )
                    ).label("pending_reviews"),
                    func.sum(case((Review.nlp_polarity == "POSITIVE", 1), else_=0)).label(
                        "positive_reviews"
                    ),
                    func.sum(case((Review.nlp_polarity == "NEUTRAL", 1), else_=0)).label(
                        "neutral_reviews"
                    ),
                    func.sum(case((Review.nlp_polarity == "NEGATIVE", 1), else_=0)).label(
                        "negative_reviews"
                    ),
                    func.avg(Review.nlp_score).label("average_score"),
                    func.max(Review.nlp_analyzed_at).label("last_analyzed_at"),
                ).where(Review.movie_id == movie_id)
            )
        ).one()

        latest_task = await session.scalar(
            select(Task)
            .where(Task.movie_id == movie_id, Task.task_type == "NLP_ANALYSIS")
            .order_by(Task.created_at.desc(), Task.id.desc())
        )

        review_query = (
            select(Review)
            .where(Review.movie_id == movie_id)
            .order_by(Review.nlp_analyzed_at.desc(), Review.id.desc())
        )
        if polarity:
            review_query = review_query.where(Review.nlp_polarity == polarity)
        if status:
            review_query = review_query.where(Review.nlp_status == status)
        reviews = list(await session.scalars(review_query.limit(limit)))

        return {
            "movie": {"movie_id": movie.id, "title": movie.title},
            "summary": {
                "total_reviews": _to_int(summary_row.total_reviews),
                "done_reviews": _to_int(summary_row.done_reviews),
                "processing_reviews": _to_int(summary_row.processing_reviews),
                "pending_reviews": _to_int(summary_row.pending_reviews),
                "failed_reviews": _to_int(summary_row.failed_reviews),
                "positive_reviews": _to_int(summary_row.positive_reviews),
                "neutral_reviews": _to_int(summary_row.neutral_reviews),
                "negative_reviews": _to_int(summary_row.negative_reviews),
                "average_score": (
                    round(float(summary_row.average_score), 2)
                    if summary_row.average_score is not None
                    else None
                ),
                "last_analyzed_at": (
                    summary_row.last_analyzed_at.isoformat() if summary_row.last_analyzed_at else None
                ),
                "current_job_status": latest_task.status if latest_task else "IDLE",
            },
            "reviews": [
                {
                    "id": review.id,
                    "author": review.author,
                    "rating_stars": review.rating_stars,
                    "content": review.content,
                    "nlp_status": review.nlp_status,
                    "nlp_polarity": review.nlp_polarity,
                    "nlp_score": review.nlp_score,
                    "nlp_keywords": _decode_keywords(review.nlp_keywords),
                    "nlp_analyzed_at": review.nlp_analyzed_at.isoformat() if review.nlp_analyzed_at else None,
                    "nlp_error_message": review.nlp_error_message,
                }
                for review in reviews
            ],
        }


nlp_results_service = NLPResultsService()
