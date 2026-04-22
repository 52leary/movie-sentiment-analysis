from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, dashboard, movies, nlp, reports, spider, spider_guest
from app.core.config import settings
from app.db.base import Base
from app.db.schema_sync import ensure_nlp_columns
from app.db.session import engine
from app.models import Movie, Review, Task  # noqa: F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not settings.testing:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await ensure_nlp_columns(engine)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(movies.router)
app.include_router(spider.router)
app.include_router(spider_guest.router)
app.include_router(nlp.router)
app.include_router(reports.router)
