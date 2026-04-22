from app.core.config import settings
from app.db.base import Base
from app.models import Review, Task  # noqa: F401


def test_binary_nlp_settings_defaults_exposed():
    assert settings.redis_url.startswith("redis://")
    assert settings.celery_broker_url.startswith("redis://")
    assert settings.celery_result_backend.startswith("redis://")
    assert settings.nlp_analyzer_backend == "transformer"
    assert settings.nlp_transformer_model_name
    assert settings.nlp_transformer_model_type == "sequence_classification_2class"
    assert settings.nlp_transformer_model_version == "transformer:v3-zh-binary-tiny"
    assert settings.nlp_transformer_batch_size == 16
    assert settings.nlp_transformer_device == "cpu"
    assert settings.nlp_transformer_retry_cooldown_seconds == 30.0
    assert settings.nlp_transformer_label_map == {
        "LABEL_0": "NEGATIVE",
        "LABEL_1": "POSITIVE",
        "0": "NEGATIVE",
        "1": "POSITIVE",
        "negative": "NEGATIVE",
        "positive": "POSITIVE",
        "NEGATIVE": "NEGATIVE",
        "NEUTRAL": "NEUTRAL",
        "POSITIVE": "POSITIVE",
        "neutral": "NEUTRAL",
    }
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


def test_transformer_offline_tools_share_triclass_labels():
    from app.workers.nlp.evaluate_transformer import TRI_CLASS_LABELS
    from app.workers.nlp.train_transformer import TRI_CLASS_LABELS as TRAIN_LABELS

    assert TRAIN_LABELS == ("POSITIVE", "NEUTRAL", "NEGATIVE")
    assert TRI_CLASS_LABELS == ("POSITIVE", "NEUTRAL", "NEGATIVE")


def test_evaluate_transformer_rejects_unknown_labels():
    from app.workers.nlp.evaluate_transformer import parse_prediction_rows

    rows = [{"text": "一般", "label": "MIXED"}]

    try:
        parse_prediction_rows(rows)
    except ValueError as exc:
        assert "unknown label" in str(exc)
    else:
        raise AssertionError("expected parse_prediction_rows to reject invalid labels")
