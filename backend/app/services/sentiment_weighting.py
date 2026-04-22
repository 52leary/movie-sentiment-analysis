import math
from collections.abc import Iterable

HELPFULNESS_LOG_CAP = 3.4
MAX_HELPFULNESS_WEIGHT = 1.0 + HELPFULNESS_LOG_CAP
REVIEW_SCORE_BOOST_CAP = 0.55
HELPFULNESS_EDGE_PULL_CAP = 0.18
SIGNAL_ALIGNMENT_THRESHOLD = 0.05
SIGNAL_CONFLICT_THRESHOLD = 0.12
EXTREME_RATING_ALIGNMENT_BONUS = 0.12
MODEL_CONSENSUS_BONUS_CAP = 0.18
COVERAGE_NEUTRAL_PULL_CAP = 0.12
TRANSFORMER_MIN_WEIGHT = 0.1
TRANSFORMER_CONFIDENCE_BONUS_WEIGHT = 0.42
SNOWNLP_BASE_WEIGHT = 0.16
RATING_BASE_WEIGHT = 0.22
LOW_CONFIDENCE_RATING_BONUS = 0.08
SCORE_FORMULA_VERSION = "transformer-snownlp-stars-helpfulness-v4"

RATING_REFERENCE_MAP: dict[int, float] = {
    1: 0.12,
    2: 0.3,
    3: 0.50,
    4: 0.7,
    5: 0.88,
}


def _clamp_score(value: float) -> float:
    return min(max(float(value), 0.0), 1.0)


def sanitize_useful_count(value: object) -> int:
    return max(0, int(value or 0))


def sanitize_rating_stars(value: object) -> int | None:
    if value in (None, ""):
        return None
    rating = int(value)
    if rating < 1 or rating > 5:
        return None
    return rating


def compute_helpfulness_weight(useful_count: object) -> float:
    useful_total = sanitize_useful_count(useful_count)
    # Increase weight with helpful votes, but cap the logarithmic signal to avoid
    # a single viral review overwhelming the rest of the movie-level sample.
    return round(1.0 + min(math.log1p(useful_total), HELPFULNESS_LOG_CAP), 4)


def compute_helpfulness_signal(useful_count: object) -> float:
    helpfulness_weight = compute_helpfulness_weight(useful_count)
    signal = (helpfulness_weight - 1.0) / HELPFULNESS_LOG_CAP
    return round(min(max(signal, 0.0), 1.0), 4)


def compute_rating_reference_score(rating_stars: object) -> float | None:
    rating = sanitize_rating_stars(rating_stars)
    if rating is None:
        return None
    return RATING_REFERENCE_MAP[rating]


def compute_review_base_score(
    transformer_score: float | None,
    snownlp_score: float | None,
    rating_stars: object,
    transformer_confidence: float | None = None,
) -> float | None:
    signals: list[tuple[str, float, float]] = []

    if transformer_score is not None:
        confidence = _clamp_score(transformer_confidence if transformer_confidence is not None else 1.0)
        reliability = max(0.0, (confidence - 0.5) / 0.5)
        transformer_weight = TRANSFORMER_MIN_WEIGHT + (TRANSFORMER_CONFIDENCE_BONUS_WEIGHT * reliability)
        signals.append(("transformer", _clamp_score(transformer_score), transformer_weight))
    if snownlp_score is not None:
        signals.append(("snownlp", _clamp_score(snownlp_score), SNOWNLP_BASE_WEIGHT))

    rating_reference = compute_rating_reference_score(rating_stars)
    if rating_reference is not None:
        rating_weight = RATING_BASE_WEIGHT
        if transformer_confidence is not None and float(transformer_confidence) < 0.65:
            rating_weight += LOW_CONFIDENCE_RATING_BONUS
        signals.append(("rating", rating_reference, rating_weight))

    if not signals:
        return None

    total_weight = sum(weight for _, _, weight in signals)
    weighted_score = sum(score * weight for _, score, weight in signals) / total_weight
    centered_score = weighted_score - 0.5
    if abs(centered_score) < 1e-9:
        return 0.5

    aligned_weight = sum(
        weight
        for _, score, weight in signals
        if (score - 0.5) * centered_score > 0
        or abs(score - 0.5) < SIGNAL_ALIGNMENT_THRESHOLD
    )
    conflict_weight = sum(
        weight
        for _, score, weight in signals
        if (score - 0.5) * centered_score < 0
        and abs(score - 0.5) >= SIGNAL_CONFLICT_THRESHOLD
    )
    consensus_multiplier = 1.0 + max(0.0, (aligned_weight / total_weight) - 0.45) * 1.1

    if rating_reference is not None and (rating_reference - 0.5) * centered_score > 0:
        if abs(rating_reference - 0.5) >= 0.28:
            consensus_multiplier += EXTREME_RATING_ALIGNMENT_BONUS

    if transformer_score is not None and snownlp_score is not None:
        transformer_centered = _clamp_score(transformer_score) - 0.5
        snownlp_centered = _clamp_score(snownlp_score) - 0.5
        if transformer_centered * snownlp_centered > 0:
            consensus_multiplier += min(
                min(abs(transformer_centered), abs(snownlp_centered)) * 0.7,
                MODEL_CONSENSUS_BONUS_CAP,
            )

    if conflict_weight > 0:
        consensus_multiplier -= min((conflict_weight / total_weight) * 0.32, 0.22)

    base_score = 0.5 + centered_score * consensus_multiplier
    return round(_clamp_score(base_score), 4)


def compute_weighted_sentiment_score(nlp_score: float | None, useful_count: object) -> float | None:
    if nlp_score is None:
        return None

    score = _clamp_score(nlp_score)
    centered_score = score - 0.5
    helpfulness_signal = compute_helpfulness_signal(useful_count)
    # Keep the calibrated score as the baseline and only let helpful reviews
    # stretch slightly further toward their polarity.
    intensity_multiplier = 1.0 + helpfulness_signal * REVIEW_SCORE_BOOST_CAP
    weighted_score = 0.5 + centered_score * intensity_multiplier
    edge_pull = helpfulness_signal * HELPFULNESS_EDGE_PULL_CAP
    if weighted_score >= 0.5:
        weighted_score += (1.0 - weighted_score) * edge_pull
    else:
        weighted_score -= weighted_score * edge_pull
    return round(_clamp_score(weighted_score), 4)


def compute_weighted_average_score(
    items: Iterable[tuple[float | None, object]],
) -> float | None:
    weighted_sum = 0.0
    total_weight = 0.0

    for nlp_score, useful_count in items:
        if nlp_score is None:
            continue
        helpfulness_weight = compute_helpfulness_weight(useful_count)
        centered_score = _clamp_score(nlp_score) - 0.5
        weighted_sum += centered_score * helpfulness_weight
        total_weight += helpfulness_weight

    if total_weight <= 0:
        return None

    weighted_average = 0.5 + (weighted_sum / total_weight)
    return round(_clamp_score(weighted_average), 4)


def compute_overall_composite_score(
    weighted_average_score: float | None,
    done_reviews: object,
    total_reviews: object,
) -> float | None:
    if weighted_average_score is None:
        return None

    total = max(0, int(total_reviews or 0))
    done = max(0, int(done_reviews or 0))
    if total <= 0 or done <= 0:
        return None

    coverage = min(done / total, 1.0)
    neutral_pull = (1.0 - coverage) * COVERAGE_NEUTRAL_PULL_CAP
    composite_score = 0.5 + ((float(weighted_average_score) - 0.5) * (1.0 - neutral_pull))
    return round(_clamp_score(composite_score), 4)
