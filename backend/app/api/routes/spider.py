from fastapi import APIRouter

from app.mock.movies import spider_task_payload
from app.schemas.movies import SpiderTaskRequest

router = APIRouter(prefix="/api/v1/spider", tags=["spider"])


@router.post("/tasks")
async def create_spider_task(_: SpiderTaskRequest):
    return {"code": 200, "message": "success", "data": spider_task_payload()}


@router.get("/qrcode")
async def get_qrcode():
    return {
        "code": 200,
        "message": "success",
        "data": "data:image/png;base64,mock-qrcode",
    }
