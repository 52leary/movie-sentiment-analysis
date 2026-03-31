from fastapi import APIRouter

from app.mock.reports import sentiment_payload, wordcloud_payload

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


@router.get("/movies/{movie_id}/sentiment")
async def sentiment(movie_id: int):
    _ = movie_id
    return {"code": 200, "message": "success", "data": sentiment_payload()}


@router.get("/movies/{movie_id}/wordcloud")
async def wordcloud(movie_id: int):
    _ = movie_id
    return {"code": 200, "message": "success", "data": wordcloud_payload()}
