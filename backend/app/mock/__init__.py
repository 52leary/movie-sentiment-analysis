from app.mock.auth import login_payload
from app.mock.dashboard import stats_payload, trend_payload
from app.mock.movies import movies_payload, reviews_payload, spider_task_payload
from app.mock.nlp import analyze_payload, jobs_payload
from app.mock.reports import sentiment_payload, wordcloud_payload

__all__ = [
    "login_payload",
    "stats_payload",
    "trend_payload",
    "movies_payload",
    "reviews_payload",
    "spider_task_payload",
    "analyze_payload",
    "jobs_payload",
    "sentiment_payload",
    "wordcloud_payload",
]
