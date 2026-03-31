from fastapi import APIRouter

from app.mock.auth import login_payload
from app.schemas.auth import LoginRequest

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login")
async def login(_: LoginRequest):
    return {"code": 200, "message": "登录成功", "data": login_payload()}
