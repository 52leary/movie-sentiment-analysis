from app.workers.nlp.calibration import calibrate_sentiment
from app.workers.nlp.text_normalizer import normalize_review_text


def test_normalizer_keeps_important_context_terms():
    text = "  真的不喜欢！！！ 但是后面还行  "
    normalized = normalize_review_text(text)

    assert normalized == "真的不喜欢！ 但是后面还行"
    assert "不喜欢" in normalized
    assert "但是" in normalized


def test_negative_patterns_push_result_to_negative():
    result = calibrate_sentiment(
        text="真的不喜欢，不好看，没感觉",
        rating_stars=2,
        raw_label="NEUTRAL",
        raw_probs={"POSITIVE": 0.1, "NEUTRAL": 0.6, "NEGATIVE": 0.3},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEGATIVE"
    assert "negation:not_like" in result.rule_hits
    assert result.final_score < 0.4


def test_movie_context_with_praise_terms_pushes_to_positive():
    result = calibrate_sentiment(
        text="恐怖又血腥，氛围太到位了",
        rating_stars=4,
        raw_label="NEUTRAL",
        raw_probs={"POSITIVE": 0.35, "NEUTRAL": 0.45, "NEGATIVE": 0.2},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "POSITIVE"
    assert "movie_context:praise_combo" in result.rule_hits
