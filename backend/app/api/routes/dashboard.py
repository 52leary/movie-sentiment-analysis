from fastapi import APIRouter

from app.mock.dashboard import stats_payload, trend_payload

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/stats")
async def stats():
    return {"code": 200, "message": "success", "data": stats_payload()}


@router.get("/trend")
async def trend():
    return {"code": 200, "message": "success", "data": trend_payload()}
