from fastapi import APIRouter

from app.mock.nlp import analyze_payload, jobs_payload
from app.schemas.nlp import AnalyzeRequest

router = APIRouter(prefix="/api/v1/nlp", tags=["nlp"])


@router.get("/jobs")
async def jobs():
    return {"code": 200, "message": "success", "data": jobs_payload()}


@router.post("/analyze")
async def analyze(_: AnalyzeRequest):
    return {"code": 200, "message": "success", "data": analyze_payload()}
