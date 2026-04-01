from app.core.config import settings
from app.db.base import Base
from app.models import Review, Task  # noqa: F401


def test_hybrid_nlp_settings_defaults_exposed():
    assert settings.redis_url.startswith("redis://")
    assert settings.celery_broker_url.startswith("redis://")
    assert settings.celery_result_backend.startswith("redis://")
    assert settings.nlp_analyzer_backend == "transformer"
    assert settings.nlp_transformer_model_name
    assert settings.nlp_transformer_batch_size == 16
    assert settings.nlp_transformer_device == "cpu"
    assert settings.nlp_low_confidence_threshold == 0.6
    assert settings.nlp_model_path.endswith("sentiment.marshal")
    assert settings.nlp_keyword_top_n == 8
    assert settings.nlp_positive_threshold == 0.65
    assert settings.nlp_neutral_threshold == 0.4


def test_reviews_table_has_hybrid_tracking_columns():
    review_table = Base.metadata.tables["reviews"]
    assert {
        "nlp_status",
        "nlp_keywords",
        "nlp_error_message",
        "nlp_analyzed_at",
        "nlp_confidence",
        "nlp_model_version",
        "nlp_rule_hits",
    }.issubset(set(review_table.c.keys()))


def test_tasks_table_has_nlp_progress_columns():
    task_table = Base.metadata.tables["tasks"]
    assert {
        "queued_reviews",
        "processed_reviews",
        "failed_reviews",
        "started_at",
        "finished_at",
    }.issubset(set(task_table.c.keys()))
