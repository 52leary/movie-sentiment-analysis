import json
import math
from collections import Counter
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.nlp_service import NLPServiceError
from app.services.sentiment_weighting import (
    SCORE_FORMULA_VERSION,
    compute_helpfulness_weight,
    compute_overall_composite_score,
    compute_weighted_average_score,
    compute_weighted_sentiment_score,
    sanitize_useful_count,
)
from app.utils.datetime import serialize_system_datetime


def _to_int(value: object) -> int:
    return int(value or 0)


def _decode_string_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if isinstance(parsed, list):
        return [str(item) for item in parsed]
    return []


def _ratio(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round((count / total) * 100, 2)


def _normalize_sort(sort_by: str | None) -> str:
    if sort_by in {"nlp_score", "rating_stars", "nlp_analyzed_at", "created_at"}:
        return str(sort_by)
    return "nlp_score"


def _normalize_sort_order(sort_order: str | None) -> str:
    if str(sort_order or "").lower() == "asc":
        return "asc"
    return "desc"


class NLPResultsService:
    def _effective_polarity(self, review: Review) -> str | None:
        polarity = str(review.nlp_polarity or "").upper()
        if polarity in {"POSITIVE", "NEGATIVE"}:
            return polarity

        if review.nlp_score is None:
            return None
        return "POSITIVE" if float(review.nlp_score) >= 0.5 else "NEGATIVE"

    def _build_keyword_stats(self, reviews: list[Review]) -> list[dict]:
        counter: Counter[str] = Counter()
        for review in reviews:
            counter.update(_decode_string_list(review.nlp_keywords))

        items = [{"keyword": keyword, "count": count} for keyword, count in counter.items()]
        items.sort(key=lambda item: (-item["count"], item["keyword"]), reverse=False)
        return items

    def _build_wordcloud(self, keyword_stats: list[dict]) -> list[dict]:
        return [{"name": item["keyword"], "value": item["count"]} for item in keyword_stats]

    def _serialize_representative_review(self, review: Review) -> dict:
        useful_count = sanitize_useful_count(getattr(review, "useful_count", 0))
        return {
            "id": review.id,
            "author": review.author,
            "content": review.content,
            "rating_stars": review.rating_stars,
            "polarity": self._effective_polarity(review),
            "nlp_score": review.nlp_score,
            "weighted_sentiment_score": compute_weighted_sentiment_score(review.nlp_score, useful_count),
            "nlp_confidence": review.nlp_confidence,
            "useful_count": useful_count,
            "helpfulness_weight": compute_helpfulness_weight(useful_count),
            "nlp_analyzed_at": serialize_system_datetime(review.nlp_analyzed_at),
        }

    def _positive_representative_key(self, review: Review) -> tuple[float, float, float, int, int]:
        useful_count = sanitize_useful_count(getattr(review, "useful_count", 0))
        weighted_score = float(compute_weighted_sentiment_score(review.nlp_score, useful_count) or 0.0)
        return (
            weighted_score,
            useful_count,
            compute_helpfulness_weight(useful_count),
            float(review.nlp_confidence or 0.0),
            int(review.id),
        )

    def _negative_representative_key(self, review: Review) -> tuple[float, float, float, int, int]:
        useful_count = sanitize_useful_count(getattr(review, "useful_count", 0))
        weighted_sentiment_score = compute_weighted_sentiment_score(review.nlp_score, useful_count)
        return (
            1.0 - float(weighted_sentiment_score if weighted_sentiment_score is not None else 1.0),
            useful_count,
            compute_helpfulness_weight(useful_count),
            float(review.nlp_confidence or 0.0),
            int(review.id),
        )

    def _build_representative_reviews(self, reviews: list[Review]) -> list[dict]:
        items: list[dict] = []

        positive_rows = [review for review in reviews if self._effective_polarity(review) == "POSITIVE"]
        if positive_rows:
            chosen = max(positive_rows, key=self._positive_representative_key)
            items.append(self._serialize_representative_review(chosen))

        negative_rows = [review for review in reviews if self._effective_polarity(review) == "NEGATIVE"]
        if negative_rows:
            chosen = max(negative_rows, key=self._negative_representative_key)
            items.append(self._serialize_representative_review(chosen))

        return items

    def _serialize_review(self, review: Review) -> dict:
        useful_count = sanitize_useful_count(getattr(review, "useful_count", 0))
        return {
            "id": review.id,
            "author": review.author,
            "rating_stars": review.rating_stars,
            "content": review.content,
            "useful_count": useful_count,
            "helpfulness_weight": compute_helpfulness_weight(useful_count),
            "weighted_sentiment_score": compute_weighted_sentiment_score(review.nlp_score, useful_count),
            "nlp_status": review.nlp_status,
            "nlp_polarity": self._effective_polarity(review),
            "nlp_score": review.nlp_score,
            "nlp_confidence": review.nlp_confidence,
            "nlp_keywords": _decode_string_list(review.nlp_keywords),
            "nlp_analyzed_at": serialize_system_datetime(review.nlp_analyzed_at),
            "nlp_error_message": review.nlp_error_message,
        }

    async def get_movie_results(
        self,
        session: AsyncSession,
        movie_id: int,
        page: int = 1,
        page_size: int = 10,
        polarity: str | None = None,
        status: str | None = None,
        sort_by: str = "nlp_score",
        sort_order: str = "desc",
        score_min: float | None = None,
        score_max: float | None = None,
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

        normalized_sort_by = _normalize_sort(sort_by)
        normalized_sort_order = _normalize_sort_order(sort_order)
        sort_column = {
            "nlp_score": Review.nlp_score,
            "rating_stars": Review.rating_stars,
            "nlp_analyzed_at": Review.nlp_analyzed_at,
            "created_at": Review.created_at,
        }[normalized_sort_by]

        filtered_query = select(Review).where(Review.movie_id == movie_id)
        if polarity:
            normalized_polarity = str(polarity).upper()
            if normalized_polarity == "POSITIVE":
                filtered_query = filtered_query.where(
                    or_(
                        Review.nlp_polarity == "POSITIVE",
                        and_(Review.nlp_polarity == "NEUTRAL", Review.nlp_score >= 0.5),
                    )
                )
            elif normalized_polarity == "NEGATIVE":
                filtered_query = filtered_query.where(
                    or_(
                        Review.nlp_polarity == "NEGATIVE",
                        and_(Review.nlp_polarity == "NEUTRAL", Review.nlp_score < 0.5),
                    )
                )
            else:
                filtered_query = filtered_query.where(Review.nlp_polarity == polarity)
        if status:
            filtered_query = filtered_query.where(Review.nlp_status == status)
        if score_min is not None:
            filtered_query = filtered_query.where(Review.nlp_score >= score_min)
        if score_max is not None:
            filtered_query = filtered_query.where(Review.nlp_score <= score_max)

        total = _to_int(await session.scalar(select(func.count()).select_from(filtered_query.subquery())))

        offset = (page - 1) * page_size
        review_query = filtered_query
        if normalized_sort_order == "asc":
            review_query = review_query.order_by(sort_column.asc(), Review.id.asc())
        else:
            review_query = review_query.order_by(sort_column.desc(), Review.id.desc())
        reviews = list(await session.scalars(review_query.offset(offset).limit(page_size)))

        analyzed_reviews = list(
            await session.scalars(
                select(Review)
                .where(Review.movie_id == movie_id, Review.nlp_status == "DONE")
                .order_by(Review.nlp_analyzed_at.desc(), Review.id.desc())
            )
        )
        keyword_stats = self._build_keyword_stats(analyzed_reviews)
        wordcloud = self._build_wordcloud(keyword_stats)
        done_reviews = _to_int(summary_row.done_reviews)
        total_reviews = _to_int(summary_row.total_reviews)
        effective_positive_reviews = sum(
            1 for review in analyzed_reviews if self._effective_polarity(review) == "POSITIVE"
        )
        effective_negative_reviews = sum(
            1 for review in analyzed_reviews if self._effective_polarity(review) == "NEGATIVE"
        )
        weighted_average_score = compute_weighted_average_score(
            (review.nlp_score, getattr(review, "useful_count", 0)) for review in analyzed_reviews
        )
        overall_composite_score = compute_overall_composite_score(
            weighted_average_score=weighted_average_score,
            done_reviews=done_reviews,
            total_reviews=total_reviews,
        )
        weighted_positive_reviews = round(
            sum(
                compute_helpfulness_weight(getattr(review, "useful_count", 0))
                for review in analyzed_reviews
                if self._effective_polarity(review) == "POSITIVE"
            ),
            2,
        )
        weighted_negative_reviews = round(
            sum(
                compute_helpfulness_weight(getattr(review, "useful_count", 0))
                for review in analyzed_reviews
                if self._effective_polarity(review) == "NEGATIVE"
            ),
            2,
        )
        sentiment_distribution = {
            "positive": {
                "count": effective_positive_reviews,
                "ratio": _ratio(effective_positive_reviews, done_reviews),
            },
            "negative": {
                "count": effective_negative_reviews,
                "ratio": _ratio(effective_negative_reviews, done_reviews),
            },
        }

        return {
            "movie": {"movie_id": movie.id, "title": movie.title},
            "filters": {
                "page": int(page),
                "page_size": int(page_size),
                "polarity": polarity,
                "status": status,
                "sort_by": normalized_sort_by,
                "sort_order": normalized_sort_order,
                "score_min": score_min,
                "score_max": score_max,
            },
            "summary": {
                "total_reviews": total_reviews,
                "done_reviews": done_reviews,
                "processing_reviews": _to_int(summary_row.processing_reviews),
                "pending_reviews": _to_int(summary_row.pending_reviews),
                "failed_reviews": _to_int(summary_row.failed_reviews),
                "positive_reviews": effective_positive_reviews,
                "negative_reviews": effective_negative_reviews,
                "average_score": (
                    round(float(summary_row.average_score), 2)
                    if summary_row.average_score is not None
                    else None
                ),
                "weighted_average_score": (
                    round(float(weighted_average_score), 2)
                    if weighted_average_score is not None
                    else None
                ),
                "overall_composite_score": (
                    round(float(overall_composite_score), 2)
                    if overall_composite_score is not None
                    else None
                ),
                "weighted_positive_reviews": weighted_positive_reviews,
                "weighted_negative_reviews": weighted_negative_reviews,
                "score_formula_version": SCORE_FORMULA_VERSION,
                "last_analyzed_at": (
                    serialize_system_datetime(summary_row.last_analyzed_at)
                    if summary_row.last_analyzed_at
                    else None
                ),
                "current_job_status": latest_task.status if latest_task else "IDLE",
                "sentiment_distribution": sentiment_distribution,
                "keyword_stats": keyword_stats,
                "wordcloud": wordcloud,
                "representative_reviews": self._build_representative_reviews(analyzed_reviews),
            },
            "reviews": [self._serialize_review(review) for review in reviews],
            "pagination": {
                "page": int(page),
                "page_size": int(page_size),
                "total": total,
                "total_pages": max(1, math.ceil(total / page_size)),
            },
        }


nlp_results_service = NLPResultsService()
