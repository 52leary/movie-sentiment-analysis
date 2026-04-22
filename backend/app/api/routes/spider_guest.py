import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.movies import GuestSpiderTaskRequest
from app.services.guest_spider_service import guest_spider_service


router = APIRouter(prefix="/api/v1/spider/guest", tags=["spider-guest"])


@router.post("/tasks")
async def create_guest_spider_task(
    payload: GuestSpiderTaskRequest,
    session: AsyncSession = Depends(get_db),
):
    try:
        data = await guest_spider_service.create_task(session, payload.target_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"code": 200, "message": "success", "data": data}


@router.get("/tasks/{task_id}")
async def get_guest_spider_task_status(task_id: str, session: AsyncSession = Depends(get_db)):
    status = await guest_spider_service.get_task_status(session, task_id)
    if status is None:
        raise HTTPException(status_code=404, detail="task not found")
    return {"code": 200, "message": "success", "data": status}


@router.get("/tasks/{task_id}/events")
async def stream_guest_spider_task_events(
    task_id: str,
    max_events: int = Query(default=200, ge=1, le=500),
):
    async def _event_generator():
        sent = 0
        async for item in guest_spider_service.stream_events(task_id):
            yield f"event: guest_spider_update\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"
            sent += 1
            if sent >= max_events or item.get("phase") in {"finished", "failed", "cancelled"}:
                break

    return StreamingResponse(_event_generator(), media_type="text/event-stream")

