from app.services.sentiment_weighting import (
    HELPFULNESS_LOG_CAP,
    MAX_HELPFULNESS_WEIGHT,
    HELPFULNESS_EDGE_PULL_CAP,
    REVIEW_SCORE_BOOST_CAP,
    compute_rating_reference_score,
    compute_overall_composite_score,
    compute_helpfulness_signal,
    compute_helpfulness_weight,
    compute_review_base_score,
    compute_weighted_average_score,
    compute_weighted_sentiment_score,
)


def test_helpfulness_weight_is_monotonic_and_capped():
    baseline = compute_helpfulness_weight(0)
    medium = compute_helpfulness_weight(10)
    huge = compute_helpfulness_weight(10_000_000)

    assert baseline == 1.0
    assert medium > baseline
    assert huge == MAX_HELPFULNESS_WEIGHT
    assert huge == 1.0 + HELPFULNESS_LOG_CAP


def test_weighted_sentiment_score_rewards_helpful_reviews_without_overflow():
    low_helpfulness = compute_weighted_sentiment_score(0.9, 0)
    high_helpfulness = compute_weighted_sentiment_score(0.9, 1_000)
    negative_helpfulness = compute_weighted_sentiment_score(0.1, 1_000)

    assert low_helpfulness is not None
    assert high_helpfulness is not None
    assert negative_helpfulness is not None
    assert 0.0 <= low_helpfulness <= 1.0
    assert 0.0 <= high_helpfulness <= 1.0
    assert 0.0 <= negative_helpfulness <= 1.0
    assert high_helpfulness > low_helpfulness
    assert low_helpfulness == 0.9
    assert negative_helpfulness < 0.1


def test_helpfulness_signal_is_normalized():
    baseline = compute_helpfulness_signal(0)
    medium = compute_helpfulness_signal(10)
    huge = compute_helpfulness_signal(10_000_000)

    assert baseline == 0.0
    assert 0.0 < medium < 1.0
    assert huge == 1.0


def test_weighted_sentiment_score_only_stretches_within_capped_range():
    raw_score = 0.7
    boosted = compute_weighted_sentiment_score(raw_score, 10_000_000)

    assert boosted is not None
    assert boosted > raw_score
    stretched = 0.5 + (raw_score - 0.5) * (1.0 + REVIEW_SCORE_BOOST_CAP)
    expected = stretched + ((1.0 - stretched) * HELPFULNESS_EDGE_PULL_CAP)
    assert boosted == round(expected, 4)


def test_review_base_score_fuses_transformer_snownlp_and_rating_into_extremes():
    assert compute_rating_reference_score(5) == 0.88
    assert compute_rating_reference_score(1) == 0.12
    assert compute_review_base_score(0.92, 0.88, 5) == 1.0
    assert compute_review_base_score(0.1, 0.18, 1) == 0.0
    assert compute_review_base_score(0.58, 0.55, 3) == 0.5904


def test_review_base_score_downweights_low_confidence_transformer_signal():
    assert compute_review_base_score(0.5331, 0.4925, 5, transformer_confidence=0.5168) == 0.8503
    assert compute_review_base_score(0.3101, 0.4925, 1, transformer_confidence=0.6491) == 0.1011


def test_weighted_average_score_uses_helpfulness_weight():
    baseline = compute_weighted_average_score([(0.9, 0), (0.2, 0)])
    weighted = compute_weighted_average_score([(0.9, 0), (0.2, 200)])

    assert baseline == 0.55
    assert weighted is not None
    assert weighted < baseline


def test_overall_composite_score_uses_all_current_reviews_as_coverage():
    assert compute_overall_composite_score(0.8, done_reviews=8, total_reviews=10) == 0.7928
    assert compute_overall_composite_score(0.2, done_reviews=2, total_reviews=10) == 0.2288
    assert compute_overall_composite_score(0.8, done_reviews=0, total_reviews=10) is None
