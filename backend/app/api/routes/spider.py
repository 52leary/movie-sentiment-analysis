import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.spider_service import SpiderAuthRequiredError, spider_service
from app.schemas.movies import SpiderAppendRequest, SpiderTaskRequest

router = APIRouter(prefix="/api/v1/spider", tags=["spider"])


@router.post("/tasks")
async def create_spider_task(payload: SpiderTaskRequest, session: AsyncSession = Depends(get_db)):
    try:
        data = await spider_service.create_task(
            session=session,
            target_url=payload.target_url,
            fetch_count=payload.fetch_count,
        )
    except SpiderAuthRequiredError as exc:
        return JSONResponse(
            status_code=409,
            content={"code": 409, "message": "auth_required", "data": exc.snapshot},
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"code": 200, "message": "success", "data": data}


@router.post("/movies/{movie_id}/append")
async def append_spider_task(
    movie_id: int,
    payload: SpiderAppendRequest,
    session: AsyncSession = Depends(get_db),
):
    try:
        data = await spider_service.append_task(
            session=session,
            movie_id=movie_id,
            fetch_count=payload.fetch_count,
        )
    except SpiderAuthRequiredError as exc:
        return JSONResponse(
            status_code=409,
            content={"code": 409, "message": "auth_required", "data": exc.snapshot},
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"code": 200, "message": "success", "data": data}


@router.post("/auth/session")
async def create_auth_session():
    data = await spider_service.create_auth_session()
    return {"code": 200, "message": "success", "data": data}


@router.get("/auth/session/{session_id}")
async def get_auth_session(session_id: str):
    data = await spider_service.get_auth_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="auth session not found")
    return {"code": 200, "message": "success", "data": data}


@router.get("/auth/status")
async def get_auth_status():
    data = await spider_service.get_auth_status(force_refresh=True)
    return {"code": 200, "message": "success", "data": data}


@router.get("/qrcode")
async def get_qrcode():
    data = await spider_service.create_auth_session()
    return {
        "code": 200,
        "message": "success",
        "data": data.get("qrcode", ""),
    }


@router.get("/tasks/{task_id}")
async def get_task_status(task_id: str, session: AsyncSession = Depends(get_db)):
    status = await spider_service.get_task_status(session, task_id)
    if status is None:
        raise HTTPException(status_code=404, detail="task not found")
    return {"code": 200, "message": "success", "data": status}


@router.post("/tasks/{task_id}/retry")
async def retry_task(task_id: str, session: AsyncSession = Depends(get_db)):
    try:
        data = await spider_service.retry_task(session, task_id)
    except SpiderAuthRequiredError as exc:
        return JSONResponse(
            status_code=409,
            content={"code": 409, "message": "auth_required", "data": exc.snapshot},
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"code": 200, "message": "success", "data": data}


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
