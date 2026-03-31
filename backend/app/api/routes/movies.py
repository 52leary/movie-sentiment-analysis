from fastapi import APIRouter, Query

from app.mock.movies import movies_payload, reviews_payload

router = APIRouter(prefix="/api/v1/movies", tags=["movies"])


@router.get("")
async def list_movies(page: int = Query(default=1, ge=1), size: int = Query(default=20, ge=1, le=100)):
    return {"code": 200, "message": "success", "data": movies_payload(page=page, size=size)}


@router.get("/{movie_id}/reviews")
async def list_reviews(
    movie_id: int,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=100),
):
    return {
        "code": 200,
        "message": "success",
        "data": reviews_payload(movie_id=movie_id, page=page, size=size),
    }
