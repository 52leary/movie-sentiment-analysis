import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.spider_service import spider_service
from app.schemas.movies import SpiderTaskRequest

router = APIRouter(prefix="/api/v1/spider", tags=["spider"])


@router.post("/tasks")
async def create_spider_task(payload: SpiderTaskRequest, session: AsyncSession = Depends(get_db)):
    try:
        data = await spider_service.create_task(
            session=session,
            target_url=payload.target_url,
            fetch_count=payload.fetch_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"code": 200, "message": "success", "data": data}


@router.get("/qrcode")
async def get_qrcode():
    return {
        "code": 200,
        "message": "success",
        "data": spider_service.build_qrcode("global-auth"),
    }


@router.get("/tasks/{task_id}")
async def get_task_status(task_id: str, session: AsyncSession = Depends(get_db)):
    status = await spider_service.get_task_status(session, task_id)
    if status is None:
        raise HTTPException(status_code=404, detail="task not found")
    return {"code": 200, "message": "success", "data": status}


@router.get("/tasks/{task_id}/events")
async def stream_task_events(
    task_id: str,
    max_events: int = Query(default=200, ge=1, le=500),
):
    async def _event_generator():
        sent = 0
        async for item in spider_service.stream_events(task_id):
            yield f"event: spider_update\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"
            sent += 1
            if sent >= max_events or item.get("phase") in {"finished", "failed"}:
                break

    return StreamingResponse(_event_generator(), media_type="text/event-stream")
