import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.spider_service import spider_service

router = APIRouter(prefix="/api/v1/movies", tags=["movies"])


@router.get("")
async def list_movies(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * size
    total = await session.scalar(select(func.count(Movie.id)))
    rows = await session.scalars(
        select(Movie).order_by(Movie.created_at.desc(), Movie.id.desc()).offset(offset).limit(size)
    )

    items = [
        {
            "id": item.id,
            "douban_id": item.douban_id,
            "title": item.title,
            "poster_url": item.poster_url,
            "rating": item.rating,
            "review_count": item.review_count,
            "spider_status": item.spider_status,
            "last_crawled_at": item.last_crawled_at.isoformat() if item.last_crawled_at else None,
        }
        for item in rows
    ]
    return {"code": 200, "message": "success", "data": {"total": int(total or 0), "items": items}}


@router.get("/{movie_id}/reviews")
async def list_reviews(
    movie_id: int,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=100),
    start_from_latest: int = Query(default=1, ge=1),
    session: AsyncSession = Depends(get_db),
):
    offset = (start_from_latest - 1) + (page - 1) * size
    total = await session.scalar(select(func.count(Review.id)).where(Review.movie_id == movie_id))
    rows = await session.scalars(
        select(Review).where(Review.movie_id == movie_id).order_by(Review.id.desc()).offset(offset).limit(size)
    )
    items = [
        {
            "id": item.id,
            "author": item.author,
            "content": item.content,
            "rating_stars": item.rating_stars,
            "publish_time": item.publish_time.isoformat() if item.publish_time else None,
            "nlp_polarity": item.nlp_polarity,
            "nlp_score": item.nlp_score,
        }
        for item in rows
    ]
    return {
        "code": 200,
        "message": "success",
        "data": {
            "total": int(total or 0),
            "start_from_latest": start_from_latest,
            "items": items,
        },
    }


@router.delete("/{movie_id}")
async def delete_movie(movie_id: int, session: AsyncSession = Depends(get_db)):
    movie = await session.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="movie not found")

    await spider_service.cancel_tasks_for_movie(session, movie_id)
    await session.execute(delete(Review).where(Review.movie_id == movie_id))
    await session.execute(delete(Task).where(Task.movie_id == movie_id))
    await session.execute(delete(Movie).where(Movie.id == movie_id))
    await session.commit()
    return {"code": 200, "message": "success", "data": {"movie_id": movie_id, "deleted": True}}


@router.get("/{movie_id}/poster")
async def proxy_movie_poster(movie_id: int, session: AsyncSession = Depends(get_db)):
    movie = await session.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="movie not found")

    poster_url = str(movie.poster_url or "").strip()
    if not poster_url:
        target_url = f"https://movie.douban.com/subject/{movie.douban_id}/"
        try:
            profile = await spider_service._engine.fetch_movie_profile(target_url)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=f"poster not found: {exc}") from exc

        poster_url = str(profile.get("poster_url") or "").strip()
        if not poster_url:
            raise HTTPException(status_code=404, detail="poster not found")

        title = str(profile.get("title") or "").strip()
        if title and title not in {"豆瓣", "豆瓣电影"}:
            movie.title = title
        if profile.get("rating") is not None:
            movie.rating = profile["rating"]
        movie.poster_url = poster_url
        await session.commit()

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        ),
        "Referer": "https://movie.douban.com/",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            remote = await client.get(poster_url, headers=headers, timeout=20.0)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"poster fetch failed: {exc}") from exc

    if remote.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"poster upstream failed: {remote.status_code}")

    content_type = remote.headers.get("content-type", "image/jpeg")
    return Response(
        content=remote.content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )
