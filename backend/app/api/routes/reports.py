from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.movie import Movie
from app.services.nlp_results_service import nlp_results_service
from app.services.nlp_service import NLPServiceError

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def _error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": status_code, "message": message, "data": None},
    )


@router.get("/movies/{movie_id}/sentiment")
async def sentiment(movie_id: int, session: AsyncSession = Depends(get_db)):
    try:
        payload = await nlp_results_service.get_movie_results(session, movie_id, page=1, page_size=1)
    except NLPServiceError as exc:
        return _error_response(exc.status_code, exc.message)

    distribution = payload["summary"]["sentiment_distribution"]
    return {
        "code": 200,
        "message": "success",
        "data": {
            "positive": distribution["positive"]["ratio"],
            "negative": distribution["negative"]["ratio"],
        },
    }


@router.get("/movies/{movie_id}/overview")
async def overview(movie_id: int, session: AsyncSession = Depends(get_db)):
    try:
        payload = await nlp_results_service.get_movie_results(session, movie_id, page=1, page_size=1)
    except NLPServiceError as exc:
        return _error_response(exc.status_code, exc.message)

    summary = payload["summary"]
    movie = await session.get(Movie, movie_id)
    movie_payload = {
        "movie_id": payload["movie"]["movie_id"],
        "title": payload["movie"]["title"],
        "douban_id": movie.douban_id if movie else None,
        "poster_url": movie.poster_url if movie else None,
        "rating": movie.rating if movie else None,
        "release_year": movie.release_year if movie else None,
    }

    representative_reviews = {"positive": None, "negative": None}
    for item in summary.get("representative_reviews", []):
        label = str(item.get("polarity") or "").upper()
        if label == "POSITIVE":
            representative_reviews["positive"] = item
        elif label == "NEGATIVE":
            representative_reviews["negative"] = item

    return {
        "code": 200,
        "message": "success",
        "data": {
            "movie": movie_payload,
            "summary": {
                "total_reviews": summary["total_reviews"],
                "done_reviews": summary["done_reviews"],
                "pending_reviews": summary["pending_reviews"],
                "processing_reviews": summary["processing_reviews"],
                "failed_reviews": summary["failed_reviews"],
                "positive_reviews": summary["positive_reviews"],
                "negative_reviews": summary["negative_reviews"],
                "average_score": summary["average_score"],
                "weighted_average_score": summary["weighted_average_score"],
                "overall_composite_score": summary["overall_composite_score"],
                "weighted_positive_reviews": summary["weighted_positive_reviews"],
                "weighted_negative_reviews": summary["weighted_negative_reviews"],
                "score_formula_version": summary["score_formula_version"],
                "last_analyzed_at": summary["last_analyzed_at"],
                "current_job_status": summary["current_job_status"],
            },
            "sentiment_distribution": summary["sentiment_distribution"],
            "wordcloud": summary["wordcloud"],
            "representative_reviews": representative_reviews,
        },
    }


@router.get("/movies/{movie_id}/wordcloud")
async def wordcloud(movie_id: int, session: AsyncSession = Depends(get_db)):
    try:
        payload = await nlp_results_service.get_movie_results(session, movie_id, page=1, page_size=1)
    except NLPServiceError as exc:
        return _error_response(exc.status_code, exc.message)

    return {"code": 200, "message": "success", "data": payload["summary"]["wordcloud"]}
