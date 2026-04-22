from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


def _normalize_grouped_date(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


@router.get("/stats")
async def stats(session: AsyncSession = Depends(get_db)):
    total_movies = await session.scalar(select(func.count(Movie.id)))
    total_reviews = await session.scalar(select(func.count(Review.id)))
    analyzed_reviews = await session.scalar(
        select(func.count(Review.id)).where(Review.nlp_status == "DONE")
    )
    pending_tasks = await session.scalar(
        select(func.count(Task.id)).where(
            Task.task_type == "spider",
            Task.status.in_(("pending", "running")),
        )
    )
    return {
        "code": 200,
        "message": "success",
        "data": {
            "total_movies": int(total_movies or 0),
            "total_reviews": int(total_reviews or 0),
            "analyzed_reviews": int(analyzed_reviews or 0),
            "pending_tasks": int(pending_tasks or 0),
        },
    }


@router.get("/trend")
async def trend(session: AsyncSession = Depends(get_db)):
    today = datetime.utcnow().date()
    date_range = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    start_at = datetime.combine(date_range[0], time.min)

    review_rows = (
        await session.execute(
            select(func.date(Review.created_at), func.count(Review.id))
            .where(Review.created_at >= start_at)
            .group_by(func.date(Review.created_at))
            .order_by(func.date(Review.created_at))
        )
    ).all()
    analyzed_rows = (
        await session.execute(
            select(func.date(Review.nlp_analyzed_at), func.count(Review.id))
            .where(
                Review.nlp_status == "DONE",
                Review.nlp_analyzed_at.is_not(None),
                Review.nlp_analyzed_at >= start_at,
            )
            .group_by(func.date(Review.nlp_analyzed_at))
            .order_by(func.date(Review.nlp_analyzed_at))
        )
    ).all()

    review_map = {
        normalized: int(total or 0)
        for grouped_date, total in review_rows
        if (normalized := _normalize_grouped_date(grouped_date))
    }
    analyzed_map = {
        normalized: int(total or 0)
        for grouped_date, total in analyzed_rows
        if (normalized := _normalize_grouped_date(grouped_date))
    }
    labels = [item.isoformat() for item in date_range]

    return {
        "code": 200,
        "message": "success",
        "data": {
            "dates": labels,
            "series": [
                {"name": "新增评价数", "data": [review_map.get(label, 0) for label in labels]},
                {"name": "新分析数", "data": [analyzed_map.get(label, 0) for label in labels]},
            ],
        },
    }


@router.get("/recent")
async def recent_movies(
    limit: int = Query(default=5, ge=1, le=10),
    session: AsyncSession = Depends(get_db),
):
    rows = list(
        await session.scalars(
            select(Movie).order_by(Movie.created_at.desc(), Movie.id.desc()).limit(limit)
        )
    )
    items = [
        {
            "id": item.id,
            "title": item.title,
            "douban_id": item.douban_id,
            "review_count": item.review_count,
            "spider_status": item.spider_status,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "last_crawled_at": item.last_crawled_at.isoformat() if item.last_crawled_at else None,
        }
        for item in rows
    ]
    return {"code": 200, "message": "success", "data": {"items": items}}
