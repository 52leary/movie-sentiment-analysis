from celery import Celery

from app.core.config import settings


celery_app = Celery(
    "movie_review_nlp",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_default_queue="nlp",
    task_routes={"app.workers.nlp.tasks.process_movie_reviews_task": {"queue": "nlp"}},
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=False,
)

celery_app.autodiscover_tasks(["app.workers.nlp"])
