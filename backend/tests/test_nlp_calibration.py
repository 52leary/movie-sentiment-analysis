from app.workers.nlp.calibration import calibrate_sentiment
from app.workers.nlp.text_normalizer import normalize_review_text


def test_normalizer_keeps_important_context_terms():
    text = "  真的不喜欢！！！ 但是后面还行  "
    normalized = normalize_review_text(text)

    assert normalized == "真的不喜欢！ 但是后面还行"
    assert "不喜欢" in normalized
    assert "但是" in normalized


def test_negative_patterns_push_result_to_negative_without_neutral():
    result = calibrate_sentiment(
        text="真的不喜欢，不好看，没感觉",
        rating_stars=2,
        raw_label="NEGATIVE",
        raw_probs={"POSITIVE": 0.18, "NEGATIVE": 0.82},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEGATIVE"
    assert "negation:not_like" in result.rule_hits
    assert result.final_score < 0.5
    assert set(result.adjusted_probs.keys()) == {"POSITIVE", "NEGATIVE"}


def test_movie_context_with_praise_terms_pushes_to_positive_without_neutral():
    result = calibrate_sentiment(
        text="恐怖又血腥，氛围太到位了",
        rating_stars=4,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.55, "NEGATIVE": 0.45},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "POSITIVE"
    assert "movie_context:praise_combo" in result.rule_hits
    assert result.final_score > 0.7
    assert set(result.adjusted_probs.keys()) == {"POSITIVE", "NEGATIVE"}


def test_close_probabilities_and_mid_rating_stay_binary():
    result = calibrate_sentiment(
        text="演得还行，但是节奏有点慢，整体算中规中矩",
        rating_stars=3,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.43, "NEGATIVE": 0.40},
        low_confidence_threshold=0.6,
    )

    assert result.final_label in {"POSITIVE", "NEGATIVE"}
    assert 0.0 <= result.final_score <= 1.0
    assert "rating:mid" in result.rule_hits
    assert set(result.adjusted_probs.keys()) == {"POSITIVE", "NEGATIVE"}


def test_low_confidence_balanced_input_does_not_create_neutral():
    result = calibrate_sentiment(
        text="能看，但也就那样",
        rating_stars=3,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.36, "NEGATIVE": 0.36},
        low_confidence_threshold=0.6,
    )

    assert result.final_label in {"POSITIVE", "NEGATIVE"}
    assert set(result.adjusted_probs.keys()) == {"POSITIVE", "NEGATIVE"}


def test_low_confidence_raw_negative_does_not_override_clear_five_star_praise():
    result = calibrate_sentiment(
        text="情节相当悬疑，叙事很流畅，导演功力深厚，简直就是完美之作。",
        rating_stars=5,
        raw_label="NEGATIVE",
        raw_probs={"POSITIVE": 0.4597, "NEGATIVE": 0.5403},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "POSITIVE"
    assert result.final_score > 0.6
    assert "lexicon:strong_positive" in result.rule_hits
    assert "rating:very_high" in result.rule_hits
    assert "confidence:preserve_raw_label" not in result.rule_hits


def test_rules_do_not_hard_flip_clear_positive_to_negative():
    result = calibrate_sentiment(
        text="氛围很到位，配乐也绝了",
        rating_stars=5,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.78, "NEGATIVE": 0.10},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "POSITIVE"
    assert result.final_score > 0.8
    assert result.adjusted_probs["POSITIVE"] > result.adjusted_probs["NEGATIVE"]


def test_strong_negative_review_reaches_low_score_band():
    result = calibrate_sentiment(
        text="烂片，难看，看不下去，纯属浪费时间",
        rating_stars=1,
        raw_label="NEGATIVE",
        raw_probs={"POSITIVE": 0.2, "NEGATIVE": 0.8},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEGATIVE"
    assert "lexicon:strong_negative" in result.rule_hits
    assert "rating:very_low" in result.rule_hits
    assert result.final_score < 0.3
