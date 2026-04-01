from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.db.session import get_db
from app.schemas.nlp import AnalyzeRequest
from app.services.nlp_progress_service import nlp_progress_service
from app.services.nlp_results_service import nlp_results_service
from app.services.nlp_service import NLPServiceError, nlp_service
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/nlp", tags=["nlp"])


def _error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": status_code, "message": message, "data": None},
    )


@router.post("/movies/{movie_id}/analyze")
async def analyze_movie(
    movie_id: int,
    payload: AnalyzeRequest,
    session: AsyncSession = Depends(get_db),
):
    try:
        data = await nlp_service.enqueue_movie_job(
            session=session,
            movie_id=movie_id,
            batch_size=payload.batch_size or 100,
            reprocess_failed=payload.reprocess_failed,
        )
    except NLPServiceError as exc:
        return _error_response(exc.status_code, exc.message)

    return {"code": 200, "message": "success", "data": data}


@router.get("/movies/progress")
async def movie_progress(session: AsyncSession = Depends(get_db)):
    data = await nlp_progress_service.list_movie_progress(session)
    return {"code": 200, "message": "success", "data": data}


@router.get("/movies/{movie_id}/results")
async def movie_results(
    movie_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    polarity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
):
    try:
        data = await nlp_results_service.get_movie_results(
            session,
            movie_id,
            limit=limit,
            polarity=polarity,
            status=status,
        )
    except NLPServiceError as exc:
        return _error_response(exc.status_code, exc.message)
    return {"code": 200, "message": "success", "data": data}


@router.get("/jobs/{job_id}")
async def job_detail(job_id: str, session: AsyncSession = Depends(get_db)):
    data = await nlp_progress_service.get_job_detail(session, job_id)
    if data is None:
        return _error_response(404, "job not found")
    return {"code": 200, "message": "success", "data": data}
