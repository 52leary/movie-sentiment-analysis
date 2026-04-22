from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.mock.auth import login_payload
from app.schemas.auth import LoginRequest

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": status_code, "message": message, "data": None},
    )


@router.post("/login")
async def login(payload: LoginRequest):
    try:
        data = login_payload(payload.username, payload.password, payload.role)
    except ValueError as exc:
        return _error_response(401, str(exc))
    return {"code": 200, "message": "登录成功", "data": data}


@router.post("/logout")
async def logout():
    return {"code": 200, "message": "退出成功", "data": {"logged_out": True}}
